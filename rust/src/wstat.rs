//! Profile the Poisson background at a trial spectral normalization.
//! NumPy evaluates the logarithms. Batched fits preserve two reduction levels.
use numpy::{
    PyArray2, PyArrayDescrMethods, PyArrayMethods, PyReadonlyArray2, PyUntypedArrayMethods,
};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const MAX_BINS: usize = 1 << 20;

fn profile(cols: &[f64], ratio: f64, out: &mut [f64]) -> bool {
    if !(1e-60..=1e60).contains(&ratio.abs()) {
        return false;
    }
    let n = cols.len() / 4;
    let (template, rest) = cols.split_at(n);
    let (on, rest) = rest.split_at(n);
    let (off, alpha) = rest.split_at(n);
    let (prediction, rest) = out.split_at_mut(n);
    let (first, rest) = rest.split_at_mut(n);
    let (log_on, log_off) = rest.split_at_mut(n);
    for i in 0..n {
        let (x, p, q, a) = (template[i], on[i], off[i], alpha[i]);
        if !((0.0..=1e30).contains(&x)
            && (0.0..=1e20).contains(&p)
            && (0.0..=1e20).contains(&q)
            && (1e-20..=1e10).contains(&a))
        {
            return false;
        }

        // Map multiplication preserves the sign of zero, but stacking the
        // result into a positive-zero accumulator can change it.
        let raw = x * ratio;
        let signal = 0.0 + raw;
        let c = a * (p + q) - (1.0 + a) * signal;
        let d = (c * c + 4.0 * a * (a + 1.0) * q * signal).sqrt();
        let background = (c + d) / (2.0 * a * (a + 1.0));
        let source = signal + a * background;
        if !background.is_finite() || (p != 0.0 && source <= 0.0) || (q != 0.0 && background <= 0.0)
        {
            // Cancellation or a degenerate likelihood. Preserve NumPy's
            // warning and nan_to_num behavior by declining the entire trial.
            return false;
        }
        prediction[i] = raw;
        first[i] = signal + (1.0 + a) * background;
        // Stock uses where(count == 0, +0, -count * log(...)). With the
        // matching +0 coefficient the safe placeholder gives exactly +0.
        log_on[i] = if p == 0.0 { 1.0 } else { source };
        log_off[i] = if q == 0.0 { 1.0 } else { background };
    }
    true
}

#[pyfunction]
pub fn wstat_profile<'py>(
    py: Python<'py>,
    columns: PyReadonlyArray2<'py, f64>,
    ratio: f64,
) -> PyResult<Option<Bound<'py, PyArray2<f64>>>> {
    let n = columns.shape()[1];
    if columns.shape()[0] != 4
        || !(1..=MAX_BINS).contains(&n)
        || !columns.is_c_contiguous()
        || columns.dtype().is_native_byteorder() != Some(true)
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    if columns.data().align_offset(std::mem::align_of::<f64>()) != 0 {
        return Err(PyValueError::new_err("native arrays must be aligned"));
    }
    let input = columns.as_slice()?;
    let out = PyArray2::zeros(py, [4, n], false);
    let accepted = profile(input, ratio, out.try_readwrite()?.as_slice_mut()?);
    Ok(accepted.then_some(out))
}

// Each mask row is a separate observation. Gammapy runs np.sum on the
// boolean selection of each, then adds those scalars from left to right.
fn total(fixed: &[f64], work: &[f64], mask: &[u8], width: usize) -> Option<f64> {
    let n = mask.len();
    let mut selected = Vec::with_capacity(width);
    let mut sum = 0.0;
    for (j, row) in mask.chunks_exact(width).enumerate() {
        selected.clear();
        for (k, &keep) in row.iter().enumerate() {
            if keep == 0 {
                continue;
            }
            let i = j * width + k;
            let terms = work[i] + fixed[i] * work[n + i] + fixed[n + i] * work[2 * n + i];
            let stat = 2.0 * terms + fixed[2 * n + i];
            if keep != 1 || !stat.is_finite() {
                return None;
            }
            selected.push(stat);
        }
        sum += 0.0 + crate::pairwise_sum(&selected);
    }
    sum.is_finite().then_some(sum)
}

#[pyfunction]
pub fn wstat_total(
    fixed: PyReadonlyArray2<'_, f64>,
    work: PyReadonlyArray2<'_, f64>,
    mask: PyReadonlyArray2<'_, u8>,
) -> PyResult<Option<f64>> {
    let (rows, width) = (mask.shape()[0], mask.shape()[1]);
    if !(1..=1024).contains(&rows)
        || !(1..=8192).contains(&width)
        || rows * width > MAX_BINS
        || !mask.is_c_contiguous()
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    for a in [&fixed, &work] {
        if a.shape() != [3, rows * width]
            || !a.is_c_contiguous()
            || a.dtype().is_native_byteorder() != Some(true)
        {
            return Ok(None);
        }
        if a.data().align_offset(std::mem::align_of::<f64>()) != 0 {
            return Err(PyValueError::new_err("native arrays must be aligned"));
        }
    }
    Ok(total(
        fixed.as_slice()?,
        work.as_slice()?,
        mask.as_slice()?,
        width,
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn selection_and_observation_order() {
        let mask = [1, 1, 1, 1, 0, 0, 0, 0];
        let mut work = [0.; 24];
        work[..4].copy_from_slice(&[5e17, 0., -5e17, 1.]);
        // Combining the four bins before summing would yield 2.
        assert_eq!(total(&[0.; 24], &work, &mask, 2), Some(0.));
        assert_eq!(total(&[0.; 24], &work, &mask, 4), Some(2.));
        assert_eq!(total(&[0.; 24], &work, &[2; 8], 2), None);
        assert_eq!(total(&[0.; 24], &work, &[0; 8], 2).unwrap().to_bits(), 0);
    }

    #[test]
    fn zero_bins_and_negative_predictions() {
        let mut out = [0.0; 8];
        assert!(profile(&[0., 2., 0., 3., 0., 4., 0.25, 1.], -1., &mut out));
        assert_eq!(out[0].to_bits(), (-0.0f64).to_bits());
        assert_eq!(out[1], -2.);
        assert_eq!(out[2].to_bits(), 0);
        assert_eq!(out[4], 1.);
        assert_eq!(out[6], 1.);
        assert_eq!(out[7], (11. + 57.0f64.sqrt()) / 4.);
        assert_eq!(out[5], out[7] - 2.);
    }

    #[test]
    fn range_and_cancellation() {
        let mut out = [0.; 4];
        for r in [0., f64::NAN, f64::INFINITY, 1e61, 1e-61] {
            assert!(!profile(&[1.; 4], r, &mut out));
        }
        for i in 0..4 {
            for value in [f64::NAN, -1., 1e31] {
                let mut cols = [1.; 4];
                cols[i] = value;
                assert!(!profile(&cols, 1., &mut out));
            }
        }
        assert!(!profile(&[1., 1., 1., 0.], 1., &mut out));
        assert!(!profile(&[1., 1., 1., 1.], 1e55, &mut out));
        assert!(!profile(&[1., 1., 1., 1.], -1e55, &mut out));
    }
}
