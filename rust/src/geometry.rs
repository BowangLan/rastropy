//! Catalogue rotations and single-turn longitude normalization.
//! Python owns all arrays and the GIL stays held. No fused multiply-add.
use numpy::{PyArray1, PyArray2, PyArrayMethods, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const MAX: usize = 1 << 26;
const ABS: u64 = 0x7fff_ffff_ffff_ffff;
const QNAN: u64 = 0x7ff8_0000_0000_0000;
const BOUND: u64 = (1023 + 400) << 52;

#[inline(always)]
fn product(row: &[f64], x: f64, y: f64, z: f64) -> f64 {
    // The initial positive zero affects signs when all three products are -0.
    ((0.0 + row[0] * x) + row[1] * y) + row[2] * z
}

#[inline(always)]
fn rotate(m: &[f64; 9], x: f64, y: f64, z: f64, out: &mut [f64]) -> bool {
    if (x.to_bits() & ABS) > BOUND || (y.to_bits() & ABS) > BOUND || (z.to_bits() & ABS) > BOUND {
        // Quiet NaNs with a single bit pattern propagate to all three rows.
        let mut missing = 0;
        for v in [x, y, z] {
            let b = v.to_bits();
            if b & ABS > BOUND {
                if b & ABS < QNAN || (missing != 0 && b != missing) {
                    return false;
                }
                missing = b;
            }
        }
        out.fill(f64::from_bits(missing));
    } else {
        out[0] = product(&m[0..3], x, y, z);
        out[1] = product(&m[3..6], x, y, z);
        out[2] = product(&m[6..9], x, y, z);
    }
    true
}

fn bad() -> PyErr {
    PyValueError::new_err("invalid coordinate buffer")
}

fn vector(a: &Bound<'_, PyArray1<f64>>, n: usize) -> bool {
    a.len() == n
        && a.dtype().is(numpy::dtype::<f64>(a.py()))
        && a.data() as usize % 8 == 0
        && matches!(a.strides()[0], 8 | 24)
}

/// Destination is a caller-private scratch array, discarded on decline.
#[pyfunction]
pub(crate) fn cartesian_rows(
    x: &Bound<'_, PyArray1<f64>>,
    y: &Bound<'_, PyArray1<f64>>,
    z: &Bound<'_, PyArray1<f64>>,
    m: [f64; 9],
    dst: &Bound<'_, PyArray2<f64>>,
) -> PyResult<bool> {
    let n = x.len();
    let start = dst.data() as usize;
    if !(1..=MAX).contains(&n)
        || dst.shape() != [n, 3]
        || !dst.is_c_contiguous()
        || !dst.dtype().is(numpy::dtype::<f64>(dst.py()))
        || start % 8 != 0
    {
        return Err(bad());
    }
    for a in [x, y, z] {
        if !vector(a, n) {
            return Err(bad());
        }
        let ptr = a.data() as usize;
        let size = (n - 1) * a.strides()[0] as usize + 8;
        if start < ptr.saturating_add(size) && ptr < start.saturating_add(n * 24) {
            return Err(bad());
        }
    }
    if m.iter().any(|v| v.to_bits() & ABS > BOUND) {
        return Ok(false);
    }
    let (a, b, c) = (x.try_readonly()?, y.try_readonly()?, z.try_readonly()?);
    let mut target = dst.try_readwrite()?;
    let rows = target.as_slice_mut()?.chunks_exact_mut(3);
    let (xa, ya, za) = (a.as_array(), b.as_array(), c.as_array());
    for (((&vx, &vy), &vz), row) in xa.iter().zip(ya.iter()).zip(za.iter()).zip(rows) {
        if !rotate(&m, vx, vy, vz, row) {
            return Ok(false);
        }
    }
    Ok(true)
}

fn wrap(values: &mut [f64], upper: f64, period: f64) -> bool {
    let lower = upper - period;
    let mut needed = false;
    // No writes until we know every element is in the single-turn domain.
    for &v in values.iter() {
        if v.to_bits() & ABS >= QNAN {
            continue;
        }
        if v.to_bits() & ABS > BOUND {
            return false;
        }
        let d = v - lower;
        if d < -period || d >= 2.0 * period {
            return false;
        }
        needed |= v < lower || v >= upper;
    }
    if needed {
        for v in values {
            if v.to_bits() & ABS >= QNAN {
                continue;
            }
            let d = *v - lower;
            // Match NumPy floor_divide, including the sign of a zero quotient.
            let change = if d < 0.0 {
                -period
            } else if d >= period {
                period
            } else {
                0.0_f64.copysign(d)
            };
            *v -= change;
            if *v >= upper {
                *v -= period;
            }
            if *v < lower {
                *v += period;
            }
        }
    }
    true
}

#[pyfunction]
pub(crate) fn wrap_longitudes(
    values: &Bound<'_, PyArray1<f64>>,
    upper: f64,
    period: f64,
) -> PyResult<bool> {
    let n = values.len();
    if !(1..=MAX).contains(&n)
        || !vector(values, n)
        || !values.is_c_contiguous()
        || !matches!(period, 360.0 | 1296000.0 | std::f64::consts::TAU)
        || !(upper == period || upper == period * 0.5)
    {
        return Err(bad());
    }
    let mut array = values.try_readwrite()?;
    Ok(wrap(array.as_slice_mut()?, upper, period))
}

// Standard spherical coordinates. See ERFA s2c/s2p and c2s/p2s for
// the operation order and the two distinct zero-vector conventions.
#[inline]
fn supported_triple(x: f64, y: f64, z: f64) -> bool {
    let mut missing = None;
    for v in [x, y, z] {
        let bits = v.to_bits();
        if bits & ABS > BOUND {
            if bits & ABS < QNAN || missing.is_some_and(|prior| prior != bits) {
                return false;
            }
            missing = Some(bits);
        }
    }
    true
}

#[inline]
fn rectangular(lon: f64, lat: f64, radius: f64) -> [f64; 3] {
    let (sl, cl) = lon.sin_cos();
    let (sb, cb) = lat.sin_cos();
    [radius * (cl * cb), radius * (sl * cb), radius * sb]
}

#[inline]
fn polar(x: f64, y: f64, z: f64) -> (f64, f64, f64) {
    let planar = x * x + y * y;
    let lon = if planar == 0.0 { 0.0 } else { y.atan2(x) };
    let lat = if z == 0.0 {
        0.0
    } else {
        z.atan2(planar.sqrt())
    };
    (lon, lat, (planar + z * z).sqrt())
}

// All arguments are non-empty with positive strides and bounded length.
// Reject even partial byte intersections, including separately owned views.
fn span(a: &Bound<'_, PyArray1<f64>>) -> (usize, usize) {
    let ptr = a.data() as usize;
    (
        ptr,
        ptr.saturating_add((a.len() - 1) * a.strides()[0] as usize + 8),
    )
}

fn separate(inputs: &[(usize, usize)], outputs: &[(usize, usize)]) -> bool {
    outputs.iter().enumerate().all(|(i, &(lo, hi))| {
        inputs
            .iter()
            .chain(&outputs[..i])
            .all(|&(a, b)| hi <= a || b <= lo)
    })
}

/// Arrays passed as destinations are private scratch. A decline discards them.
#[pyfunction]
#[pyo3(signature = (lon,lat,radius,scales,dst))]
pub(crate) fn spherical_rows(
    lon: &Bound<'_, PyArray1<f64>>,
    lat: &Bound<'_, PyArray1<f64>>,
    radius: Option<&Bound<'_, PyArray1<f64>>>,
    scales: [f64; 2],
    dst: &Bound<'_, PyArray2<f64>>,
) -> PyResult<bool> {
    let n = lon.len();
    if !(1..=MAX).contains(&n)
        || !vector(lon, n)
        || !vector(lat, n)
        || radius.is_some_and(|r| !vector(r, n))
        || dst.shape() != [n, 3]
        || !dst.is_c_contiguous()
        || !dst.dtype().is(numpy::dtype::<f64>(dst.py()))
        || dst.data() as usize % 8 != 0
        || scales.iter().any(|&s| !(1e-8..=1.0).contains(&s))
    {
        return Err(bad());
    }
    let address = dst.data() as usize;
    if !separate(
        &[span(lon), span(lat), span(radius.unwrap_or(lon))],
        &[(address, address.saturating_add(24 * n))],
    ) {
        return Err(bad());
    }
    let lon = lon.try_readonly()?;
    let lat = lat.try_readonly()?;
    let radius = radius.map(|r| r.try_readonly()).transpose()?;
    let (lon, lat) = (lon.as_array(), lat.as_array());
    let mut target = dst.try_readwrite()?;
    let rows = target.as_slice_mut()?.chunks_exact_mut(3);
    let radius = radius.as_ref().map(|r| r.as_array());
    for (i, ((&a, &b), row)) in lon.iter().zip(lat.iter()).zip(rows).enumerate() {
        let d = radius.as_ref().map_or(1.0, |r| r[i]);
        if !supported_triple(a, b, d) {
            return Ok(false);
        }
        let (x, y) = (a * scales[0], b * scales[1]);
        if x.abs() > 8. || y.abs() > 2. {
            return Ok(false);
        }
        row.copy_from_slice(&rectangular(x, y, d));
    }
    Ok(true)
}

#[pyfunction]
#[pyo3(signature = (x,y,z,lon,lat,radius))]
pub(crate) fn polar_rows(
    x: &Bound<'_, PyArray1<f64>>,
    y: &Bound<'_, PyArray1<f64>>,
    z: &Bound<'_, PyArray1<f64>>,
    lon: &Bound<'_, PyArray1<f64>>,
    lat: &Bound<'_, PyArray1<f64>>,
    radius: Option<&Bound<'_, PyArray1<f64>>>,
) -> PyResult<bool> {
    let n = x.len();
    let outputs = [Some(lon), Some(lat), radius];
    if !(1..=MAX).contains(&n)
        || [x, y, z].iter().any(|a| !vector(a, n))
        || outputs
            .iter()
            .flatten()
            .any(|a| !vector(a, n) || !a.is_c_contiguous())
        || !separate(
            &[span(x), span(y), span(z)],
            &[span(lon), span(lat), span(radius.unwrap_or(lat))]
                [..if radius.is_some() { 3 } else { 2 }],
        )
    {
        return Err(bad());
    }
    let (x, y, z) = (x.try_readonly()?, y.try_readonly()?, z.try_readonly()?);
    let (x, y, z) = (x.as_array(), y.as_array(), z.as_array());
    let (mut lon, mut lat) = (lon.try_readwrite()?, lat.try_readwrite()?);
    let mut radius = radius.map(|r| r.try_readwrite()).transpose()?;
    let (lon, lat) = (lon.as_slice_mut()?, lat.as_slice_mut()?);
    let mut radius = radius.as_mut().map(|r| r.as_slice_mut()).transpose()?;
    for (i, ((&a, &b), &c)) in x.iter().zip(y.iter()).zip(z.iter()).enumerate() {
        if !supported_triple(a, b, c) {
            return Ok(false);
        }
        let (theta, phi, norm) = polar(a, b, c);
        lon[i] = theta;
        lat[i] = phi;
        if let Some(r) = radius.as_deref_mut() {
            r[i] = norm;
        }
    }
    Ok(true)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn poles_zeros_and_norm() {
        for zero in [0.0_f64, -0.0] {
            let (a, b, r) = polar(zero, -zero, zero);
            assert_eq!([a, b, r].map(f64::to_bits), [0; 3]);
            let (a, b, r) = polar(zero, zero, -1.0);
            assert_eq!(a.to_bits(), 0);
            assert_eq!((b, r), (-std::f64::consts::FRAC_PI_2, 1.0));
        }
        assert_eq!(polar(3.0, 4.0, 12.0).2, 13.0);
        assert_eq!(
            rectangular(-0., 0., -2.).map(f64::to_bits),
            [-2., 0., -0.].map(f64::to_bits)
        );
        assert!(!supported_triple(f64::NAN, 0., -f64::NAN));
        assert!(!supported_triple(f64::INFINITY, 1., 1.));
        assert!(supported_triple(1., 2., f64::NAN));
    }

    #[test]
    fn zeros_cancellation_and_nan_payloads() {
        let mut out = [-1.0; 3];
        let m = [1.0; 9];
        assert!(rotate(&m, -0.0, -0.0, -0.0, &mut out));
        assert_eq!(out.map(f64::to_bits), [0; 3]);
        assert!(rotate(&m, 1e80, -1e80, 1.0, &mut out));
        assert_eq!(out, [1.0; 3]);
        let q = f64::from_bits(QNAN | 3);
        assert!(rotate(&m, q, 1.0, q, &mut out));
        assert_eq!(out.map(f64::to_bits), [QNAN | 3; 3]);
        for v in [f64::INFINITY, f64::MAX, f64::from_bits(QNAN - 1), -q] {
            assert!(!rotate(&m, q, v, 0.0, &mut out));
        }
    }

    #[test]
    fn no_partial_mutation() {
        for invalid in [-541.0, 540.0, f64::INFINITY, f64::from_bits(QNAN - 1)] {
            let mut v = [210.0, -195.0, invalid];
            let old = v.map(f64::to_bits);
            assert!(!wrap(&mut v, 180.0, 360.0));
            assert_eq!(old, v.map(f64::to_bits));
        }
    }

    #[test]
    fn every_integer_arc_degree() {
        for hi in [180, 360] {
            let mut v: Vec<f64> = (hi - 720..hi + 360).map(f64::from).collect();
            assert!(wrap(&mut v, f64::from(hi), 360.0));
            for (i, &actual) in v.iter().enumerate() {
                assert_eq!(actual, f64::from(hi - 360 + (i % 360) as i32));
            }
        }
    }
}
