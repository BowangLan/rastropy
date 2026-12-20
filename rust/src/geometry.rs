//! Catalogue rotations and single-turn longitude normalization.
//! Keep Python borrows under the GIL. No fused multiply-add.
use numpy::{
    ndarray::IxDyn, PyArray1, PyArray2, PyArrayDyn, PyArrayMethods, PyReadonlyArrayDyn,
    PyUntypedArrayMethods,
};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use std::thread;

const MAX: usize = 1 << 26;
const ABS: u64 = 0x7fff_ffff_ffff_ffff;
const QNAN: u64 = 0x7ff8_0000_0000_0000;
const BOUND: u64 = (1023 + 400) << 52;
const MIN_ROWS: usize = 1 << 16;

// The Python owner keeps its GIL and all array borrows until every child
// joins. Children see only immutable numeric views and disjoint scratch
// slices. No input copies, callbacks or cross-worker floating-point sums.
pub(crate) fn chunk_size(n: usize, requested: usize) -> usize {
    if requested < 2 || n < 2 * MIN_ROWS || !cfg!(all(target_os = "linux", target_arch = "x86_64"))
    {
        return n;
    }
    let available = thread::available_parallelism().map_or(1, usize::from);
    let workers = requested.min(8).min(available).min(n / MIN_ROWS);
    n.div_ceil(workers)
}

pub(crate) fn apply_chunks<T: Send>(
    chunk: usize,
    mut parts: impl Iterator<Item = T>,
    f: impl Fn(usize, T) -> bool + Sync,
) -> bool {
    if cfg!(all(target_os = "linux", target_arch = "x86_64"))
        && !crate::short_stack_mad::short_stack_fp_supported()
    {
        return false;
    }
    let Some(first) = parts.next() else {
        return false;
    };
    if parts.size_hint().1 == Some(0) {
        return f(0, first);
    }
    thread::scope(|scope| {
        let f = &f;
        let mut jobs = Vec::with_capacity(7);
        for (j, part) in parts.enumerate() {
            let offset = (j + 1) * chunk;
            match thread::Builder::new().spawn_scoped(scope, move || {
                crate::short_stack_mad::short_stack_fp_supported() && f(offset, part)
            }) {
                Ok(job) => jobs.push(job),
                // A partially filled private array is never returned to Astropy.
                Err(_) => return false,
            }
        }
        let mut ok = f(0, first);
        for job in jobs {
            ok &= job.join().unwrap_or(false);
        }
        ok
    })
}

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

// A rotation between axis conventions can be just a permutation and
// sign changes. Accept the exact coefficients only, never a near-zero tilt.
fn signed_axes(m: &[f64; 9]) -> Option<[(usize, f64); 3]> {
    let mut seen = 0;
    let mut axes = [(0, 0.); 3];
    for (entry, row) in axes.iter_mut().zip(m.chunks_exact(3)) {
        let j = row.iter().position(|&x| x != 0.)?;
        if row[j].abs() != 1. || seen & (1 << j) != 0 || row[j + 1..].iter().any(|&x| x != 0.) {
            return None;
        }
        seen |= 1 << j;
        *entry = (j, row[j]);
    }
    Some(axes)
}

#[inline(always)]
fn permute(axes: &[(usize, f64); 3], point: [f64; 3], out: &mut [f64]) -> bool {
    if point.iter().any(|v| v.to_bits() & ABS > BOUND) {
        // Even a zero times a NaN contributes a NaN to ERFA's result.
        if !supported_triple(point[0], point[1], point[2]) {
            return false;
        }
        let missing = point.into_iter().find(|x| x.is_nan()).unwrap();
        out.fill(missing);
    } else {
        for (dst, &(col, sign)) in out.iter_mut().zip(axes) {
            *dst = 0.0 + point[col] * sign;
        }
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
#[pyfunction(signature=(x, y, z, m, dst, workers=1))]
pub(crate) fn cartesian_rows(
    x: &Bound<'_, PyArray1<f64>>,
    y: &Bound<'_, PyArray1<f64>>,
    z: &Bound<'_, PyArray1<f64>>,
    m: [f64; 9],
    dst: &Bound<'_, PyArray2<f64>>,
    workers: usize,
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
    let (xa, ya, za) = (a.as_array(), b.as_array(), c.as_array());
    let chunk = chunk_size(n, workers);
    let parts = target.as_slice_mut()?.chunks_mut(3 * chunk);
    if let Some(axes) = signed_axes(&m) {
        return Ok(apply_chunks(chunk, parts, |offset, out| {
            for (j, row) in out.chunks_exact_mut(3).enumerate() {
                let i = offset + j;
                if !permute(&axes, [xa[i], ya[i], za[i]], row) {
                    return false;
                }
            }
            true
        }));
    }
    Ok(apply_chunks(chunk, parts, |offset, out| {
        for (j, row) in out.chunks_exact_mut(3).enumerate() {
            let i = offset + j;
            if !rotate(&m, xa[i], ya[i], za[i], row) {
                return false;
            }
        }
        true
    }))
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
pub(crate) fn polar(x: f64, y: f64, z: f64) -> (f64, f64, f64) {
    let planar = x * x + y * y;
    let lon = if planar == 0.0 { 0.0 } else { y.atan2(x) };
    let lat = if z == 0.0 {
        0.0
    } else {
        z.atan2(planar.sqrt())
    };
    (lon, lat, (planar + z * z).sqrt())
}

type Offsets<'py> = (Bound<'py, PyArrayDyn<f64>>, Bound<'py, PyArrayDyn<f64>>);

/// Targets in one sky-offset frame or corresponding pairs of directions.
/// The rotation buffer holds a single 3x3 matrix or four rows of the
/// original NumPy trigonometric values for all n origins.
#[pyfunction]
pub(crate) fn sky_offsets<'py>(
    py: Python<'py>,
    lon: PyReadonlyArrayDyn<'py, f64>,
    lat: PyReadonlyArrayDyn<'py, f64>,
    rotation: PyReadonlyArrayDyn<'py, f64>,
    scales: [f64; 2],
    workers: usize,
) -> PyResult<Option<Offsets<'py>>> {
    let n = lon.len();
    let valid = |v: &PyReadonlyArrayDyn<'_, f64>| {
        v.is_c_contiguous()
            && v.dtype().is(numpy::dtype::<f64>(py))
            && v.data().align_offset(std::mem::align_of::<f64>()) == 0
    };
    if !(1..=MAX).contains(&n)
        || lon.ndim() > 3
        || lon.shape() != lat.shape()
        || !valid(&lon)
        || !valid(&lat)
        || !valid(&rotation)
        || !(rotation.shape() == [3, 3] || rotation.shape() == [4, n])
        || !(1..=8).contains(&workers)
    {
        return Err(bad());
    }
    let matrix = rotation.as_slice()?;
    if !crate::short_stack_mad::short_stack_fp_supported()
        || matrix.iter().any(|v| v.to_bits() & ABS > 1.0_f64.to_bits())
        || scales
            .iter()
            .any(|&s| s != 1.0 && s != 1.0_f64.to_radians())
    {
        return Ok(None);
    }
    let a = lon.as_slice()?;
    let b = lat.as_slice()?;
    let longitude = PyArrayDyn::<f64>::zeros(py, IxDyn(lon.shape()), false);
    let latitude = PyArrayDyn::<f64>::zeros(py, IxDyn(lon.shape()), false);
    let chunk = chunk_size(n, workers);
    {
        let mut out_lon = longitude.readwrite();
        let mut out_lat = latitude.readwrite();
        let lons = out_lon.as_slice_mut()?;
        let lats = out_lat.as_slice_mut()?;
        let parts = lons.chunks_mut(chunk).zip(lats.chunks_mut(chunk));
        if !apply_chunks(chunk, parts, |start, (xx, yy)| {
            for (j, (ox, oy)) in xx.iter_mut().zip(yy).enumerate() {
                let i = start + j;
                if a[i].to_bits() & ABS > 360.0_f64.to_bits()
                    || b[i].to_bits() & ABS > 90.0_f64.to_bits()
                {
                    return false;
                }
                let ra = a[i] * scales[0];
                let dec = b[i] * scales[1];
                if ra.abs() > std::f64::consts::TAU || dec.abs() > std::f64::consts::FRAC_PI_2 {
                    return false;
                }
                let [x, y, z] = rectangular(ra, dec, 1.0);
                let row;
                let m = if matrix.len() == 9 {
                    matrix
                } else {
                    // Ry(-origin.lat) @ Rz(origin.lon). Do not apply
                    // sequential rotations: that changes the roundings.
                    let (s, c) = (matrix[i], matrix[n + i]);
                    let (t, d) = (matrix[2 * n + i], matrix[3 * n + i]);
                    row = [d * c, d * s, -t, -s, c, 0.0, t * c, t * s, d];
                    &row
                };
                let (theta, phi, _) = polar(
                    product(&m[0..3], x, y, z),
                    product(&m[3..6], x, y, z),
                    product(&m[6..9], x, y, z),
                );
                *ox = theta;
                *oy = phi.to_degrees();
            }
            true
        }) {
            return Ok(None);
        }
        // A direct signed atan2 loses the two separate roundings for
        // negative longitudes. The early return in wrap is array-wide.
        use std::f64::consts::{PI, TAU};
        if !wrap(lons, TAU, TAU) || !wrap(lons, PI, TAU) {
            return Ok(None);
        }
        for x in lons.iter_mut() {
            *x = x.to_degrees();
        }
        if !wrap(lons, 180.0, 360.0) {
            return Ok(None);
        }
    }
    Ok(Some((longitude, latitude)))
}

// A WCSLIB row is longitude and latitude in degrees. ICRS needs only the
// longitude convention. FK5 uses the reference matrix even at equal epochs.
// The wrapper checks the Astropy scale factors and supplies the actual matrix.
fn frame_rows(src: &[f64], dst: &mut [f64], matrix: Option<[f64; 9]>) -> bool {
    for (pair, row) in src.chunks_exact(2).zip(dst.chunks_exact_mut(2)) {
        let (mut lon, lat) = (pair[0], pair[1]);
        // A wrap anywhere in Astropy's full array can turn -0 into +0
        // even in another block. Delegate both such sign decisions.
        if !(-360.0..720.0).contains(&lon)
            || !(-90.0..=90.0).contains(&lat)
            || lon.to_bits() == (-0.0_f64).to_bits()
        {
            return false;
        }
        if lon < 0.0 {
            lon += 360.0;
        }
        if lon >= 360.0 {
            lon -= 360.0;
        }
        if let Some(m) = &matrix {
            let [x, y, z] = rectangular(lon.to_radians(), lat.to_radians(), 1.0);
            let mut rotated = [0.0; 3];
            if !rotate(m, x, y, z, &mut rotated) {
                return false;
            }
            let (mut angle, elevation, _) = polar(rotated[0], rotated[1], rotated[2]);
            if angle.to_bits() == (-0.0_f64).to_bits() {
                return false;
            }
            if angle < 0.0 {
                angle += std::f64::consts::TAU;
            }
            if angle >= std::f64::consts::TAU {
                angle -= std::f64::consts::TAU;
            }
            row[0] = angle.to_degrees();
            row[1] = elevation.to_degrees();
        } else {
            row[0] = lon;
            row[1] = lat;
        }
    }
    true
}

/// Parallel WCS pipelines can overlap rotations with other WCSLIB calls.
/// Only owned storage crosses the detach boundary. Each block is private.
#[pyfunction(signature=(sky, matrix, *, detached=false))]
pub(crate) fn wcs_frame_rows<'py>(
    py: Python<'py>,
    sky: &Bound<'py, PyArray2<f64>>,
    matrix: Option<[f64; 9]>,
    detached: bool,
) -> PyResult<Option<Bound<'py, PyArray2<f64>>>> {
    let n = sky.shape()[0];
    if !(1..=65536).contains(&n)
        || sky.shape()[1] != 2
        || !sky.is_c_contiguous()
        || !sky.dtype().is(numpy::dtype::<f64>(py))
        || sky.data() as usize % 8 != 0
        || matrix.is_some_and(|m| m.iter().any(|v| !(-1.01..=1.01).contains(v)))
    {
        return Err(bad());
    }
    if !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(None);
    }
    if detached && matrix.is_some() {
        use numpy::{ndarray::Array2, IntoPyArray};
        let source = crate::owned_f64(&sky.try_readonly()?)?;
        let converted = py.detach(move || {
            let mut rows = vec![0.0; source.len()];
            frame_rows(&source, &mut rows, matrix).then_some(rows)
        });
        return converted
            .map(|rows| {
                Array2::from_shape_vec((n, 2), rows)
                    .map(|a| a.into_pyarray(py))
                    .map_err(|_| bad())
            })
            .transpose();
    }
    let out = PyArray2::zeros(py, [n, 2], false);
    let ok = frame_rows(
        sky.try_readonly()?.as_slice()?,
        out.try_readwrite()?.as_slice_mut()?,
        matrix,
    );
    Ok(ok.then_some(out))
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

#[derive(Clone, Copy)]
enum Operation {
    Norm,
    Dot,
    Cross,
}

// ERFA's pdp starts with a product. Unlike rxp there is no initial
// positive zero, which matters if all three products are negative zero.
#[inline]
fn vector_product(op: Operation, a: [f64; 3], b: [f64; 3], dst: &mut [f64]) -> bool {
    let mut missing = None;
    for v in a.into_iter().chain(b) {
        let bits = v.to_bits();
        if bits & ABS > BOUND {
            if bits & ABS < QNAN || missing.is_some_and(|prior| prior != bits) {
                return false;
            }
            missing = Some(bits);
        }
    }
    let [x, y, z] = a;
    let [u, v, w] = b;
    match op {
        Operation::Norm => dst[0] = ((x * x + y * y) + z * z).sqrt(),
        Operation::Dot => dst[0] = (x * u + y * v) + z * w,
        Operation::Cross => {
            dst[0] = y * w - z * v;
            dst[1] = z * u - x * w;
            dst[2] = x * v - y * u;
        }
    }
    true
}

/// Read component arrays directly without constructing two stacked xyz inputs.
#[pyfunction(signature = (x, y, z, u, v, w, dst, operation, workers=1))]
#[allow(clippy::too_many_arguments)]
pub(crate) fn cartesian_product(
    x: &Bound<'_, PyArray1<f64>>,
    y: &Bound<'_, PyArray1<f64>>,
    z: &Bound<'_, PyArray1<f64>>,
    u: &Bound<'_, PyArray1<f64>>,
    v: &Bound<'_, PyArray1<f64>>,
    w: &Bound<'_, PyArray1<f64>>,
    dst: &Bound<'_, PyArray1<f64>>,
    operation: &str,
    workers: usize,
) -> PyResult<bool> {
    let (op, width) = match operation {
        "norm" => (Operation::Norm, 1),
        "dot" => (Operation::Dot, 1),
        "cross" => (Operation::Cross, 3),
        _ => return Err(bad()),
    };
    let n = x.len();
    let inputs = [x, y, z, u, v, w];
    if !(1..=MAX).contains(&n)
        || inputs.iter().any(|a| !vector(a, n))
        || !vector(dst, n * width)
        || !dst.is_c_contiguous()
        || !separate(&inputs.map(span), &[span(dst)])
    {
        return Err(bad());
    }
    // A normal public norm passes the same three arrays twice. Preserve
    // validation of all six arguments on other private-binding calls.
    let same_norm = matches!(op, Operation::Norm)
        && [x, y, z]
            .iter()
            .zip([u, v, w])
            .all(|(a, b)| a.data() == b.data() && a.strides() == b.strides());
    let [x, y, z, u, v, w] = inputs.map(|a| a.try_readonly());
    let arrays = [x?, y?, z?, u?, v?, w?];
    let [x, y, z, u, v, w] = std::array::from_fn(|i| arrays[i].as_array());
    let mut target = dst.try_readwrite()?;
    let chunk = chunk_size(n, workers);
    let parts = target.as_slice_mut()?.chunks_mut(chunk * width);
    if same_norm {
        return Ok(apply_chunks(chunk, parts, |offset, out| {
            for (j, dst) in out.iter_mut().enumerate() {
                let i = offset + j;
                let (a, b, c) = (x[i], y[i], z[i]);
                if !supported_triple(a, b, c) {
                    return false;
                }
                *dst = ((a * a + b * b) + c * c).sqrt();
            }
            true
        }));
    }
    Ok(apply_chunks(chunk, parts, |offset, out| {
        for (j, row) in out.chunks_exact_mut(width).enumerate() {
            let i = offset + j;
            if !vector_product(op, [x[i], y[i], z[i]], [u[i], v[i], w[i]], row) {
                return false;
            }
        }
        true
    }))
}

// Addition and subtraction convert the right coordinate to the left unit
// before arithmetic. Keep the two roundings separate even for subtraction.
#[inline]
fn translated(a: f64, b: f64, scale: f64, subtract: bool) -> Option<f64> {
    let (x, y) = (a.to_bits() & ABS, b.to_bits() & ABS);
    if x > BOUND || y > BOUND {
        // A unique quiet NaN propagates unchanged. Decline conflicting
        // payloads, signaling NaNs, infinities and potentially huge values.
        if !supported_triple(a, b, 0.0) {
            return None;
        }
        return Some(if x >= QNAN { a } else { b });
    }
    let right = scale * b;
    Some(if subtract { a - right } else { a + right })
}

/// Read each packed position once and write three independent final arrays.
/// Either side can be a fixed position. On decline the caller discards all
/// three private outputs, including any chunks that already finished.
#[pyfunction(signature = (left, right, output, scales, subtract, workers=1))]
pub(crate) fn cartesian_translate(
    left: [Bound<'_, PyArray1<f64>>; 3],
    right: [Bound<'_, PyArray1<f64>>; 3],
    output: [Bound<'_, PyArray1<f64>>; 3],
    scales: [f64; 3],
    subtract: bool,
    workers: usize,
) -> PyResult<bool> {
    let (na, nb) = (left[0].len(), right[0].len());
    let n = na.max(nb);
    if !(1..=MAX).contains(&n)
        || (na != 1 && na != n)
        || (nb != 1 && nb != n)
        || !(1..=8).contains(&workers)
        // Mpc to mm is about 3.09e25. All accepted scale factors
        // are below 2^87, leaving ample headroom for the sum.
        || scales.iter().any(|s| !(1e-26..=1e26).contains(s))
        || left.iter().any(|q| !vector(q, na))
        || right.iter().any(|q| !vector(q, nb))
        || output.iter().any(|q| !vector(q, n) || !q.is_c_contiguous())
    {
        return Err(bad());
    }
    let [x, y, z] = &left;
    let [u, v, w] = &right;
    let [ox, oy, oz] = &output;
    if !separate(&[x, y, z, u, v, w].map(span), &[ox, oy, oz].map(span)) {
        return Err(bad());
    }
    let [x, y, z, u, v, w] = [x, y, z, u, v, w].map(|q| q.try_readonly());
    let arrays = [x?, y?, z?, u?, v?, w?];
    let [x, y, z, u, v, w] = std::array::from_fn(|i| arrays[i].as_array());
    let (mut ox, mut oy, mut oz) = (
        ox.try_readwrite()?,
        oy.try_readwrite()?,
        oz.try_readwrite()?,
    );
    let chunk = chunk_size(n, workers);
    let parts = ox
        .as_slice_mut()?
        .chunks_mut(chunk)
        .zip(oy.as_slice_mut()?.chunks_mut(chunk))
        .zip(oz.as_slice_mut()?.chunks_mut(chunk));
    Ok(apply_chunks(chunk, parts, |offset, ((a, b), c)| {
        for k in 0..a.len() {
            let i = if na == 1 { 0 } else { offset + k };
            let j = if nb == 1 { 0 } else { offset + k };
            let Some(ax) = translated(x[i], u[j], scales[0], subtract) else {
                return false;
            };
            let Some(by) = translated(y[i], v[j], scales[1], subtract) else {
                return false;
            };
            let Some(cz) = translated(z[i], w[j], scales[2], subtract) else {
                return false;
            };
            (a[k], b[k], c[k]) = (ax, by, cz);
        }
        true
    }))
}

/// Arrays passed as destinations are private scratch. A decline discards them.
#[pyfunction]
#[pyo3(signature = (lon,lat,radius,scales,dst,workers=1))]
pub(crate) fn spherical_rows(
    lon: &Bound<'_, PyArray1<f64>>,
    lat: &Bound<'_, PyArray1<f64>>,
    radius: Option<&Bound<'_, PyArray1<f64>>>,
    scales: [f64; 2],
    dst: &Bound<'_, PyArray2<f64>>,
    workers: usize,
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
    let radius = radius.as_ref().map(|r| r.as_array());
    let chunk = chunk_size(n, workers);
    let parts = target.as_slice_mut()?.chunks_mut(3 * chunk);
    Ok(apply_chunks(chunk, parts, |offset, out| {
        for (j, row) in out.chunks_exact_mut(3).enumerate() {
            let i = offset + j;
            let (a, b) = (lon[i], lat[i]);
            let d = radius.as_ref().map_or(1.0, |r| r[i]);
            if !supported_triple(a, b, d) {
                return false;
            }
            let (x, y) = (a * scales[0], b * scales[1]);
            if x.abs() > 8. || y.abs() > 2. {
                return false;
            }
            // Off-disk distances have no Cartesian components. All
            // products contain the same already-validated quiet NaN.
            if d.is_nan() {
                row.fill(d);
            } else {
                row.copy_from_slice(&rectangular(x, y, d));
            }
        }
        true
    }))
}

#[pyfunction]
#[pyo3(signature = (x,y,z,lon,lat,radius,workers=1))]
pub(crate) fn polar_rows(
    x: &Bound<'_, PyArray1<f64>>,
    y: &Bound<'_, PyArray1<f64>>,
    z: &Bound<'_, PyArray1<f64>>,
    lon: &Bound<'_, PyArray1<f64>>,
    lat: &Bound<'_, PyArray1<f64>>,
    radius: Option<&Bound<'_, PyArray1<f64>>>,
    workers: usize,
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
    let chunk = chunk_size(n, workers);
    let mut radii = radius
        .as_mut()
        .map(|r| r.as_slice_mut().map(|s| s.chunks_mut(chunk)))
        .transpose()?;
    let parts = lon
        .chunks_mut(chunk)
        .zip(lat.chunks_mut(chunk))
        .map(|(l, b)| (l, b, radii.as_mut().and_then(Iterator::next)));
    Ok(apply_chunks(
        chunk,
        parts,
        |offset, (lon, lat, mut radius)| {
            for j in 0..lon.len() {
                let i = offset + j;
                let (a, b, c) = (x[i], y[i], z[i]);
                if !supported_triple(a, b, c) {
                    return false;
                }
                // Keep the general path for partially missing triples.
                // In particular ERFA uses positive zero latitude for z == 0.
                let (theta, phi, norm) = if a.is_nan() && b.is_nan() && c.is_nan() {
                    (a, a, a)
                } else {
                    polar(a, b, c)
                };
                lon[j] = theta;
                lat[j] = phi;
                if let Some(r) = radius.as_deref_mut() {
                    r[j] = norm;
                }
            }
            true
        },
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn frame_wrapping_and_declines() {
        let mut dst = [0.0; 6];
        assert!(frame_rows(
            &[-360.0, -90.0, -0.125, -0.0, 719.5, 90.0],
            &mut dst,
            None
        ));
        assert_eq!(dst, [0.0, -90.0, 359.875, -0.0, 359.5, 90.0]);
        assert_eq!(dst[3].to_bits(), (-0.0_f64).to_bits());
        for invalid in [-0.0, -361.0, 720.0, f64::INFINITY, f64::NAN] {
            assert!(!frame_rows(&[invalid, 0.0], &mut dst, None));
        }
        for invalid in [-91.0, 91.0, f64::NEG_INFINITY, f64::NAN] {
            assert!(!frame_rows(&[1.0, invalid], &mut dst, None));
        }
    }

    #[test]
    fn frame_keeps_the_rotation() {
        let mut dst = [0.0; 2];
        let m = [0., -1., 0., 1., 0., 0., 0., 0., 1.];
        assert!(frame_rows(&[0., 0.], &mut dst, Some(m)));
        assert_eq!(dst, [90., 0.]);
        let identity = [1., 0., 0., 0., 1., 0., 0., 0., 1.];
        assert!(frame_rows(&[270., 0.], &mut dst, Some(identity)));
        assert_eq!(dst, [270., 0.]);
    }

    #[test]
    fn small_or_serial_shapes_stay_together() {
        assert_eq!(chunk_size(MIN_ROWS * 2 - 1, 8), MIN_ROWS * 2 - 1);
        assert_eq!(chunk_size(MAX, 1), MAX);
    }

    #[cfg(all(target_os = "linux", target_arch = "x86_64"))]
    #[test]
    fn disjoint_chunks_complete_even_on_a_late_decline() {
        let parent = thread::current().id();
        for decline in [None, Some(0), Some(9), Some(18)] {
            let mut data = [usize::MAX; 20];
            let ok = apply_chunks(9, data.chunks_mut(9), |offset, part| {
                assert_eq!(thread::current().id() == parent, offset == 0);
                for (index, value) in part.iter_mut().enumerate() {
                    *value = offset + index;
                }
                Some(offset) != decline
            });
            assert_eq!(ok, decline.is_none());
            assert_eq!(data, std::array::from_fn(|i| i));
        }
    }

    #[test]
    fn translation_rounding_and_declines() {
        // (1+eps)*(1-eps) rounds to one. Contracting this with the
        // subtraction would instead give a small nonzero displacement.
        let e = f64::EPSILON;
        assert_eq!(translated(1.0, 1.0 + e, 1.0 - e, true), Some(0.0));
        for (a, b, minus, expected) in [
            (-0.0_f64, -0.0, false, -0.0_f64),
            (-0.0, 0.0, true, -0.0),
            (0.0, -0.0, true, 0.0),
        ] {
            assert_eq!(
                translated(a, b, 1.0, minus).unwrap().to_bits(),
                expected.to_bits()
            );
        }
        let missing = f64::from_bits(0xfff8_0000_0000_0001);
        assert_eq!(
            translated(1.0, missing, 2.0, true).unwrap().to_bits(),
            missing.to_bits()
        );
        assert!(translated(missing, f64::NAN, 1.0, false).is_none());
        assert!(translated(f64::INFINITY, 1.0, 1.0, true).is_none());
    }

    #[test]
    fn signed_permutations_match_rxp_and_validate_before_use() {
        let nan = f64::from_bits(0xfff8_0000_0000_1234);
        let tiny = f64::from_bits(1);
        for order in [
            [0, 1, 2],
            [1, 2, 0],
            [2, 0, 1],
            [0, 2, 1],
            [1, 0, 2],
            [2, 1, 0],
        ] {
            for signed in 0..8 {
                let mut matrix = [-0.0; 9];
                for (j, &axis) in order.iter().enumerate() {
                    matrix[3 * j + axis] = if signed & (1 << j) == 0 { 1. } else { -1. };
                }
                let axes = signed_axes(&matrix).unwrap();
                for x in [nan, -0., 0., -tiny, 1., f64::INFINITY, 1e125] {
                    for y in [-0., tiny, -1., nan, -nan] {
                        let mut a = [0.; 3];
                        let mut b = [0.; 3];
                        let ok = rotate(&matrix, x, y, -0., &mut a);
                        assert_eq!(permute(&axes, [x, y, -0.], &mut b), ok);
                        if ok {
                            assert_eq!(a.map(f64::to_bits), b.map(f64::to_bits));
                        }
                    }
                }
            }
        }
        for m in [
            [0.; 9],
            [1., 0., 0., 1., 0., 0., 0., 0., 1.],
            [1., tiny, 0., 0., 1., 0., 0., 0., 1.],
            [1., 0., 0., 0., 1., 0., 0., 0., 1. - f64::EPSILON],
        ] {
            assert!(signed_axes(&m).is_none());
        }
    }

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
