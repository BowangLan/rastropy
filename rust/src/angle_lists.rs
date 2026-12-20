//! Pack exact numeric list elements for Astropy Angle and SkyCoord.
//! Keep Python objects pinned and the GIL held. No coercion of foreign objects.
use numpy::{dtype, PyArray1, PyArrayDescrMethods};
use pyo3::{
    prelude::*,
    types::{PyFloat, PyInt, PyList},
};

const MAX_ITEMS: usize = 2_000_000;
const EXACT_INTEGER: i64 = 1_i64 << 53;

fn exact_integer(value: i64) -> Option<f64> {
    (-EXACT_INTEGER..=EXACT_INTEGER)
        .contains(&value)
        .then_some(value as f64)
}

/// The outer list belongs to the caller. The result is a fresh NumPy-owned
/// vector, including when the input aliases a scalar several times.
#[pyfunction]
pub(crate) fn angle_numbers<'py>(
    py: Python<'py>,
    values: &Bound<'py, PyAny>,
) -> PyResult<Option<Bound<'py, PyAny>>> {
    let Ok(seq) = values.cast_exact::<PyList>() else {
        return Ok(None);
    };
    let n = seq.len();
    if !(2..=MAX_ITEMS).contains(&n) {
        return Ok(None);
    }
    let first = seq.get_item(0)?;
    let cls = first.get_type();
    if cls.is(dtype::<f32>(py).typeobj()) {
        let mut out = Vec::with_capacity(n);
        for item in seq.iter() {
            if item.get_type_ptr() != cls.as_type_ptr() {
                return Ok(None);
            }
            let value = item.extract::<f32>()?;
            if !value.is_finite() {
                return Ok(None);
            }
            out.push(value);
        }
        return Ok(Some(PyArray1::from_slice(py, &out).into_any()));
    }

    let real = first.is_exact_instance_of::<PyFloat>() || cls.is(dtype::<f64>(py).typeobj());
    if !real
        && !first.is_exact_instance_of::<PyInt>()
        && !cls.is(dtype::<i64>(py).typeobj())
        && !cls.is(dtype::<i32>(py).typeobj())
    {
        return Ok(None);
    }
    let mut out = Vec::with_capacity(n);
    for item in seq.iter() {
        if item.get_type_ptr() != cls.as_type_ptr() {
            return Ok(None);
        }
        let value = if real {
            let v = item.extract::<f64>()?;
            if !v.is_finite() {
                return Ok(None);
            }
            v
        } else {
            let Ok(v) = item.extract::<i64>() else {
                return Ok(None);
            };
            let Some(x) = exact_integer(v) else {
                return Ok(None);
            };
            x
        };
        out.push(value);
    }
    Ok(Some(PyArray1::from_slice(py, &out).into_any()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn integers_round_trip_through_binary64() {
        for n in [-EXACT_INTEGER, -1, 0, 1, EXACT_INTEGER - 1, EXACT_INTEGER] {
            assert_eq!(exact_integer(n).map(|x| x as i64), Some(n));
        }
        for n in [i64::MIN, -EXACT_INTEGER - 1, EXACT_INTEGER + 1, i64::MAX] {
            assert_eq!(exact_integer(n), None);
        }
    }
}
