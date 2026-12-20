//! Earth-fixed Cartesian positions from angular longitude, latitude and height.
//! Use the ellipsoid normal through a point, with the prime vertical radius.
//! See ERFA eraGd2gce and eraEform for the binary64 conventions Astropy uses.
use numpy::{
    ndarray::IxDyn, PyArrayDescrMethods, PyArrayDyn, PyArrayMethods, PyReadonlyArrayDyn,
    PyUntypedArrayMethods,
};
use pyo3::prelude::*;

const MAX_ROWS: usize = 1 << 24;

#[derive(Clone, Copy)]
struct Ellipsoid {
    radius: f64,
    axis_ratio_squared: f64,
}

impl Ellipsoid {
    fn model(id: u8) -> Option<Self> {
        let (radius, inverse_flattening) = match id {
            0 => (6378137.0, 298.257223563),
            1 => (6378137.0, 298.257222101),
            2 => (6378135.0, 298.26),
            _ => return None,
        };
        let ratio = 1.0 - 1.0 / inverse_flattening;
        Some(Self {
            radius,
            axis_ratio_squared: ratio * ratio,
        })
    }

    #[inline]
    fn position(self, longitude: f64, latitude: f64, h: f64) -> [f64; 3] {
        let (sin_lat, cos_lat) = latitude.sin_cos();
        let (sin_lon, cos_lon) = longitude.sin_cos();
        let q = self.axis_ratio_squared;
        // Keep this evaluation order, including the two products q*sin* sin.
        // The identity 1 - e² sin²(latitude) has different last bits.
        let normal = self.radius / (cos_lat * cos_lat + (q * sin_lat) * sin_lat).sqrt();
        let horizontal = (normal + h) * cos_lat;
        [
            horizontal * cos_lon,
            horizontal * sin_lon,
            (normal * q + h) * sin_lat,
        ]
    }
}

#[inline]
fn degrees(value: f64, radians: bool) -> f64 {
    if radians {
        value.to_degrees()
    } else {
        value
    }
}

// Angle.wrap_at(180 deg) precedes conversion to Longitude. For a full
// turn in either direction, the second wrap is needed iff one of the
// intermediate angles is negative. This matters for the sign of -0.0.
fn needs_wrap(lon: f64) -> bool {
    (-180.0..0.0).contains(&lon) || (180.0..360.0).contains(&lon)
}

#[inline]
fn normalize(lon: f64, wrap: bool) -> f64 {
    if lon < 0.0 {
        let positive = lon + 360.0;
        if positive == 360.0 {
            0.0
        } else {
            positive
        }
    } else if lon == 360.0 || (lon == 0.0 && wrap) {
        0.0
    } else {
        lon
    }
}

#[inline]
fn in_range(value: f64, limit: f64) -> bool {
    // Delegate exceptional and very small inputs, where the original
    // ufuncs can report a floating-point warning to the caller.
    value == 0.0 || (1e-120..=limit).contains(&value.abs())
}

fn fill(model: Ellipsoid, flags: u8, lon: &[f64], lat: &[f64], h: &[f64], out: &mut [f64]) -> bool {
    let n = out.len() / 3;
    if !(1..=MAX_ROWS).contains(&n)
        || out.len() != 3 * n
        || flags > 7
        || [lon, lat, h].iter().any(|a| a.len() != 1 && a.len() != n)
    {
        return false;
    }
    let lon_rad = flags & 1 != 0;
    let lat_rad = flags & 2 != 0;
    let km = flags & 4 != 0;
    let wrap = lon.iter().any(|&x| needs_wrap(degrees(x, lon_rad)));
    let ilon = usize::from(lon.len() != 1);
    let ilat = usize::from(lat.len() != 1);
    let ih = usize::from(h.len() != 1);
    for (i, xyz) in out.chunks_exact_mut(3).enumerate() {
        let x = degrees(lon[i * ilon], lon_rad);
        let y = degrees(lat[i * ilat], lat_rad);
        let z = h[i * ih];
        let height = if km { z * 1000.0 } else { z };
        if !in_range(x, 360.0) || !in_range(y, 90.0) || !in_range(height, 1e8) || height < -100000.0
        {
            return false;
        }
        // Astropy first converts each input to degrees, including radians.
        let mut value = model.position(normalize(x, wrap).to_radians(), y.to_radians(), height);
        if km {
            value.iter_mut().for_each(|v| *v *= 0.001);
        }
        xyz.copy_from_slice(&value);
    }
    true
}

/// Accept aligned, native f64 scalars or one-dimensional arrays. All
/// broadcasts are read-only. The fresh result owns its NumPy allocation.
#[pyfunction]
pub(crate) fn geodetic_xyz<'py>(
    py: Python<'py>,
    lon: PyReadonlyArrayDyn<'py, f64>,
    lat: PyReadonlyArrayDyn<'py, f64>,
    height: PyReadonlyArrayDyn<'py, f64>,
    ellipsoid: u8,
    flags: u8,
) -> PyResult<Option<Bound<'py, PyArrayDyn<f64>>>> {
    let Some(model) = Ellipsoid::model(ellipsoid) else {
        return Ok(None);
    };
    if flags > 7 || !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(None);
    }
    let mut n = 1;
    let mut scalar = true;
    for a in [&lon, &lat, &height] {
        if a.ndim() > 1
            || !a.is_c_contiguous()
            || a.dtype().is_native_byteorder() != Some(true)
            || a.data().align_offset(std::mem::align_of::<f64>()) != 0
        {
            return Ok(None);
        }
        if let [size] = a.shape() {
            scalar = false;
            if !(1..=MAX_ROWS).contains(size) || (n != 1 && *size != 1 && *size != n) {
                return Ok(None);
            }
            n = n.max(*size);
        }
    }
    let shape = [n, 3];
    let dims = if scalar { &shape[1..] } else { &shape[..] };
    let result = PyArrayDyn::zeros(py, IxDyn(dims), false);
    let valid = fill(
        model,
        flags,
        lon.as_slice()?,
        lat.as_slice()?,
        height.as_slice()?,
        result.try_readwrite()?.as_slice_mut()?,
    );
    Ok(valid.then_some(result))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn equator_poles_and_reference_shape() {
        let world = Ellipsoid::model(0).unwrap();
        assert_eq!(world.position(0.0, 0.0, 25.0), [6378162.0, 0.0, 0.0]);
        let pole = world.position(0.0, std::f64::consts::FRAC_PI_2, 0.0);
        assert!(pole[0].abs() < 1e-9);
        assert!((pole[2] - 6356752.314245179).abs() < 1e-8);
        assert!(Ellipsoid::model(3).is_none());
    }

    #[test]
    fn wrap_changes_zero_sign_only_for_affected_batches() {
        for (x, needed, y) in [
            (-360.0, false, 0.0),
            (-275.0, false, 85.0),
            (-180.0, true, 180.0),
            (-1e-18, true, 0.0),
            (0.0, false, 0.0),
            (180.0, true, 180.0),
            (360.0, false, 0.0),
        ] {
            assert_eq!(needs_wrap(x), needed);
            assert_eq!(normalize(x, needed), y);
        }
        let mut out = [0.0; 6];
        for extra in [-360.0, -1.0, 180.0, 300.0, 360.0] {
            assert!(fill(
                Ellipsoid::model(0).unwrap(),
                0,
                &[-0.0, extra],
                &[-0.0],
                &[0.0],
                &mut out
            ));
            assert_eq!(out[1].is_sign_negative(), !needs_wrap(extra));
            assert!(out[2].is_sign_negative());
        }
    }

    #[test]
    fn validate_lengths_units_and_ranges() {
        let model = Ellipsoid::model(2).unwrap();
        let mut xyz = [0.0; 6];
        assert!(fill(model, 7, &[0.0], &[0.0, 0.0], &[1.0, 2.0], &mut xyz));
        assert_eq!(
            xyz,
            [6379135.0 * 0.001, 0.0, 0.0, 6380135.0 * 0.001, 0.0, 0.0]
        );
        assert!(!fill(model, 0, &[0.0; 3], &[0.0], &[0.0], &mut xyz));
        assert!(!fill(model, 0, &[], &[0.0], &[0.0], &mut xyz));
        assert!(!fill(model, 0, &[0.0], &[0.0], &[0.0], &mut xyz[..4]));
        assert!(!fill(model, 8, &[0.0], &[0.0], &[1.0], &mut xyz));
        assert!(!fill(model, 0, &[361.0], &[0.0], &[1.0], &mut xyz));
        assert!(!fill(model, 0, &[0.0], &[91.0], &[1.0], &mut xyz));
        for bad in [1e-190, -1e6, 1.1e8, f64::INFINITY, f64::NAN] {
            assert!(!fill(model, 0, &[0.0], &[0.0], &[bad], &mut xyz));
        }
    }
}
