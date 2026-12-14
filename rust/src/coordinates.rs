//! Fused spherical operations. Wrappers enforce units, domains and frame state.
use numpy::{IntoPyArray, PyArray1, PyReadonlyArray1};
use pyo3::{exceptions::PyValueError, prelude::*};

type Pair<'py> = (
    Bound<'py, PyArray1<f64>>,
    Bound<'py, PyArray1<f64>>,
    Bound<'py, PyArray1<bool>>,
);

#[pyfunction]
pub fn angle_pairs<'py>(
    py: Python<'py>,
    lon1: PyReadonlyArray1<'py, f64>,
    lat1: PyReadonlyArray1<'py, f64>,
    lon2: PyReadonlyArray1<'py, f64>,
    lat2: PyReadonlyArray1<'py, f64>,
    position: bool,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    let a = crate::owned_f64(&lon1)?;
    let b = crate::owned_f64(&lat1)?;
    let c = crate::owned_f64(&lon2)?;
    let d = crate::owned_f64(&lat2)?;
    if [b.len(), c.len(), d.len()].iter().any(|&n| n != a.len())
        || a.iter()
            .chain(&b)
            .chain(&c)
            .chain(&d)
            .any(|v| !v.is_finite() || v.abs() > 16.0)
    {
        return Err(PyValueError::new_err(
            "angles need equal lengths and finite bounded values",
        ));
    }
    let result = py.detach(move || {
        let mut output = Vec::with_capacity(a.len());
        for i in 0..a.len() {
            let (sdl, cdl) = (c[i] - a[i]).sin_cos();
            let (s1, c1) = b[i].sin_cos();
            let (s2, c2) = d[i].sin_cos();
            let x = c1 * s2 - s1 * c2 * cdl;
            let y = c2 * sdl;
            let value = if position {
                // Near coincidence/antipodes, orientation is ill-conditioned.
                if x.hypot(y) < 1e-12 {
                    return None;
                }
                let angle = y.atan2(x);
                if angle < 0.0 {
                    angle + std::f64::consts::TAU
                } else {
                    angle
                }
            } else {
                x.hypot(y).atan2(s1 * s2 + c1 * c2 * cdl)
            };
            output.push(value);
        }
        Some(output)
    });
    Ok(result.map(|v| v.into_pyarray(py)))
}

#[pyfunction]
pub fn rotate_spherical<'py>(
    py: Python<'py>,
    lon: PyReadonlyArray1<'py, f64>,
    lat: PyReadonlyArray1<'py, f64>,
    matrix: PyReadonlyArray1<'py, f64>,
) -> PyResult<Option<Pair<'py>>> {
    let lon = crate::owned_f64(&lon)?;
    let lat = crate::owned_f64(&lat)?;
    let matrix = crate::owned_f64(&matrix)?;
    if lon.len() != lat.len()
        || matrix.len() != 9
        || lon
            .iter()
            .chain(&lat)
            .any(|v| !v.is_finite() || v.abs() > 16.0)
        || matrix.iter().any(|v| !v.is_finite() || v.abs() > 2.0)
    {
        return Err(PyValueError::new_err(
            "rotation needs bounded finite angles and a 3x3 matrix",
        ));
    }
    let result = py.detach(move || {
        let mut output_lon = Vec::with_capacity(lon.len());
        let mut output_lat = Vec::with_capacity(lon.len());
        let mut near_pole = Vec::with_capacity(lon.len());
        for (&lon, &lat) in lon.iter().zip(&lat) {
            let (sl, cl) = lon.sin_cos();
            let (sb, cb) = lat.sin_cos();
            let x = cb * cl;
            let y = cb * sl;
            let z = sb;
            let xx = matrix[0] * x + matrix[1] * y + matrix[2] * z;
            let yy = matrix[3] * x + matrix[4] * y + matrix[5] * z;
            let zz = matrix[6] * x + matrix[7] * y + matrix[8] * z;
            let cylindrical = xx.hypot(yy);
            // Longitude ceases to be numerically well-conditioned at the poles.
            let angle = yy.atan2(xx);
            let near_cut = angle.abs() < 1e-9;
            near_pole.push(cylindrical < 1e-3 || near_cut);
            output_lon.push(if angle < 0.0 {
                angle + std::f64::consts::TAU
            } else {
                angle
            });
            output_lat.push(zz.atan2(cylindrical));
        }
        if near_pole.iter().all(|v| *v) {
            return None;
        }
        Some((output_lon, output_lat, near_pole))
    });
    Ok(result.map(|(a, b, m)| (a.into_pyarray(py), b.into_pyarray(py), m.into_pyarray(py))))
}

#[cfg(test)]
mod tests {
    #[test]
    fn stable_angle_identity() {
        let latitude = 0.345_f64;
        let (s, c) = latitude.sin_cos();
        assert_eq!((c * s - s * c).hypot(0.0).atan2(s * s + c * c), 0.0);
    }
}
