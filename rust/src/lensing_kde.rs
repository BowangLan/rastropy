//! Ordered scalar Gaussian density for two prewhitened lens distances.
//! Keep the GIL and borrow only aligned, contiguous float64 arrays.
use numpy::{PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

pub(crate) fn ordered_sum<const VALIDATED: bool>(
    points: &[f64],
    weights: &[f64],
    query: [f64; 2],
    diag: [f64; 2],
) -> Option<f64> {
    // Divide sequentially, just as in the two-dimensional reference.
    let norm = (1.0 / std::f64::consts::TAU) / diag[0] / diag[1];
    let mut value = 0.0;
    for (pair, &w) in points.chunks_exact(2).zip(weights) {
        if !VALIDATED
            && (!(0.0..=1.0).contains(&w) || !(pair[0].abs() <= 1e60 && pair[1].abs() <= 1e60))
        {
            return None;
        }
        let dx = pair[0] - query[0];
        let dy = pair[1] - query[1];
        let r2 = dx * dx + dy * dy;
        let k = (-r2 / 2.0).exp() * norm;
        value += w * k;
    }
    // Let the reference own log(0), including its warning location.
    (value.is_normal() && value > 0.0).then_some(value)
}

pub(crate) fn valid_samples(points: &[f64], weights: &[f64], diag: [f64; 2]) -> bool {
    points.len() == 2 * weights.len()
        && diag.iter().all(|x| (1e-12..=1e12).contains(x))
        && weights.iter().all(|w| (0.0..=1.0).contains(w))
        && points.iter().all(|v| v.abs() <= 1e60)
}

fn density(points: &[f64], weights: &[f64], query: [f64; 2], diag: [f64; 2]) -> Option<f64> {
    if points.len() != 2 * weights.len()
        || !diag.iter().all(|x| (1e-12..=1e12).contains(x))
        || !query.iter().all(|v| v.abs() <= 1e60)
    {
        return None;
    }
    ordered_sum::<false>(points, weights, query, diag)
}

/// Compare the live uint8 view directly with a private immutable snapshot.
#[pyfunction]
pub fn lensing_samples_match(samples: PyReadonlyArray2<'_, u8>, saved: &[u8]) -> PyResult<bool> {
    if !samples.is_c_contiguous() || samples.len() > (16 << 22) {
        return Ok(false);
    }
    Ok(samples.as_slice()? == saved)
}

#[pyfunction]
pub fn lensing_kde(
    points: PyReadonlyArray2<'_, f64>,
    weights: PyReadonlyArray1<'_, f64>,
    x: f64,
    y: f64,
    a: f64,
    b: f64,
) -> PyResult<Option<f64>> {
    if points.data().align_offset(std::mem::align_of::<f64>()) != 0
        || weights.data().align_offset(std::mem::align_of::<f64>()) != 0
    {
        return Err(PyValueError::new_err("native arrays must be aligned"));
    }
    if !(128..=(1 << 22)).contains(&weights.len())
        || points.shape() != [weights.len(), 2]
        || !points.is_c_contiguous()
        || !weights.is_c_contiguous()
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    Ok(density(
        points.as_slice()?,
        weights.as_slice()?,
        [x, y],
        [a, b],
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn preserve_order_and_normalization() {
        let p = [1., 2., 1., 2., 1., 2.];
        let diag = [3., 7.];
        let unit = (1.0 / std::f64::consts::TAU) / 3.0 / 7.0;
        let small = 2f64.powi(-54);
        let sum = density(&p, &[1., small, small], [1., 2.], diag).unwrap();
        assert_eq!(
            sum.to_bits(),
            ((unit + small * unit) + small * unit).to_bits()
        );
        assert_eq!(
            density(&p, &[0., 1., 0.], [1., 1.], diag),
            Some((-0.5_f64).exp() * unit)
        );
    }

    #[test]
    fn reject_bad_or_vanishing_densities() {
        let q = [0., 0.];
        let d = [1., 1.];
        for bad in [f64::NAN, f64::INFINITY, -1., 1.01] {
            assert_eq!(density(&q, &[bad], q, d), None);
        }
        assert_eq!(density(&q, &[1.], q, [1., 0.]), None);
        assert_eq!(density(&q, &[1.], [40., 50.], d), None);
        assert_eq!(density(&q, &[0.], q, d), None);
        assert_eq!(density(&q, &[1., 1.], q, d), None);
        assert_eq!(density(&[0., f64::NAN], &[1.], q, d), None);
    }
}
