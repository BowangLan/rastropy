//! Convert unit-spherical positions and tangent velocities without materializing
//! the intermediate Cartesian vectors. The actual epoch step stays in ERFA.
use numpy::{
    PyArray1, PyArrayDescrMethods, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods,
};
use pyo3::prelude::*;

const MAX_ROWS: usize = 1 << 24;
const MIN_ABS: f64 = 1.0 / (1_u64 << 48) as f64;
const RATE_LIMIT: f64 = 1_000_000.;

#[inline]
fn ordinary(x: f64) -> bool {
    x == 0. || x.abs() >= MIN_ABS
}

#[inline]
fn dot([x, y, z]: [f64; 3], a: f64, b: f64, c: f64) -> f64 {
    (x * a + y * b) + z * c
}

#[derive(Clone, Copy)]
struct Basis {
    sl: f64,
    cl: f64,
    sb: f64,
    cb: f64,
}

impl Basis {
    #[inline]
    fn new(lon: f64, lat: f64, degrees: bool) -> Option<Self> {
        let (turn, bound) = if degrees {
            (360., 89.99)
        } else {
            (std::f64::consts::TAU, 89.99_f64.to_radians())
        };
        if !(0.0..turn).contains(&lon) || lat.abs() > bound || !ordinary(lon) || !ordinary(lat) {
            return None;
        }
        let lon = if degrees { lon.to_radians() } else { lon };
        let lat = if degrees { lat.to_radians() } else { lat };
        let (sl, cl) = lon.sin_cos();
        let (sb, cb) = lat.sin_cos();
        Some(Self { sl, cl, sb, cb })
    }

    #[inline]
    fn position(self) -> (f64, f64, f64) {
        // Astropy uses s2c followed by p2s. Reusing the input angles or
        // returning a constant distance of one changes last bits.
        crate::geometry::polar(self.cb * self.cl, self.cb * self.sl, self.sb)
    }

    #[inline]
    fn velocity(self, p: f64, q: f64) -> Option<[f64; 3]> {
        if p.abs() > RATE_LIMIT || q.abs() > RATE_LIMIT || !ordinary(p) || !ordinary(q) {
            return None;
        }
        let Self { sl, cl, sb, cb } = self;
        // Project the two tangent components onto the original Cartesian
        // basis. Keep the signed zero in the longitude basis vector.
        let x = -sb * cl;
        let y = -sb * sl;
        let v = [p * -sl + q * x, p * cl + q * y, p * 0.0 + q * cb];
        // Divide the longitude basis by cos(latitude) before taking the
        // dot product. The original radial residual need not round to zero.
        Some([
            dot(v, -sl / cb, cl / cb, 0.0),
            dot(v, x, y, cb),
            dot(v, cb * cl, cb * sl, sb),
        ])
    }
}

fn fill(
    lon: &[f64],
    lat: &[f64],
    rates: Option<(&[f64], &[f64])>,
    degrees: bool,
    out: &mut [&mut [f64]],
) -> bool {
    for i in 0..lon.len() {
        let Some(basis) = Basis::new(lon[i], lat[i], degrees) else {
            return false;
        };
        let (a, b, d) = basis.position();
        out[0][i] = a;
        out[1][i] = b;
        out[2][i] = d;
        if let Some((p, q)) = rates {
            let Some([u, v, w]) = basis.velocity(p[i], q[i]) else {
                return false;
            };
            out[3][i] = u;
            out[4][i] = v;
            out[5][i] = w;
        }
    }
    true
}

type Components<'py> = Vec<Bound<'py, PyArray1<f64>>>;

/// Inputs retain their borrow guards under the GIL. Only fully populated
/// NumPy-owned results escape. None means to run the original method.
#[pyfunction]
#[pyo3(signature = (lon, lat, degrees, pm_lon=None, pm_lat=None))]
pub(crate) fn motion_components<'py>(
    py: Python<'py>,
    lon: PyReadonlyArray1<'py, f64>,
    lat: PyReadonlyArray1<'py, f64>,
    degrees: bool,
    pm_lon: Option<PyReadonlyArray1<'py, f64>>,
    pm_lat: Option<PyReadonlyArray1<'py, f64>>,
) -> PyResult<Option<Components<'py>>> {
    let n = lon.shape()[0];
    if !(1..=MAX_ROWS).contains(&n)
        || pm_lon.is_some() != pm_lat.is_some()
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    for a in [Some(&lon), Some(&lat), pm_lon.as_ref(), pm_lat.as_ref()]
        .into_iter()
        .flatten()
    {
        if a.shape()[0] != n
            || !a.is_c_contiguous()
            || a.dtype().is_native_byteorder() != Some(true)
            || a.data().align_offset(std::mem::align_of::<f64>()) != 0
        {
            return Ok(None);
        }
    }
    let rates = match (&pm_lon, &pm_lat) {
        (Some(p), Some(q)) => Some((p.as_slice()?, q.as_slice()?)),
        _ => None,
    };
    let count = if rates.is_some() { 6 } else { 3 };
    let arrays: Components<'py> = (0..count).map(|_| PyArray1::zeros(py, n, false)).collect();
    let valid = {
        let mut borrows = arrays
            .iter()
            .map(|a| a.try_readwrite())
            .collect::<Result<Vec<_>, _>>()?;
        let mut dst = borrows
            .iter_mut()
            .map(|b| b.as_slice_mut())
            .collect::<Result<Vec<_>, _>>()?;
        fill(lon.as_slice()?, lat.as_slice()?, rates, degrees, &mut dst)
    };
    Ok(valid.then_some(arrays))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn positions_and_rates_at_zero() {
        let b = Basis::new(-0., -0., true).unwrap();
        let (lon, lat, r) = b.position();
        assert_eq!(lon.to_bits(), (-0.0_f64).to_bits());
        assert_eq!(lat.to_bits(), 0);
        assert_eq!(r, 1.);
        assert_eq!(b.velocity(8., 12.), Some([8., 12., 0.]));
        assert!(b.velocity(-RATE_LIMIT, RATE_LIMIT).is_some());
    }

    #[test]
    fn invalid_inputs_and_poles_delegate() {
        let b = Basis::new(45., 89.99, true).unwrap();
        for a in [f64::INFINITY, f64::NAN, f64::NEG_INFINITY, 1e-300] {
            assert!(Basis::new(a, 2., true).is_none());
            assert!(Basis::new(0., a, true).is_none());
            assert!(b.velocity(a, 1.).is_none());
            assert!(b.velocity(2., a).is_none());
        }
        for a in [-90., -89.995, 89.995, 90.] {
            assert!(Basis::new(22., a, true).is_none());
        }
        assert!(Basis::new(360., 0., true).is_none());
        assert!(Basis::new(std::f64::consts::TAU, 0., false).is_none());
        assert!(b.velocity(RATE_LIMIT + 1., 0.).is_none());
    }

    #[test]
    fn basis_is_anchored_at_the_input_not_the_rounded_output() {
        let a = Basis::new(25., 41., true).unwrap();
        let b = Basis::new(25_f64.to_radians(), 41_f64.to_radians(), false).unwrap();
        assert_eq!(a.position(), b.position());
        let v = a.velocity(7.55, -35.1).unwrap();
        assert_eq!(v, b.velocity(7.55, -35.1).unwrap());
        assert!((v[0] - 7.55 / a.cb).abs() < 1e-13);
        assert!((v[1] + 35.1).abs() < 1e-13);
        assert!(v[2].abs() < 1e-13);
    }
}
