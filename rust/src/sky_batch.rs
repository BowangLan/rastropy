//! Check degree pairs and pack ordinary directions while holding the GIL.
//! Validate the full input before constructing public coordinate objects.

use numpy::{IntoPyArray, PyArray1, PyArrayDyn, PyArrayMethods, PyUntypedArrayMethods};
use pyo3::{
    intern,
    prelude::*,
    types::{PyDict, PyInt, PyList, PySet, PyTuple},
};

const MAX_ROWS: usize = 16_000_000;
const MAX_OBJECTS: usize = 1_000_000;

type Output<'py> = (Bound<'py, PyArray1<f64>>, Bound<'py, PyArray1<f64>>);

fn attrs<'py>(x: &Bound<'py, PyAny>) -> Option<Bound<'py, PyDict>> {
    x.getattr(intern!(x.py(), "__dict__"))
        .ok()?
        .cast_into_exact::<PyDict>()
        .ok()
}

fn append(values: &Bound<'_, PyAny>, dest: &mut Vec<f64>, n: usize, lon: bool) -> Option<()> {
    let a = values.cast::<PyArrayDyn<f64>>().ok()?;
    if !a.is_c_contiguous()
        || a.data().align_offset(8) != 0
        || a.len() != n
        || !a.dtype().is(numpy::dtype::<f64>(a.py()))
    {
        return None;
    }
    let data = a.try_readonly().ok()?;
    let slice = data.as_slice().ok()?;
    extend_direction(slice, dest, lon)
}

// For finite nonnegative IEEE-754 numbers, the unsigned storage order is
// numeric order. Both infinities and all NaN encodings lie beyond the last
// admitted magnitude. Inspecting bits leaves even signalling NaNs untouched.
trait Direction: numpy::Element + Copy {
    fn canonical(self, longitude: bool) -> bool;
}

macro_rules! direction {
    ($f:ty, $bits:ty) => {
        impl Direction for $f {
            #[inline(always)]
            fn canonical(self, longitude: bool) -> bool {
                let raw = self.to_bits();
                let sign = (1 as $bits) << (<$bits>::BITS - 1);
                if longitude {
                    (raw < (360.0 as $f).to_bits()) | (raw == sign)
                } else {
                    (raw & !sign) <= (90.0 as $f).to_bits()
                }
            }
        }
    };
}
direction!(f32, u32);
direction!(f64, u64);

fn canonical<T: Direction>(values: &[T], longitude: bool) -> bool {
    // Reduce without branching per element so LLVM can vectorize the scan.
    values
        .iter()
        .fold(true, |valid, x| valid & x.canonical(longitude))
}

fn pair<T: Direction>(
    x: &Bound<'_, PyArrayDyn<T>>,
    y: &Bound<'_, PyArrayDyn<T>>,
) -> PyResult<bool> {
    for a in [x, y] {
        if a.data().align_offset(std::mem::align_of::<T>()) != 0 {
            return Err(pyo3::exceptions::PyValueError::new_err(
                "native arrays must be aligned",
            ));
        }
        if !a.is_c_contiguous() || !a.dtype().is(numpy::dtype::<T>(a.py())) {
            return Ok(false);
        }
    }
    if x.shape() != y.shape() || x.ndim() > 2 || !(1..=MAX_ROWS).contains(&x.len()) {
        return Ok(false);
    }
    let (Ok(lon), Ok(lat)) = (x.try_readonly(), y.try_readonly()) else {
        return Ok(false);
    };
    Ok(canonical(lon.as_slice()?, true) && canonical(lat.as_slice()?, false))
}

#[pyfunction]
pub(crate) fn sky_degrees(lon: &Bound<'_, PyAny>, lat: &Bound<'_, PyAny>) -> PyResult<bool> {
    if let (Ok(x), Ok(y)) = (lon.cast::<PyArrayDyn<f64>>(), lat.cast::<PyArrayDyn<f64>>()) {
        return pair(x, y);
    }
    if let (Ok(x), Ok(y)) = (lon.cast::<PyArrayDyn<f32>>(), lat.cast::<PyArrayDyn<f32>>()) {
        return pair(x, y);
    }
    Ok(false)
}

// A FITS table can expose either contiguous columns or fields from an
// interleaved record. Read unsigned words in host byte order so that we
// never need to interpret a foreign-endian float as a native float.
trait Word: numpy::Element + Copy {
    fn valid<const SWAP: bool>(self, lon: bool) -> bool;
}

macro_rules! word {
    ($t:ty, $f:ty) => {
        impl Word for $t {
            #[inline(always)]
            fn valid<const SWAP: bool>(self, lon: bool) -> bool {
                let bits = if SWAP { self.swap_bytes() } else { self };
                <$f>::from_bits(bits).canonical(lon)
            }
        }
    };
}
word!(u32, f32);
word!(u64, f64);

fn scan_words<T: Word, const SWAP: bool>(
    data: &numpy::PyReadonlyArrayDyn<'_, T>,
    lon: bool,
) -> bool {
    if let Ok(values) = data.as_slice() {
        return values.iter().fold(true, |ok, v| ok & v.valid::<SWAP>(lon));
    }
    data.as_array().iter().all(|v| v.valid::<SWAP>(lon))
}

fn word_pair<T: Word>(
    x: &Bound<'_, PyArrayDyn<T>>,
    y: &Bound<'_, PyArrayDyn<T>>,
    swapped: bool,
) -> PyResult<bool> {
    if x.shape() != y.shape() || x.ndim() > 2 || !(1..=MAX_ROWS).contains(&x.len()) {
        return Ok(false);
    }
    for a in [x, y] {
        if a.data().align_offset(std::mem::align_of::<T>()) != 0 {
            return Err(pyo3::exceptions::PyValueError::new_err(
                "native arrays must be aligned",
            ));
        }
        if !a.dtype().is(numpy::dtype::<T>(a.py())) {
            return Ok(false);
        }
        if !a.is_c_contiguous() {
            if a.ndim() != 1 {
                return Ok(false);
            }
            let stride = a.strides()[0];
            if stride <= 0 || stride % std::mem::size_of::<T>() as isize != 0 {
                return Ok(false);
            }
            if stride.checked_mul(a.len() as isize).is_none() {
                return Ok(false);
            }
        }
    }
    let (Ok(lon), Ok(lat)) = (x.try_readonly(), y.try_readonly()) else {
        return Ok(false);
    };
    Ok(if swapped {
        scan_words::<_, true>(&lon, true) && scan_words::<_, true>(&lat, false)
    } else {
        scan_words::<_, false>(&lon, true) && scan_words::<_, false>(&lat, false)
    })
}

#[pyfunction]
pub(crate) fn sky_degree_words(
    lon: &Bound<'_, PyAny>,
    lat: &Bound<'_, PyAny>,
    swapped: bool,
) -> PyResult<bool> {
    if let (Ok(x), Ok(y)) = (lon.cast::<PyArrayDyn<u64>>(), lat.cast::<PyArrayDyn<u64>>()) {
        return word_pair(x, y, swapped);
    }
    if let (Ok(x), Ok(y)) = (lon.cast::<PyArrayDyn<u32>>(), lat.cast::<PyArrayDyn<u32>>()) {
        return word_pair(x, y, swapped);
    }
    Ok(false)
}

fn extend_direction(slice: &[f64], dest: &mut Vec<f64>, lon: bool) -> Option<()> {
    if !canonical(slice, lon) {
        return None;
    }
    dest.extend_from_slice(slice);
    Some(())
}

#[pyfunction]
pub(crate) fn sky_collect<'py>(
    entries: &Bound<'py, PyAny>,
    contract: &Bound<'py, PyTuple>,
    mode: u8,
) -> Option<Output<'py>> {
    let py = entries.py();
    let list = entries.cast_exact::<PyList>().ok();
    let tuple = entries.cast_exact::<PyTuple>().ok();
    let count = match (list, tuple) {
        (Some(x), _) => x.len(),
        (_, Some(x)) => x.len(),
        _ => return None,
    };
    if !(2..=MAX_OBJECTS).contains(&count) || mode > 2 || contract.len() != 10 {
        return None;
    }
    let item_type = contract.get_item(0).ok()?;
    let frame_type = contract.get_item(1).ok()?;
    let spherical = contract.get_item(2).ok()?;
    let differential = contract.get_item(3).ok()?;
    let unit_sphere = contract.get_item(4).ok()?;
    let longitude = contract.get_item(5).ok()?;
    let latitude = contract.get_item(6).ok()?;
    let degree = contract.get_item(7).ok()?;
    let wrap = contract.get_item(8).ok()?;
    let info_type = contract.get_item(9).ok()?;
    let mut x = Vec::with_capacity(count);
    let mut y = Vec::with_capacity(count);
    let mut first_shape = None;
    macro_rules! field {
        ($obj:expr, $name:literal) => {
            $obj.get_item(intern!(py, $name)).ok()??
        };
    }
    for i in 0..count {
        let obj = match list {
            Some(x) => x.get_item(i).ok()?,
            None => tuple?.get_item(i).ok()?,
        };
        if !obj.get_type().is(&item_type) {
            return None;
        }
        let frame = if item_type.is(&frame_type) {
            obj
        } else {
            let sky = attrs(&obj)?;
            if !field!(sky, "_extra_frameattr_names")
                .cast_exact::<PySet>()
                .ok()?
                .is_empty()
            {
                return None;
            }
            if sky.len() == 3 {
                let info = field!(sky, "info");
                if !info.get_type().is(&info_type)
                    || !info
                        .getattr(intern!(py, "_attrs"))
                        .ok()?
                        .cast_exact::<PyDict>()
                        .ok()?
                        .is_empty()
                {
                    return None;
                }
            } else if sky.len() != 2 {
                return None;
            }
            field!(sky, "_sky_coord_frame")
        };
        if !frame.get_type().is(&frame_type) {
            return None;
        }
        let f = attrs(&frame)?;
        let optional = usize::from(f.contains(intern!(py, "cache")).ok()?)
            + usize::from(f.contains(intern!(py, "representation_info")).ok()?);
        if f.len() != 4 + optional
            || !field!(f, "_attr_names_with_defaults")
                .cast_exact::<PyList>()
                .ok()?
                .is_empty()
        {
            return None;
        }
        let repr = field!(f, "_representation")
            .cast_into_exact::<PyDict>()
            .ok()?;
        if repr.len() != 2
            || !field!(repr, "base").is(&spherical)
            || !field!(repr, "s").is(&differential)
        {
            return None;
        }
        let data = field!(f, "_data");
        if !data.get_type().is(&unit_sphere) {
            return None;
        }
        let r = attrs(&data)?;
        if r.len() != 3
            || !field!(r, "_differentials")
                .cast_exact::<PyDict>()
                .ok()?
                .is_empty()
        {
            return None;
        }
        let lon = field!(r, "_lon");
        let lat = field!(r, "_lat");
        if !lon.get_type().is(&longitude) || !lat.get_type().is(&latitude) {
            return None;
        }
        let a = attrs(&lon)?;
        let b = attrs(&lat)?;
        if a.len() != 2
            || b.len() != 1
            || !field!(a, "_wrap_angle").is(&wrap)
            || !field!(a, "_unit").is(&degree)
            || !field!(b, "_unit").is(&degree)
        {
            return None;
        }
        let shape = field!(f, "_shape").cast_into_exact::<PyTuple>().ok()?;
        let n = match shape.len() {
            0 if mode != 1 => 1,
            1 => shape
                .get_item(0)
                .ok()?
                .cast_exact::<PyInt>()
                .ok()?
                .extract::<usize>()
                .ok()?,
            _ => return None,
        };
        if n == 0 || n > MAX_ROWS - x.len() {
            return None;
        }
        // Stack requires identical shapes. Concatenation permits unequal
        // lengths. The SkyCoord constructor also promotes scalars to length 1.
        let dims = (shape.len(), n);
        if mode == 2 && *first_shape.get_or_insert(dims) != dims {
            return None;
        }
        if lon.cast::<PyArrayDyn<f64>>().ok()?.ndim() != shape.len()
            || lat.cast::<PyArrayDyn<f64>>().ok()?.ndim() != shape.len()
        {
            return None;
        }
        append(&lon, &mut x, n, true)?;
        append(&lat, &mut y, n, false)?;
    }
    Some((x.into_pyarray(py), y.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::{canonical, extend_direction, Word};

    #[test]
    fn fits_direction_predicates() {
        macro_rules! compare {
            ($f:ty,$u:ty) => {{
                for value in [0.0 as $f, 90.0, 360.0, <$f>::INFINITY] {
                    let bits = value.to_bits();
                    for raw in [bits.wrapping_sub(1), bits, bits + 1, <$u>::MAX] {
                        for x in [<$f>::from_bits(raw), -<$f>::from_bits(raw)] {
                            let word = x.to_bits();
                            for (lon, expected) in [
                                (true, (0.0..360.0).contains(&x)),
                                (false, (-90.0..=90.0).contains(&x)),
                            ] {
                                assert_eq!(word.valid::<false>(lon), expected);
                                assert_eq!(word.swap_bytes().valid::<true>(lon), expected);
                            }
                        }
                    }
                }
            }};
        }
        compare!(f32, u32);
        compare!(f64, u64);
    }

    #[test]
    fn ieee_limits_for_both_widths() {
        macro_rules! compare {
            ($f:ty,$u:ty) => {{
                for value in [0.0 as $f, 90.0, 360.0, <$f>::INFINITY] {
                    let bits = value.to_bits();
                    for raw in [bits.wrapping_sub(1), bits, bits + 1, <$u>::MAX] {
                        for x in [<$f>::from_bits(raw), -<$f>::from_bits(raw)] {
                            assert_eq!(canonical(&[x], true), (0.0..360.).contains(&x));
                            assert_eq!(canonical(&[x], false), (-90.0..=90.).contains(&x));
                        }
                    }
                }
            }};
        }
        compare!(f32, u32);
        compare!(f64, u64);
    }

    #[test]
    fn lane_boundaries_and_tails() {
        for n in [1, 2, 7, 8, 9, 16, 17, 127, 256, 257] {
            let mut input = vec![0.0_f64; n];
            for index in 0..n {
                input[index] = f64::from_bits(0x7ff0000000000001);
                assert!(!canonical(&input, true));
                assert!(!canonical(&input, false));
                input[index] = -0.0;
            }
            assert!(canonical(&input, true) && canonical(&input, false));
        }
    }

    #[test]
    fn boundaries_and_signed_zero() {
        let mut v = Vec::new();
        extend_direction(&[-0., 0., 359.99999999999994], &mut v, true).unwrap();
        assert_eq!(v[0].to_bits(), (-0.0f64).to_bits());
        extend_direction(&[-90., 90.], &mut v, false).unwrap();
        assert_eq!(v.len(), 5);
    }
    #[test]
    fn decline_invalid_buffer_before_extending() {
        let mut v = vec![3.];
        for (lon, invalid) in [
            (true, 360.),
            (true, -1e-14),
            (true, f64::NAN),
            (false, -91.),
            (false, 90.00000000000001),
            (false, f64::INFINITY),
        ] {
            assert!(extend_direction(&[1., invalid], &mut v, lon).is_none());
            assert_eq!(v, vec![3.]);
        }
    }
}
