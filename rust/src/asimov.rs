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
    let mut values = vec![0.0; 2 * n];
    fill(template, background, anchors, norm, &mut values).then_some(values)
}

// Callers establish a nonempty rectangular response and two output planes.
fn fill(
    template: &[f64],
    background: &[f64],
    anchors: &[f64],
    norm: f64,
    values: &mut [f64],
) -> bool {
    let width = template.len() / anchors.len();
    let (signal, counts) = values.split_at_mut(template.len());
    let mut valid = true;
    for (row, &anchor) in anchors.iter().enumerate() {
        if !(1e-30..=1e30).contains(&anchor) || norm == anchor {
            // At the anchor Gammapy can refresh its full response model.
            return false;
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
    valid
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

// One trial-major allocation. The Python consumer uses Gammapy WStat
// and SciPy on the trial axis, retaining a separate reduction per spectrum.
fn grid(template: &[f64], background: &[f64], anchors: &[f64], norms: &[f64]) -> Option<Vec<f64>> {
    let n = template.len();
    if n == 0
        || background.len() != n
        || !(1..=1024).contains(&anchors.len())
        || n % anchors.len() != 0
        || n / anchors.len() > 1024
        || !(1..=101).contains(&norms.len())
        || n.checked_mul(norms.len())? > (1 << 18)
    {
        return None;
    }
    let mut values = vec![0.0; 2 * n * norms.len()];
    for (&norm, dst) in norms.iter().zip(values.chunks_exact_mut(2 * n)) {
        if !(norm > 0.0 && norm <= 1e30) || !fill(template, background, anchors, norm, dst) {
            return None;
        }
    }
    Some(values)
}

#[pyfunction]
pub fn asimov_grid<'py>(
    py: Python<'py>,
    template: PyReadonlyArray1<'py, f64>,
    background: PyReadonlyArray1<'py, f64>,
    anchors: PyReadonlyArray1<'py, f64>,
    norms: PyReadonlyArray1<'py, f64>,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    if !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(None);
    }
    for a in [&template, &background, &anchors, &norms] {
        if !a.is_c_contiguous() || a.is_empty() || a.len() > (1 << 18) {
            return Ok(None);
        }
        if a.data().align_offset(std::mem::align_of::<f64>()) != 0 {
            return Err(PyValueError::new_err("native arrays must be aligned"));
        }
    }
    let result = grid(
        template.as_slice()?,
        background.as_slice()?,
        anchors.as_slice()?,
        norms.as_slice()?,
    );
    Ok(result.map(|v| v.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn trial_major_grid_agrees_with_ordered_scalar_calls() {
        let x = [0.0, -0.0, 3.0, 1e-200, 1e30, f64::from_bits(1)];
        let b = [0.0, 1e15, 0.25, 0.5, 1.0, -0.0];
        let a = [1.0, 4.0];
        let norms = [1e-30, 0.11, 3.5, 1e30];
        let y = grid(&x, &b, &a, &norms).unwrap();
        for (&v, row) in norms.iter().zip(y.chunks_exact(12)) {
            let one = predict(&x, &b, &a, v).unwrap();
            assert!(row
                .iter()
                .zip(&one)
                .all(|(l, r)| l.to_bits() == r.to_bits()));
        }
    }

    #[test]
    fn grid_declines_whole_batch_and_limits_workspace() {
        let a = [1.0, 2.0];
        let v = [0.4; 101];
        for bad in [0.0, -1.0, 1.0, 2.0, 1e31, f64::NAN, f64::INFINITY] {
            let mut trial = v;
            trial[100] = bad;
            assert!(grid(&a, &a, &a, &trial).is_none());
        }
        for bad in [&[][..], &[0.4; 102]] {
            assert!(grid(&a, &a, &a, bad).is_none());
        }
        let x = [0.0; 4096];
        assert!(grid(&x, &x, &[1.0; 4], &v[..64]).is_some());
        assert!(grid(&x, &x, &[1.0; 4], &v[..65]).is_none());
        assert!(grid(&x, &x, &[1.0; 3], &v[..4]).is_none());
        assert!(grid(&x, &x, &a, &v[..4]).is_none());
        assert!(grid(&x, &x, &[], &v).is_none());
        assert!(grid(&a, &x, &a, &v).is_none());
    }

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
