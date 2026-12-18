//! Per-energy-bin residuals and quadratic likelihood profiles. Gammapy
//! supplies the fitted spline coefficients, handles upper limits, masks
//! and reduces the original statistic array in its original order.
use numpy::{
    PyArray1, PyArrayDescrMethods, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2,
    PyUntypedArrayMethods,
};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

// A row consists of m+3 knots followed by m coefficients. Use the
// right-hand interval at a knot and extend the end pieces outside the
// domain. Keep both stages of the Cox-de Boor recurrence in binary64.
fn quadratic(row: &[f64], x: f64) -> Option<f64> {
    let m = (row.len() - 3) / 2;
    let (t, c) = row.split_at(m + 3);
    let j = t[3..m].partition_point(|&knot| knot <= x) + 2;
    let (a, b, d, e) = (t[j - 1], t[j], t[j + 1], t[j + 2]);
    if !(a.abs() <= 1e30 && e.abs() <= 1e30 && a <= b && d <= e && d - b >= 1e-20) {
        return None;
    }
    let coefficients = &c[j - 2..=j];
    if !coefficients.iter().all(|v| v.abs() <= 1e60) {
        return None;
    }
    let scale = 1.0 / (d - b);
    let left = (0.0 + scale * (d - x)) / (d - a);
    let right = (scale * (x - b)) / (e - b);
    let l = 0.0 + left * (d - x);
    let center = left * (x - a) + right * (e - x);
    let r = right * (x - b);
    Some(0.0 + coefficients[0] * l + coefficients[1] * center + coefficients[2] * r)
}

fn values(rows: &[f64], width: usize, model: &[f64], out: &mut [f64]) -> Option<()> {
    for ((row, &x), value) in rows.chunks_exact(width).zip(model).zip(out) {
        if !(-1e30..=1e30).contains(&x) {
            return None;
        }
        *value = if width == 3 {
            let y = row[0];
            let sigma = if x >= y { row[2] } else { row[1] };
            if !(y.abs() <= 1e30 && (1e-80..=1e30).contains(&sigma)) {
                return None;
            }
            let residual = (x - y) / sigma;
            residual * residual
        } else {
            quadratic(row, x)?
        };
    }
    Some(())
}

#[pyfunction]
pub fn flux_statistics<'py>(
    py: Python<'py>,
    rows: PyReadonlyArray2<'py, f64>,
    model: PyReadonlyArray1<'py, f64>,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    let (n, width) = (rows.shape()[0], rows.shape()[1]);
    if !(1..=1_048_576).contains(&n)
        || model.len() != n
        || !(width == 3 || ((9..=2051).contains(&width) && width % 2 == 1))
        || n * width > 33_554_432
        || !rows.is_c_contiguous()
        || !model.is_c_contiguous()
        || rows.dtype().is_native_byteorder() != Some(true)
        || model.dtype().is_native_byteorder() != Some(true)
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    if [rows.data(), model.data()]
        .iter()
        .any(|p| p.align_offset(std::mem::align_of::<f64>()) != 0)
    {
        return Err(PyValueError::new_err("native arrays must be aligned"));
    }
    let out = PyArray1::zeros(py, [n], false);
    let ok = values(
        rows.as_slice()?,
        width,
        model.as_slice()?,
        out.try_readwrite()?.as_slice_mut()?,
    );
    Ok(ok.map(|()| out))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn quadratic_bernstein_and_extrapolation() {
        let row = [0., 0., 0., 1., 1., 1., 1., 3., 8.];
        for i in -32..=64 {
            let x = f64::from(i) / 32.;
            assert_eq!(quadratic(&row, x), Some(1. + 4. * x + 3. * x * x));
        }
    }

    #[test]
    fn asymmetric_errors_and_refusals() {
        let mut out = [0.; 3];
        let rows = [1., 2., 4.].repeat(3);
        assert!(values(&rows, 3, &[-1., 1., 3.], &mut out).is_some());
        assert_eq!(out, [1., 0., 0.25]);
        assert!(values(&[1., 0., 1.], 3, &[0.], &mut out).is_none());
        assert!(values(&rows, 3, &[0., f64::NAN, 0.], &mut out).is_none());
        assert!(quadratic(&[1.; 9], 1.).is_none());
    }
}
