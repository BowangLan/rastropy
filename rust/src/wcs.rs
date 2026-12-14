//! Bounded ordinary two-dimensional TAN WCS transforms. WCSLIB supplies state.
use numpy::{ndarray::Array2, IntoPyArray, PyArray2, PyReadonlyArray1, PyReadonlyArray2};
use pyo3::{exceptions::PyValueError, prelude::*};

#[pyfunction]
pub fn tan_transform<'py>(
    py: Python<'py>,
    coordinates: PyReadonlyArray2<'py, f64>,
    state: PyReadonlyArray1<'py, f64>,
    origin: i64,
    inverse: bool,
) -> PyResult<Option<Bound<'py, PyArray2<f64>>>> {
    use numpy::PyUntypedArrayMethods;
    if coordinates.shape()[1] != 2 {
        return Err(PyValueError::new_err(
            "native TAN coordinates must have shape (N,2)",
        ));
    }
    if !coordinates.is_c_contiguous() {
        return Err(PyValueError::new_err(
            "native TAN coordinates must be C-contiguous",
        ));
    }
    let values = crate::owned_f64(&coordinates)?;
    let state = crate::owned_f64(&state)?;
    if state.len() != 10
        || !(origin == 0 || origin == 1)
        || state.iter().any(|v| !v.is_finite())
        || values.iter().any(|v| !v.is_finite())
    {
        return Err(PyValueError::new_err(
            "invalid native TAN state or coordinates",
        ));
    }
    let (a, b, c, d) = (state[0], state[1], state[2], state[3]);
    let determinant = a * d - b * c;
    let maximum = a.abs().max(b.abs()).max(c.abs()).max(d.abs());
    if maximum == 0.0
        || maximum > 1.0
        || determinant.abs() / (2.0 * maximum) < 1e-5
        || maximum * maximum / determinant.abs() > 100.0
        || state[4].abs() > 1e8
        || state[5].abs() > 1e8
        || !(0.0..=360.0).contains(&state[6])
        || state[7].abs() > 0.985
        || !(0.17..=1.0).contains(&state[8])
        || (state[7] * state[7] + state[8] * state[8] - 1.0).abs() > 1e-12
        || (state[9] - 180.0 / std::f64::consts::PI).abs() > 1e-12
    {
        return Err(PyValueError::new_err(
            "outside native TAN coefficient domain",
        ));
    }
    let rows = values.len() / 2;
    let output = py.detach(move || {
        let mut output = Vec::with_capacity(values.len());
        let degrees = state[9];
        let (s0, c0) = (state[7], state[8]);
        for pair in values.chunks_exact(2) {
            if !inverse {
                // Astropy preoffset_array adds one before WCSLIB subtracts
                // CRPIX. Combining the offsets changes rounding where the
                // addition crosses a floating-point exponent boundary.
                let (pixel_x, pixel_y) = if origin == 0 {
                    (pair[0] + 1.0, pair[1] + 1.0)
                } else {
                    (pair[0], pair[1])
                };
                let dx = pixel_x - state[4];
                let dy = pixel_y - state[5];
                let x = a * dx + b * dy;
                let y = c * dx + d * dy;
                if x.abs() > 10.0 || y.abs() > 10.0 {
                    return None;
                }
                let xr = x / degrees;
                let yr = y / degrees;
                let denominator = c0 - yr * s0;
                let lon = (state[6] + xr.atan2(denominator) * degrees).rem_euclid(360.0);
                let lat = (s0 + yr * c0).atan2(xr.hypot(denominator)) * degrees;
                // Preserve observable longitude presentation and conditioning.
                // WCSLIB's exact-angle branches can return exact zero where
                // its stored Euler coefficients leave a tiny libm residual.
                // Delegate sensitive outputs rather than rounding them here.
                if lon < 1e-7 || 360.0 - lon < 1e-7 || lat.abs() < 1e-7 || lat.abs() > 89.9 {
                    return None;
                }
                output.extend_from_slice(&[lon, lat]);
            } else {
                if !(0.0..=360.0).contains(&pair[0]) || pair[1].abs() > 89.9 {
                    return None;
                }
                let (sd, cd) = (pair[1] / degrees).sin_cos();
                let (sa, ca) = ((pair[0] - state[6]) / degrees).sin_cos();
                let denominator = sd * s0 + cd * c0 * ca;
                if denominator < 0.95 {
                    return None;
                }
                let x = degrees * cd * sa / denominator;
                let y = degrees * (sd * c0 - cd * s0 * ca) / denominator;
                if x.abs() > 10.0 || y.abs() > 10.0 {
                    return None;
                }
                let mut px = (d * x - b * y) / determinant + state[4];
                let mut py = (-c * x + a * y) / determinant + state[5];
                // The inverse reference applies unoffset_array after the
                // linear transform has added CRPIX.
                if origin == 0 {
                    px -= 1.0;
                    py -= 1.0;
                }
                if !px.is_finite() || !py.is_finite() || px.abs() < 1e-6 || py.abs() < 1e-6 {
                    return None;
                }
                output.extend_from_slice(&[px, py]);
            }
        }
        Some(output)
    });
    Ok(output.map(|v| {
        Array2::from_shape_vec((rows, 2), v)
            .unwrap()
            .into_pyarray(py)
    }))
}
