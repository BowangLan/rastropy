//! Leading-axis reductions for CCDProc and Astropy. Only the independent
//! detector positions are tiled. Every sum is evaluated in frame order.
use numpy::{
    ndarray::IxDyn, PyArrayDescrMethods, PyArrayDyn, PyArrayMethods, PyUntypedArrayMethods,
};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const TILE: usize = 512;
const MAX_FRAMES: usize = 64;

#[derive(Debug, Clone, Copy, PartialEq)]
pub(crate) enum Mode {
    Mean,
    Sum,
    Std,
    Var,
    Median,
    Stats,
    AverageCcd,
    SumCcd,
    MedianCcd,
}

impl Mode {
    pub(crate) fn planes(self) -> usize {
        match self {
            Self::Stats => 3,
            Self::AverageCcd | Self::SumCcd | Self::MedianCcd => 2,
            _ => 1,
        }
    }
}

#[inline]
fn valid_or_missing(v: f64) -> bool {
    let a = v.to_bits() & 0x7fff_ffff_ffff_ffff;
    // Skip quiet NaNs. Infinities and signaling NaNs require reference handling.
    a == 0
        || (1e-100_f64.to_bits()..=1e100_f64.to_bits()).contains(&a)
        || a >= 0x7ff8_0000_0000_0000
}

#[inline]
fn median(values: &mut [f64]) -> f64 {
    let n = values.len();
    let (lower, mid, _) = values.select_nth_unstable_by(n / 2, f64::total_cmp);
    let lo = if n % 2 == 0 {
        lower.iter().copied().fold(f64::NEG_INFINITY, f64::max)
    } else {
        *mid
    };
    // np.ma.median duplicates the middle value for odd counts and sums
    // with a positive zero identity. The latter matters for negative zero.
    ((0.0 + lo) + *mid) / 2.0
}

pub(crate) fn reduce(
    data: &[f64],
    mask: Option<&[u8]>,
    mode: Mode,
    ddof: usize,
    out: &mut [&mut [f64]],
) -> bool {
    let pixels = out[0].len();
    let frames = data.len() / pixels;
    let want_median = matches!(mode, Mode::Median | Mode::Stats | Mode::MedianCcd);
    let want_var = !matches!(
        mode,
        Mode::Mean | Mode::Sum | Mode::Median | Mode::MedianCcd
    );
    for begin in (0..pixels).step_by(TILE) {
        let len = TILE.min(pixels - begin);
        let mut sums = [0.; TILE];
        let mut counts = [0_u8; TILE];
        let mut squares = [0.; TILE];
        for j in 0..frames {
            let k = j * pixels + begin;
            let row = &data[k..k + len];
            let excluded = mask.map(|v| &v[k..k + len]);
            let mut bad = false;
            for i in 0..len {
                let v = row[i];
                bad |= !valid_or_missing(v);
                let keep = !v.is_nan() && excluded.map_or(true, |m| m[i] == 0);
                counts[i] += keep as u8;
                sums[i] += if keep { v } else { 0. };
            }
            if bad {
                return false;
            }
        }
        for i in 0..len {
            let n = counts[i] as usize;
            if n <= ddof {
                return false; // original empty-slice or degrees-of-freedom warning
            }
            let mean = sums[i] / n as f64;
            out[0][begin + i] = if matches!(mode, Mode::Sum | Mode::SumCcd) {
                sums[i]
            } else {
                mean
            };
            sums[i] = mean;
        }
        if want_var {
            for j in 0..frames {
                let k = j * pixels + begin;
                let row = &data[k..k + len];
                let excluded = mask.map(|v| &v[k..k + len]);
                for i in 0..len {
                    let v = row[i];
                    let keep = !v.is_nan() && excluded.map_or(true, |m| m[i] == 0);
                    let delta = if keep { v - sums[i] } else { 0. };
                    squares[i] += delta * delta;
                }
            }
            let dst = &mut out[mode.planes() - 1][begin..begin + len];
            for i in 0..len {
                let n = counts[i] as usize;
                let variance = squares[i] / (n - ddof) as f64;
                dst[i] = match mode {
                    Mode::Var => variance,
                    Mode::AverageCcd => variance.sqrt() / (n as f64).sqrt(),
                    // CCDProc multiplies by the retained count *after* dividing.
                    Mode::SumCcd => (variance.sqrt() / (n as f64).sqrt()) * n as f64,
                    _ => variance.sqrt(),
                };
            }
        }
        if want_median {
            let (primary, extra) = out.split_at_mut(1);
            let dst = &mut primary[0][begin..begin + len];
            let mut scratch = [0.; MAX_FRAMES];
            for (i, slot) in dst.iter_mut().enumerate() {
                let mut n = 0;
                for j in 0..frames {
                    let k = j * pixels + begin + i;
                    let v = data[k];
                    if !v.is_nan() && mask.map_or(true, |m| m[k] == 0) {
                        scratch[n] = v;
                        n += 1;
                    }
                }
                let center = median(&mut scratch[..n]);
                if mode == Mode::Stats {
                    extra[0][begin + i] = center;
                } else {
                    *slot = center;
                    if mode == Mode::MedianCcd {
                        for value in &mut scratch[..n] {
                            *value = (*value - center).abs();
                        }
                        extra[0][begin + i] =
                            (median(&mut scratch[..n]) * 1.482602218505602) / (n as f64).sqrt();
                    }
                }
            }
        }
    }
    true
}

#[pyfunction]
#[pyo3(signature = (stack, operation, ddof, mask=None))]
pub fn exposure_reduce<'py>(
    py: Python<'py>,
    stack: &Bound<'py, PyArrayDyn<f64>>,
    operation: &str,
    ddof: usize,
    mask: Option<&Bound<'py, PyArrayDyn<u8>>>,
) -> PyResult<Option<Vec<Bound<'py, PyArrayDyn<f64>>>>> {
    let mode = match operation {
        "mean" => Mode::Mean,
        "sum" => Mode::Sum,
        "std" => Mode::Std,
        "var" => Mode::Var,
        "median" => Mode::Median,
        "stats" => Mode::Stats,
        "average_ccd" => Mode::AverageCcd,
        "sum_ccd" => Mode::SumCcd,
        "median_ccd" => Mode::MedianCcd,
        _ => return Err(PyValueError::new_err("unknown exposure reduction")),
    };
    let shape = stack.shape();
    if stack.dtype().is_native_byteorder() != Some(true)
        || !stack.is_c_contiguous()
        || stack.data().align_offset(std::mem::align_of::<f64>()) != 0
    {
        return Err(PyValueError::new_err(
            "expected an aligned native C-order exposure stack",
        ));
    }
    if mask.is_some_and(|m| m.shape() != shape || !m.is_c_contiguous()) {
        return Err(PyValueError::new_err(
            "mask must have matching shape and C order",
        ));
    }
    if !(2..=4).contains(&shape.len())
        || !(2..=MAX_FRAMES).contains(&shape[0])
        || !(4096..=67_108_864).contains(&stack.len())
        || stack.len() / shape[0] < 1024
        || ddof >= shape[0]
        || (ddof > 0 && !matches!(mode, Mode::Std | Mode::Var | Mode::Stats))
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    let planes = (0..mode.planes())
        .map(|_| PyArrayDyn::zeros(py, IxDyn(&shape[1..]), false))
        .collect::<Vec<_>>();
    // Never borrow raw NumPy boolean storage as Rust bool. A uint8 view
    // accepts every bit pattern and preserves nonzero mask semantics.
    let ok = {
        let input = stack.try_readonly()?;
        let held = mask.map(|a| a.try_readonly()).transpose()?;
        let exclusions = held.as_ref().map(|a| a.as_slice()).transpose()?;
        let mut writes = planes
            .iter()
            .map(|p| p.try_readwrite())
            .collect::<Result<Vec<_>, _>>()?;
        let mut slices = writes
            .iter_mut()
            .map(|p| p.as_slice_mut())
            .collect::<Result<Vec<_>, _>>()?;
        reduce(input.as_slice()?, exclusions, mode, ddof, &mut slices)
    };
    Ok(ok.then_some(planes))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ordered_summary_and_last_pixel() {
        let p = 2 * TILE + 1;
        let mut data = vec![0.; 6 * p];
        for (row, v) in data.chunks_mut(p).zip([3., f64::NAN, 1., 5., 7., 9.]) {
            row.fill(v);
        }
        let mut mask = vec![0; data.len()];
        mask[6 * p - 1] = 255;
        let (mut a, mut b, mut c) = (vec![0.; p], vec![0.; p], vec![0.; p]);
        assert!(reduce(
            &data,
            Some(&mask),
            Mode::Stats,
            1,
            &mut [&mut a, &mut b, &mut c]
        ));
        assert_eq!((a[0], b[0], c[0]), (5., 5., 10_f64.sqrt()));
        assert_eq!(
            (a[p - 1], b[p - 1], c[p - 1]),
            (4., 4., (20_f64 / 3.).sqrt())
        );
        assert!(!reduce(
            &data,
            Some(&mask),
            Mode::Stats,
            4,
            &mut [&mut a, &mut b, &mut c]
        ));
    }

    #[test]
    fn ccd_sum_uncertainty_order_and_domain() {
        let data = [3., f64::NAN, 4., 5.];
        let (mut a, mut b) = ([0.], [0.]);
        assert!(reduce(&data, None, Mode::SumCcd, 0, &mut [&mut a, &mut b]));
        assert_eq!(a[0], 12.);
        assert_eq!(b[0], (2_f64 / 3.).sqrt() / 3_f64.sqrt() * 3.);
        for x in [
            f64::INFINITY,
            1e200,
            1e-110,
            f64::from_bits(0x7ff0_0000_0000_0001),
        ] {
            assert!(!valid_or_missing(x));
        }
        assert_eq!(median(&mut [-0., -0.]).to_bits(), 0);
    }
}
