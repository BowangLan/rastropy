//! Astropy's default no-axis sigma_clipped_stats on disjoint column slices.
//! Work on one compact scratch group at a time, keeping original row order.
//! This is intentionally different from sigma clipping a NaN-padded matrix.
use numpy::{Element, PyArray2, PyArray3, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::{exceptions::PyValueError, prelude::*};

const PASSES: usize = 5;
const LIMIT: usize = 4096;
const MAX_ROWS: usize = 32_000_000;
const MAX_GROUPS: usize = 4_000_000;
const MAX_TRACED_GROUPS: usize = 131_072;

trait Sample: Element + Copy + PartialOrd {
    fn valid(self) -> bool;
    fn summarize(current: &[Self], scratch: &mut Vec<Self>) -> Option<[Self; 3]>;
    fn limits(median: Self, std: Self) -> (Self, Self);
    fn count(n: usize) -> Self;
    fn nan() -> Self;
}

// The lower bound leaves room for cancellation, centering, squaring and
// division by 4096. The upper bound also covers intermediate partial sums.
macro_rules! implement {
    ($t:ty, $lo:expr, $hi:expr, $sum:path, $median:expr) => {
        impl Sample for $t {
            #[inline]
            fn valid(self) -> bool {
                self == 0.0 || ($lo..=$hi).contains(&self.abs())
            }

            fn summarize(current: &[Self], scratch: &mut Vec<Self>) -> Option<[Self; 3]> {
                // np.intp counts widen the division before storing a float32.
                // All other operations, including the square root, retain
                // the sample precision.
                let n = current.len() as f64;
                let mean = ((0.0 + $sum(current)) as f64 / n) as Self;
                scratch.clear();
                scratch.extend(current.iter().map(|&x| {
                    let delta = x - mean;
                    delta * delta
                }));
                let variance = ((0.0 + $sum(scratch)) as f64 / n) as Self;
                scratch.copy_from_slice(current);
                let median = ($median)(scratch)?;
                Some([mean, median, variance.sqrt()])
            }

            #[inline]
            fn limits(median: Self, std: Self) -> (Self, Self) {
                let radius = 3.0 * std;
                (median - radius, median + radius)
            }

            fn count(n: usize) -> Self {
                n as Self
            }
            fn nan() -> Self {
                Self::NAN
            }
        }
    };
}

implement!(
    f32,
    1.0 / 1_048_576.0,     // 2^-20
    281_474_976_710_656.0, // 2^48
    crate::grouped_f32::numpy_sum_f32,
    crate::grouped_f32::exact_median_f32
);

implement!(
    f64,
    1.0e-110,
    1.0e130,
    crate::pairwise_sum,
    |v: &mut [f64]| Some(crate::exact_median(v))
);

#[derive(Default)]
struct Work<T> {
    current: Vec<T>,
    scratch: Vec<T>,
}

fn clip<T: Sample>(
    work: &mut Work<T>,
    values: &[T],
    mask: Option<&[u8]>,
    mut trace: Option<&mut [T]>,
) -> Option<[T; 3]> {
    if values.is_empty() || values.len() > LIMIT {
        return None;
    }
    let current = &mut work.current;
    current.clear();
    if let Some(flags) = mask {
        // SigmaClip._sigmaclip_noaxis removes masked positions before
        // isfinite, keeping visit order even for hidden NaNs and infinities.
        if flags.len() != values.len() {
            return None;
        }
        for (&v, &flag) in values.iter().zip(flags) {
            match flag {
                0 => current.push(v),
                1 => (),
                _ => return None,
            }
        }
    } else {
        current.extend_from_slice(values);
    }
    // All-masked groups produce a tuple of masked constants. Column
    // assembly can then change dtype or warn, so defer the entire column.
    if current.is_empty() || !current.iter().all(|x| x.valid()) {
        return None;
    }
    for pass in 0..PASSES {
        let result = T::summarize(current, &mut work.scratch)?;
        let (lo, hi) = T::limits(result[1], result[2]);
        let previous = current.len();
        current.retain(|&x| x >= lo && x <= hi);
        if let Some(buf) = trace.as_deref_mut() {
            buf[3 * pass..3 * pass + 3].copy_from_slice(&[lo, hi, T::count(current.len())]);
        }
        if current.len() == previous {
            return Some(result);
        }
        if current.is_empty() {
            return None;
        }
    }
    // A rejection during the fifth pass changes the output population,
    // but the reference never performs a sixth rejection.
    T::summarize(current, &mut work.scratch)
}

type Output<'py, T> = Option<(Bound<'py, PyArray2<T>>, Option<Bound<'py, PyArray3<T>>>)>;

fn checked<'a, T: Element>(array: &'a PyReadonlyArray1<'_, T>) -> PyResult<&'a [T]> {
    if !array.is_c_contiguous() || array.data().align_offset(std::mem::align_of::<T>()) != 0 {
        return Err(PyValueError::new_err(
            "native clipped group buffers must be aligned and C-contiguous",
        ));
    }
    Ok(array.as_slice()?)
}

fn run<'py, T: Sample + Default>(
    py: Python<'py>,
    values: PyReadonlyArray1<'py, T>,
    boundaries: PyReadonlyArray1<'py, isize>,
    audit: bool,
    mask: Option<PyReadonlyArray1<'py, u8>>,
) -> PyResult<Output<'py, T>> {
    let x = checked(&values)?;
    let b = checked(&boundaries)?;
    let flags = mask.as_ref().map(checked).transpose()?;
    if flags.is_some_and(|m| m.len() != x.len()) {
        return Err(PyValueError::new_err("one mask byte per value required"));
    }
    if b.len() < 2
        || b[0] != 0
        || b.last().copied() != Some(x.len() as isize)
        || b.windows(2).any(|p| p[0] < 0 || p[0] >= p[1])
    {
        return Err(PyValueError::new_err(
            "native group boundaries must strictly partition all rows",
        ));
    }
    let groups = b.len() - 1;
    if x.len() > MAX_ROWS
        || groups > MAX_GROUPS
        || (audit && groups > MAX_TRACED_GROUPS)
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    // NumPy owns the returned data. No input is mutated, and the GIL stays
    // held while the borrowed slices are live. No partial result can escape.
    let out = PyArray2::<T>::zeros(py, [groups, 3], false);
    let history = audit.then(|| PyArray3::<T>::zeros(py, [groups, PASSES, 3], false));
    {
        let mut write = out.try_readwrite()?;
        let out = write.as_slice_mut()?;
        let mut trace = history.as_ref().map(|a| a.try_readwrite()).transpose()?;
        let mut logs = trace.as_mut().map(|w| w.as_slice_mut()).transpose()?;
        if let Some(s) = logs.as_deref_mut() {
            s.fill(T::nan());
        }
        let mut work = Work::default();
        for (k, span) in b.windows(2).enumerate() {
            let steps = logs
                .as_deref_mut()
                .map(|s| &mut s[k * 3 * PASSES..(k + 1) * 3 * PASSES]);
            let rows = span[0] as usize..span[1] as usize;
            let Some(summary) = clip(&mut work, &x[rows.clone()], flags.map(|m| &m[rows]), steps)
            else {
                return Ok(None);
            };
            out[k * 3..k * 3 + 3].copy_from_slice(&summary);
        }
    }
    Ok(Some((out, history)))
}

#[pyfunction(signature=(values, boundaries, audit=false, *, mask=None))]
pub fn segmented_sigma_f32<'py>(
    py: Python<'py>,
    values: PyReadonlyArray1<'py, f32>,
    boundaries: PyReadonlyArray1<'py, isize>,
    audit: bool,
    mask: Option<PyReadonlyArray1<'py, u8>>,
) -> PyResult<Output<'py, f32>> {
    run(py, values, boundaries, audit, mask)
}

#[pyfunction(signature=(values, boundaries, audit=false, *, mask=None))]
pub fn segmented_sigma_f64<'py>(
    py: Python<'py>,
    values: PyReadonlyArray1<'py, f64>,
    boundaries: PyReadonlyArray1<'py, isize>,
    audit: bool,
    mask: Option<PyReadonlyArray1<'py, u8>>,
) -> PyResult<Output<'py, f64>> {
    run(py, values, boundaries, audit, mask)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mask_precedes_finite_check_and_does_not_mutate_samples() {
        let mut work = Work::default();
        let data = [f64::NAN, -1., f64::INFINITY, 0., -1., 6.];
        let flags = [1, 0, 1, 1, 0, 0];
        let masked = clip(&mut work, &data, Some(&flags), None);
        assert_eq!(masked, clip(&mut work, &[-1., -1., 6.], None, None));
        assert!(masked.is_some());
        for m in [&[1u8; 6][..], &[0; 6], &[1; 5], &[1, 0, 1, 2, 0, 0]] {
            assert!(clip(&mut work, &data, Some(m), None).is_none());
        }
        assert_eq!(masked, clip(&mut work, &data, Some(&flags), None));
    }

    #[test]
    fn cascade_after_last_pass() {
        let mut x = vec![0.0; 64];
        x.extend([1.0, 10.0, 100.0, 1e3, 1e4, 1e5]);
        let mut steps = [f64::NAN; 15];
        let result = clip(&mut Work::default(), &x, None, Some(&mut steps)).unwrap();
        assert_eq!(
            steps.chunks(3).map(|p| p[2]).collect::<Vec<_>>(),
            [69., 68., 67., 66., 65.]
        );
        assert_eq!(result[0], 1. / 65.);
        assert_eq!(result[1], 0.);
        assert!(result[2] > 0.);
    }

    #[test]
    fn exact_three_sigma_and_reuse() {
        let mut work = Work::default();
        let mut x = [0.0f32; 18];
        x[0] = -3.;
        x[17] = 3.;
        assert_eq!(clip(&mut work, &x, None, None), Some([0., 0., 1.]));
        assert_eq!(
            clip(&mut work, &[-0.], None, None)
                .unwrap()
                .map(f32::to_bits),
            [0, 0, 0]
        );
        assert_eq!(
            clip(&mut work, &[2.; LIMIT], None, None),
            Some([2., 2., 0.])
        );
        for x in [
            &[][..],
            &[f32::NAN],
            &[f32::INFINITY],
            &[1e-9],
            &[1.; LIMIT + 1],
        ] {
            assert!(clip(&mut work, x, None, None).is_none());
        }
    }

    #[test]
    fn analytic_linear_cases() {
        for n in 1..=LIMIT {
            let x: Vec<_> = (0..n).map(|i| i as f64).collect();
            let r = clip(&mut Work::default(), &x, None, None).unwrap();
            let last = (n - 1) as f64;
            assert_eq!(r, [last / 2., last / 2., (last * (last + 2.) / 12.).sqrt()]);
        }
    }
}
