//! Sigma clipping for a stack of observations of the same pixels.
//! Preserve the per-pixel add order. Tile only across independent pixels.
use numpy::{
    ndarray::IxDyn, Element, PyArrayDescrMethods, PyArrayDyn, PyArrayMethods, PyUntypedArrayMethods,
};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const TILE: usize = 512;
const MAX_FRAMES: usize = 64;
type Output<'py> = (
    Bound<'py, PyArrayDyn<bool>>,
    Bound<'py, PyArrayDyn<f64>>,
    Bound<'py, PyArrayDyn<f64>>,
);

pub(crate) trait Sample: Copy + Into<f64> + Element {
    fn valid(self) -> bool;
}
impl Sample for f64 {
    #[inline]
    fn valid(self) -> bool {
        let a = self.to_bits() & 0x7fff_ffff_ffff_ffff;
        a == 0 || (1e-100_f64.to_bits()..=1e100_f64.to_bits()).contains(&a)
    }
}
impl Sample for f32 {
    #[inline]
    fn valid(self) -> bool {
        // All normal binary32 values can be squared safely in binary64.
        let a = self.to_bits() & 0x7fff_ffff;
        a == 0 || (f32::MIN_POSITIVE.to_bits()..=f32::MAX.to_bits()).contains(&a)
    }
}

#[derive(Clone, Copy)]
struct Thresholds {
    lower: f64,
    upper: f64,
    limit: usize,
}

// Astropy's mean/std gufunc compacts survivors in frame order after every
// iteration. The public mask compares the original data to the *last* bounds.
fn refine<T: Sample>(
    data: &[T],
    pixels: usize,
    p: usize,
    cfg: Thresholds,
    lo: &mut f64,
    hi: &mut f64,
) -> bool {
    let mut values = [0.; MAX_FRAMES];
    let mut len = 0;
    for row in data.chunks_exact(pixels) {
        let v = row[p].into();
        if v >= *lo && v <= *hi {
            values[len] = v;
            len += 1;
        }
    }
    for _ in 1..cfg.limit {
        if len == 0 {
            return false; // The reference computes exceptional bounds.
        }
        let n = len as f64;
        let mut sum = 0.;
        for &v in &values[..len] {
            sum += v;
        }
        let mean = sum / n;
        let mut squares = 0.;
        for &v in &values[..len] {
            let d = v - mean;
            squares += d * d;
        }
        let std = (squares / n).sqrt();
        *lo = mean - cfg.lower * std;
        *hi = mean + cfg.upper * std;
        let mut dest = 0;
        for i in 0..len {
            let v = values[i];
            if v >= *lo && v <= *hi {
                values[dest] = v;
                dest += 1;
            }
        }
        if dest == len {
            break;
        }
        len = dest;
    }
    true
}

fn run<T: Sample>(
    data: &[T],
    cfg: Thresholds,
    mask: &mut [bool],
    lower: &mut [f64],
    upper: &mut [f64],
) -> bool {
    let pixels = lower.len();
    let n = (data.len() / pixels) as f64;
    for begin in (0..pixels).step_by(TILE) {
        let end = (begin + TILE).min(pixels);
        let len = end - begin;
        let lo = &mut lower[begin..end];
        let hi = &mut upper[begin..end];
        let mut means = [0.; TILE];
        let mut squares = [0.; TILE];
        let mut changed = [false; TILE];
        for row in data.chunks_exact(pixels) {
            let v = &row[begin..end];
            // Check the encoding before floating operations, including casts.
            let mut bad = false;
            for &item in v {
                bad |= !item.valid();
            }
            if bad {
                return false;
            }
            for i in 0..len {
                means[i] += v[i].into();
            }
        }
        for mean in &mut means[..len] {
            *mean /= n;
        }
        for row in data.chunks_exact(pixels) {
            let v = &row[begin..end];
            for i in 0..len {
                let d = v[i].into() - means[i];
                squares[i] += d * d;
            }
        }
        for i in 0..len {
            let std = (squares[i] / n).sqrt();
            lo[i] = means[i] - cfg.lower * std;
            hi[i] = means[i] + cfg.upper * std;
        }
        for (src, dst) in data.chunks_exact(pixels).zip(mask.chunks_exact_mut(pixels)) {
            let v = &src[begin..end];
            let dst = &mut dst[begin..end];
            for i in 0..len {
                let x = v[i].into();
                dst[i] = (x < lo[i]) | (x > hi[i]);
                if cfg.limit > 1 {
                    changed[i] |= dst[i];
                }
            }
        }
        if cfg.limit > 1 {
            for i in 0..len {
                if !changed[i] {
                    continue;
                }
                let p = begin + i;
                if !refine(data, pixels, p, cfg, &mut lo[i], &mut hi[i]) {
                    return false;
                }
                for (src, dst) in data.chunks_exact(pixels).zip(mask.chunks_exact_mut(pixels)) {
                    let x = src[p].into();
                    dst[p] = (x < lo[i]) | (x > hi[i]);
                }
            }
        }
    }
    true
}

pub(crate) fn mean_mask(
    data: &[f64],
    mask: &mut [bool],
    pixels: usize,
    lower: f64,
    upper: f64,
    limit: usize,
) -> bool {
    let mut lo = [0.; TILE];
    let mut hi = [0.; TILE];
    run(
        data,
        Thresholds {
            lower,
            upper,
            limit,
        },
        mask,
        &mut lo[..pixels],
        &mut hi[..pixels],
    )
}

fn clipped<'py, T: Sample>(
    py: Python<'py>,
    stack: &Bound<'py, PyArrayDyn<T>>,
    cfg: Thresholds,
) -> PyResult<Option<Output<'py>>> {
    let dims = stack.shape();
    if stack.dtype().is_native_byteorder() != Some(true)
        || !stack.is_c_contiguous()
        || stack.data().align_offset(std::mem::align_of::<T>()) != 0
    {
        return Err(PyValueError::new_err(
            "expected an aligned native C-order stack",
        ));
    }
    if !(2..=4).contains(&dims.len())
        || !(2..=MAX_FRAMES).contains(&dims[0])
        || !(4096..=67_108_864).contains(&stack.len())
        || stack.len() / dims[0] < 1024
        || !(1..=1000).contains(&cfg.limit)
        || !(1e-6..=1e6).contains(&cfg.lower)
        || !(1e-6..=1e6).contains(&cfg.upper)
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    let mask = PyArrayDyn::zeros(py, IxDyn(dims), false);
    let low = PyArrayDyn::zeros(py, IxDyn(&dims[1..]), false);
    let high = PyArrayDyn::zeros(py, IxDyn(&dims[1..]), false);
    // Keep the GIL for the complete read lease. The three outputs are fresh
    // NumPy owners, invisible to Python until the complete operation succeeds.
    let ok = {
        let data = stack.try_readonly()?;
        let mut m = mask.try_readwrite()?;
        let mut a = low.try_readwrite()?;
        let mut b = high.try_readwrite()?;
        run(
            data.as_slice()?,
            cfg,
            m.as_slice_mut()?,
            a.as_slice_mut()?,
            b.as_slice_mut()?,
        )
    };
    Ok(ok.then_some((mask, low, high)))
}

#[pyfunction]
pub fn sigma_clip_stack<'py>(
    py: Python<'py>,
    stack: &Bound<'py, PyAny>,
    lower: f64,
    upper: f64,
    limit: usize,
) -> PyResult<Option<Output<'py>>> {
    let cfg = Thresholds {
        lower,
        upper,
        limit,
    };
    if let Ok(data) = stack.cast::<PyArrayDyn<f64>>() {
        clipped(py, data, cfg)
    } else {
        clipped(py, stack.cast::<PyArrayDyn<f32>>()?, cfg)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn asymmetric_compaction_and_last_tile() {
        let n = TILE * 2 + 1;
        let mut data = vec![0.; n * 5];
        for (row, value) in data.chunks_mut(n).zip([1., 1., 1., 8., 50.]) {
            row.fill(value);
        }
        let (mut a, mut b, mut m) = (vec![0.; n], vec![0.; n], vec![false; data.len()]);
        let cfg = Thresholds {
            lower: 3.,
            upper: 1.,
            limit: 6,
        };
        assert!(run(&data, cfg, &mut m, &mut a, &mut b));
        assert!(a.iter().chain(&b).all(|v| *v == 1.));
        assert!(m[..3 * n].iter().all(|v| !*v) && m[3 * n..].iter().all(|v| *v));
        data[n - 1] = f64::INFINITY;
        assert!(!run(&data, cfg, &mut m, &mut a, &mut b));
    }

    #[test]
    fn inclusive_edges_and_empty_next_population() {
        let data = [-1_f32, -0., 1., 0.];
        let (mut a, mut b, mut m) = ([0.; 2], [0.; 2], [false; 4]);
        let mut cfg = Thresholds {
            lower: 1.,
            upper: 1.,
            limit: 10,
        };
        assert!(run(&data, cfg, &mut m, &mut a, &mut b));
        assert_eq!(a, [-1., 0.]);
        assert_eq!(b, [1., 0.]);
        assert_eq!(a[1].to_bits(), 0);
        assert_eq!(m, [false; 4]);
        cfg.upper = 0.5;
        cfg.lower = 0.5;
        assert!(!run(&data, cfg, &mut m, &mut a, &mut b));
        cfg.limit = 1;
        assert!(run(&data, cfg, &mut m, &mut a, &mut b));
        assert_eq!(m, [true, false, true, false]);
    }
}
