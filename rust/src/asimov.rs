//! Normalization-only predictions for independent ON/OFF spectra.
use numpy::{IntoPyArray, PyArray1, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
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
    let mut values = vec![0.0; 2 * n];
    let (signal, counts) = values.split_at_mut(n);
    let mut valid = true;
    for (row, &anchor) in anchors.iter().enumerate() {
        if !(1e-30..=1e30).contains(&anchor) || norm == anchor {
            // At the anchor Gammapy can refresh its full response model.
            return None;
        }
        let ratio = norm / anchor;
        let start = row * width;
        let end = start + width;
        let src = &template[start..end];
        let bg = &background[start..end];
        let prediction = &mut signal[start..end];
        let observed = &mut counts[start..end];
        // Keep both destinations in order and check the range in the same
        // pass. Nothing is published if a lane fails the predicate.
        for i in 0..width {
            let (x, b) = (src[i], bg[i]);
            valid &= (0.0..=1e30).contains(&x) & (0.0..=1e30).contains(&b);
            let v = 0.0 + x * ratio;
            prediction[i] = v;
            observed[i] = v + b;
        }
    }
    valid.then_some(values)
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
    // Hold the GIL throughout. Form slices only after validating all
    // addresses, including zero-length and read-only NumPy views.
    for a in [&template, &background, &anchors] {
        if a.data().align_offset(std::mem::align_of::<f64>()) != 0 {
            return Err(PyValueError::new_err("native arrays must be aligned"));
        }
    }
    if !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(None);
    }
    let result = predict(
        template.as_slice()?,
        background.as_slice()?,
        anchors.as_slice()?,
        norm,
    );
    Ok(result.map(|v| v.into_pyarray(py)))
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
        for x in [f64::NAN, f64::INFINITY, -1.0, 1e31] {
            for i in [0, 31, 63, 64, 127] {
                let mut bad = [1.; 128];
                bad[i] = x;
                let good = [1.; 128];
                assert!(predict(&bad, &good, &[1., 2.], 0.5).is_none());
                assert!(predict(&good, &bad, &[1., 2.], 0.5).is_none());
            }
        }
        assert!(predict(&[0.], &[], &[1.], 2.).is_none());
        assert!(predict(&[0.], &[-1.], &[1.], 2.).is_none());
        assert!(predict(&[f64::NAN], &[0.], &[1.], 2.).is_none());
    }
}
