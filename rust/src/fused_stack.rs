//! Clip and reduce independent detector pixels without allocating an exposure cube.
use crate::exposure::{reduce, Mode};
use crate::sigma_axis::{mean_mask, Sample};
use numpy::{
    ndarray::IxDyn, PyArrayDescrMethods, PyArrayDyn, PyArrayMethods, PyUntypedArrayMethods,
};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const TILE: usize = 512;
const MAX_FRAMES: usize = 64;
type Output<'py> = Option<Vec<Bound<'py, PyArrayDyn<f64>>>>;
type Options = (String, String, f64, f64, usize);

macro_rules! integer_samples {
    ($($ty:ty),*) => {$(
        impl Sample for $ty {
            #[inline]
            fn valid(self) -> bool { true }
        }
    )*};
}
integer_samples!(u8, u16, i16, u32, i32);

#[derive(Clone, Copy)]
struct Clip {
    center_median: bool,
    mad: bool,
    low: f64,
    high: f64,
    limit: usize,
}

struct Config {
    mode: Mode,
    ddof: usize,
    clip: Option<Clip>,
}

// Match the permutation, not just the rank. The next mean/std pass sums
// the PARTITIONED buffer. Wirth's selection, following N. Devillard's
// public-domain algorithm as used by Astropy, with exclusive upper indices.
fn rank(a: &mut [f64], k: usize) -> f64 {
    let (mut left, mut right) = (0, a.len());
    while left + 1 < right {
        let pivot = a[k];
        let (mut i, mut j) = (left, right);
        while i < j {
            while a[i] < pivot {
                i += 1;
            }
            while pivot < a[j - 1] {
                j -= 1;
            }
            if i < j {
                a.swap(i, j - 1);
                i += 1;
                j -= 1;
            }
        }
        if j <= k {
            left = i;
        }
        if k < i {
            right = j;
        }
    }
    a[k]
}

fn select_median(a: &mut [f64]) -> f64 {
    let k = a.len() / 2;
    let upper = rank(a, k);
    if a.len() % 2 == 0 {
        (upper + rank(a, k - 1)) * 0.5
    } else {
        upper
    }
}

fn mark(data: &[f64], mask: &mut [bool], pixels: usize, clip: Clip) -> bool {
    if !clip.center_median && !clip.mad {
        return mean_mask(data, mask, pixels, clip.low, clip.high, clip.limit);
    }
    let mut a = [0.; MAX_FRAMES];
    let mut dev = [0.; MAX_FRAMES];
    for p in 0..pixels {
        let mut n = data.len() / pixels;
        for (dst, row) in a.iter_mut().zip(data.chunks_exact(pixels)) {
            *dst = row[p];
        }
        for pass in 1..=clip.limit {
            let median = select_median(&mut a[..n]);
            let mean = if clip.center_median && clip.mad {
                0.
            } else {
                a[..n].iter().fold(0., |s, x| s + x) / n as f64
            };
            let center = if clip.center_median { median } else { mean };
            let scale = if clip.mad {
                for i in 0..n {
                    dev[i] = (a[i] - median).abs();
                }
                select_median(&mut dev[..n]) * 1.482602218505602
            } else {
                let mut ss = 0.;
                for x in &a[..n] {
                    let delta = x - mean;
                    ss += delta * delta;
                }
                (ss / n as f64).sqrt()
            };
            let lo = center - clip.low * scale;
            let hi = center + clip.high * scale;
            let mut count = 0;
            for i in 0..n {
                if a[i] >= lo && a[i] <= hi {
                    a[count] = a[i];
                    count += 1;
                }
            }
            if count == 0 {
                return false;
            }
            if count == n || pass == clip.limit {
                // Final bounds may have widened. Reconsider every original value.
                for i in (p..data.len()).step_by(pixels) {
                    mask[i] = data[i] < lo || data[i] > hi;
                }
                break;
            }
            n = count;
        }
    }
    true
}

fn stream<T: Sample>(
    frames: &[&[T]],
    masks: &[Option<&[u8]>],
    cfg: &Config,
    out: &mut [&mut [f64]],
) -> bool {
    let size = frames.len() * TILE;
    let mut tile = vec![0.; size];
    let mut rejected = vec![false; size];
    let mut excluded = vec![0u8; size];
    let pixels = out[0].len();
    for start in (0..pixels).step_by(TILE) {
        let len = TILE.min(pixels - start);
        let count = len * frames.len();
        let buf = &mut tile[..count];
        let flags = &mut rejected[..count];
        let mask = &mut excluded[..count];
        for (src, row) in frames.iter().zip(buf.chunks_exact_mut(len)) {
            let input = &src[start..start + len];
            if !input.iter().fold(true, |ok, x| ok & x.valid()) {
                return false;
            }
            for (dst, &x) in row.iter_mut().zip(input) {
                *dst = x.into();
            }
        }
        if let Some(clip) = cfg.clip {
            if !mark(buf, flags, len, clip) {
                return false;
            }
        }
        // CCDProc clips data_arr.data, then unions the resulting mask with
        // existing exclusions. Masked pixels contribute to the bounds.
        for (dst, &flag) in mask.iter_mut().zip(flags.iter()) {
            *dst = flag as u8;
        }
        for (src, row) in masks.iter().zip(mask.chunks_exact_mut(len)) {
            if let Some(values) = src {
                for (dst, &x) in row.iter_mut().zip(&values[start..start + len]) {
                    *dst |= x;
                }
            }
        }
        let mut dest: [&mut [f64]; 3] = [&mut [], &mut [], &mut []];
        for (slot, plane) in dest.iter_mut().zip(out.iter_mut()) {
            *slot = &mut plane[start..start + len];
        }
        if !reduce(
            buf,
            Some(mask),
            cfg.mode,
            cfg.ddof,
            &mut dest[..cfg.mode.planes()],
        ) {
            return false;
        }
    }
    true
}

fn typed<'py, T: Sample>(
    py: Python<'py>,
    frames: &[Bound<'py, PyAny>],
    masks: &[Option<Bound<'py, PyArrayDyn<u8>>>],
    cfg: Config,
) -> PyResult<Output<'py>> {
    let first = frames[0].cast::<PyArrayDyn<T>>()?;
    let shape = first.shape().to_vec();
    if !(1..=3).contains(&shape.len())
        || first.len() < 1024
        || first.len() > 67_108_864 / frames.len()
        || first.len() * frames.len() < 4096
    {
        return Ok(None);
    }
    let mut arrays = Vec::with_capacity(frames.len());
    for item in frames {
        let array = item.cast::<PyArrayDyn<T>>()?;
        if array.shape() != shape
            || !array.is_c_contiguous()
            || array.dtype().is_native_byteorder() == Some(false)
            || array.data().align_offset(std::mem::align_of::<T>()) != 0
        {
            return Err(PyValueError::new_err(
                "expected matching aligned native C-order frames",
            ));
        }
        arrays.push(array);
    }
    if masks
        .iter()
        .flatten()
        .any(|m| m.shape() != shape || !m.is_c_contiguous())
    {
        return Err(PyValueError::new_err("expected matching C-order masks"));
    }
    let planes = (0..cfg.mode.planes())
        .map(|_| PyArrayDyn::zeros(py, IxDyn(&shape), false))
        .collect::<Vec<_>>();
    let ok = {
        let reads = arrays
            .iter()
            .map(|a| a.try_readonly())
            .collect::<Result<Vec<_>, _>>()?;
        let held = masks
            .iter()
            .map(|m| m.as_ref().map(|a| a.try_readonly()).transpose())
            .collect::<Result<Vec<_>, _>>()?;
        let mut writes = planes
            .iter()
            .map(|p| p.try_readwrite())
            .collect::<Result<Vec<_>, _>>()?;
        let inputs = reads
            .iter()
            .map(|a| a.as_slice())
            .collect::<Result<Vec<_>, _>>()?;
        let exclusions = held
            .iter()
            .map(|m| m.as_ref().map(|a| a.as_slice()).transpose())
            .collect::<Result<Vec<_>, _>>()?;
        let mut outputs = writes
            .iter_mut()
            .map(|p| p.as_slice_mut())
            .collect::<Result<Vec<_>, _>>()?;
        stream(&inputs, &exclusions, &cfg, &mut outputs)
    };
    Ok(ok.then_some(planes))
}

#[pyfunction]
#[pyo3(signature = (frames, masks, operation, ddof, clipping=None))]
pub fn fused_exposures<'py>(
    py: Python<'py>,
    frames: Vec<Bound<'py, PyAny>>,
    masks: Vec<Option<Bound<'py, PyArrayDyn<u8>>>>,
    operation: &str,
    ddof: usize,
    clipping: Option<Options>,
) -> PyResult<Output<'py>> {
    let mode = match operation {
        "stats" => Mode::Stats,
        "average_ccd" => Mode::AverageCcd,
        "sum_ccd" => Mode::SumCcd,
        "median_ccd" => Mode::MedianCcd,
        _ => return Err(PyValueError::new_err("unknown fused reduction")),
    };
    if !masks.is_empty() && masks.len() != frames.len() {
        return Err(PyValueError::new_err("mask count differs from frame count"));
    }
    if !(2..=MAX_FRAMES).contains(&frames.len())
        || ddof >= frames.len()
        || (ddof != 0 && mode != Mode::Stats)
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    let clip = if let Some((center, scale, low, high, limit)) = clipping {
        if !matches!(center.as_str(), "median" | "mean")
            || !matches!(scale.as_str(), "std" | "mad_std")
            || !(1..=1000).contains(&limit)
            || !(1e-6..=1e6).contains(&low)
            || !(1e-6..=1e6).contains(&high)
        {
            return Ok(None);
        }
        Some(Clip {
            center_median: center == "median",
            mad: scale == "mad_std",
            low,
            high,
            limit,
        })
    } else {
        None
    };
    let cfg = Config { mode, ddof, clip };
    macro_rules! dispatch {
        ($($ty:ty),*) => {$(
            if frames[0].cast::<PyArrayDyn<$ty>>().is_ok() {
                return typed::<$ty>(py, &frames, &masks, cfg);
            }
        )*};
    }
    dispatch!(f64, f32, u16, i16, u32, i32, u8);
    Ok(None)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn selection_order_statistics() {
        for n in 1..=MAX_FRAMES {
            let values: Vec<_> = (0..n).map(|i| ((i * 23 + n) % 13) as f64).collect();
            let mut sorted = values.clone();
            sorted.sort_by(f64::total_cmp);
            for (k, &x) in sorted.iter().enumerate() {
                assert_eq!(rank(&mut values.clone(), k), x);
            }
            assert_eq!(
                select_median(&mut values.clone()),
                (sorted[n / 2] + sorted[(n - 1) / 2]) / 2.
            );
        }
    }

    #[test]
    fn clipped_tail_uses_preexisting_mask_last() {
        let n = TILE * 2 + 1;
        let (a, b, c, d) = (vec![0u16; n], vec![1; n], vec![10; n], vec![100; n]);
        let mut mask = vec![0; n];
        mask[n - 1] = 255;
        let (mut avg, mut err) = (vec![0.; n], vec![0.; n]);
        let cfg = Config {
            mode: Mode::AverageCcd,
            ddof: 0,
            clip: Some(Clip {
                center_median: false,
                mad: false,
                low: 1.,
                high: 1.,
                limit: 1,
            }),
        };
        assert!(stream(
            &[&a, &b, &c, &d],
            &[None, None, Some(&mask), None],
            &cfg,
            &mut [&mut avg, &mut err]
        ));
        assert_eq!(avg[0], 11. / 3.);
        assert_eq!(avg[n - 1], 0.5);
        assert_eq!(err[n - 1], 0.5 / 2f64.sqrt());
    }
}
