//! Normalization-only predictions for independent ON/OFF spectra.
use numpy::{IntoPyArray, PyArray1, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::prelude::*;

fn predict(template: &[f64], background: &[f64], anchors: &[f64], norm: f64) -> Option<Vec<f64>> {
    let n = template.len();
    if n == 0
        || n != background.len()
        || anchors.is_empty()
        || n % anchors.len() != 0
        || !(norm > 0.0 && norm <= 1e30)
    {
        return None;
    }
    let width = n / anchors.len();
    let mut values = Vec::with_capacity(2 * n);
    for (&anchor, row) in anchors.iter().zip(template.chunks_exact(width)) {
        if !(1e-30..=1e30).contains(&anchor) || norm == anchor {
            // At the anchor Gammapy can refresh its full response model.
            return None;
        }
        let ratio = norm / anchor;
        for &v in row {
            if !(0.0..=1e30).contains(&v) {
                return None;
            }
            // The reference stacks into a fresh, positive-zero signal map.
            values.push(0.0 + v * ratio);
        }
    }
    for (i, &b) in background.iter().enumerate() {
        if !(0.0..=1e30).contains(&b) {
            return None;
        }
        values.push(values[i] + b);
    }
    Some(values)
}

#[pyfunction]
pub fn asimov_counts<'py>(
    py: Python<'py>,
    template: PyReadonlyArray1<'py, f64>,
    background: PyReadonlyArray1<'py, f64>,
    anchors: PyReadonlyArray1<'py, f64>,
    norm: f64,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    if template.len() > (1 << 20)
        || background.len() != template.len()
        || anchors.len() > 1024
        || !template.is_c_contiguous()
        || !background.is_c_contiguous()
        || !anchors.is_c_contiguous()
    {
        return Ok(None);
    }
    let t = crate::owned_f64(&template)?;
    let b = crate::owned_f64(&background)?;
    let a = crate::owned_f64(&anchors)?;
    if !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(None);
    }
    Ok(predict(&t, &b, &a, norm).map(|v| v.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ordered_blocks() {
        let tiny = f64::from_bits(1);
        let v = predict(&[tiny, -0.0, 3., 4.], &[0., -0., 0.25, 1.], &[1., 4.], 2.).unwrap();
        assert_eq!(v, [tiny * 2., 0., 1.5, 2., tiny * 2., 0., 1.75, 3.]);
        assert_eq!(v[1].to_bits(), 0);
        assert_eq!(v[5].to_bits(), 0);
    }

    #[test]
    fn declines_invalid_and_refresh_trials() {
        for x in [f64::NAN, f64::INFINITY, -0., -1., 1., 1e31] {
            assert!(predict(&[1.], &[1.], &[1.], x).is_none());
        }
        for a in [&[][..], &[0.], &[3., 2.], &[f64::NAN]] {
            assert!(predict(&[0.], &[1.], a, 2.).is_none());
        }
        assert!(predict(&[0.], &[], &[1.], 2.).is_none());
        assert!(predict(&[0.], &[-1.], &[1.], 2.).is_none());
        assert!(predict(&[f64::NAN], &[0.], &[1.], 2.).is_none());
    }
}
