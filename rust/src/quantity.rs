//! Copy ordinary Quantity buffers into one NumPy-owned array. Unit conversion
//! and all scientific dispatch stay with the Python owner. Never release the
//! GIL while looking at a Python list or an input Quantity.
use numpy::{
    ndarray::IxDyn, Element, IntoPyArray, PyArrayDyn, PyArrayMethods, PyUntypedArray,
    PyUntypedArrayMethods,
};
use pyo3::{
    prelude::*,
    types::{PyDict, PyList, PyTuple, PyType},
};

const MAX_INPUTS: usize = 2_000_000;
const MAX_VALUES: usize = 32_000_000;
const MAX_UNITS: usize = 32;

type Batch<'py> = (
    Bound<'py, PyAny>,
    Vec<Bound<'py, PyAny>>,
    Option<Bound<'py, PyAny>>,
);

fn layout(n: usize, shape: &[usize], join: bool) -> Option<(usize, Vec<usize>)> {
    if !(2..=MAX_INPUTS).contains(&n) || shape.len() > 6 || shape.contains(&0) {
        return None;
    }
    let width = shape.iter().try_fold(1usize, |a, &b| a.checked_mul(b))?;
    if width > MAX_VALUES / n {
        return None;
    }
    let mut dims = shape.to_vec();
    if join {
        *dims.first_mut()? *= n;
    } else {
        dims.insert(0, n);
    }
    Some((width, dims))
}

// Read the live instance state without invoking descriptors or equality.
fn plain_unit<'py>(
    py: Python<'py>,
    item: &Bound<'py, PyAny>,
    unit_key: &Bound<'py, pyo3::types::PyString>,
    wrap_angle: Option<&Bound<'py, PyAny>>,
) -> PyResult<Option<Bound<'py, PyAny>>> {
    // SAFETY: CPython returns a new reference to the object's real
    // attribute dictionary, or NULL with an exception. No attribute
    // override can replace the dictionary used for the state check.
    let attrs = unsafe {
        Bound::from_owned_ptr_or_err(
            py,
            pyo3::ffi::PyObject_GenericGetDict(item.as_ptr(), std::ptr::null_mut()),
        )
    };
    let attrs = match attrs {
        Ok(d) => d,
        Err(err) if err.is_instance_of::<pyo3::exceptions::PyAttributeError>(py) => {
            return Ok(None)
        }
        Err(err) => return Err(err),
    };
    let Ok(dict) = attrs.cast_exact::<PyDict>() else {
        return Ok(None);
    };
    // A user-supplied method can alter conversions even on an instance
    // of the exact class. Decline any additional attributes.
    if let Some(expected) = wrap_angle {
        // A Longitude additionally stores its wrapping boundary. Only the
        // shared default object qualifies. Check identities, never equality.
        if dict.len() != 2 {
            return Ok(None);
        }
        let wrap_key = pyo3::intern!(py, "_wrap_angle");
        let mut unit = None;
        for (key, value) in dict.iter() {
            if key.is(unit_key) {
                unit = Some(value);
            } else if !key.is(wrap_key) || !value.is(expected) {
                return Ok(None);
            }
        }
        return Ok(unit);
    }
    if dict.len() != 1 {
        return Ok(None);
    }
    // Check the actual stored key. A lookup by value can run __eq__
    // on a non-string key supplied by the caller. Astropy's _set_unit
    // writes an interned attribute name.
    let Some((key, unit)) = dict.iter().next() else {
        return Ok(None);
    };
    if !key.is(unit_key) {
        return Ok(None);
    }
    Ok(Some(unit))
}

/// Finish one element of Quantity.__iter__ on demand. NumPy itself owns the
/// view/base chain. Do not cache an input pointer, unit, or metadata across
/// calls to next(): the caller may have changed any of them.
#[pyfunction]
pub(crate) fn quantity_row<'py>(
    py: Python<'py>,
    source: &Bound<'py, PyAny>,
    row: &Bound<'py, PyAny>,
    cls: &Bound<'py, PyType>,
    unit_types: &Bound<'py, PyTuple>,
) -> PyResult<Option<Bound<'py, PyAny>>> {
    if !source.get_type().is(cls) || source.cast::<PyUntypedArray>().is_err() {
        return Ok(None);
    }
    let Ok(array) = row.cast_exact::<PyUntypedArray>() else {
        return Ok(None);
    };
    let dtype = array.dtype();
    if !dtype.is(numpy::dtype::<f64>(py)) && !dtype.is(numpy::dtype::<f32>(py)) {
        return Ok(None);
    }
    let key = pyo3::intern!(py, "_unit");
    let Some(unit) = plain_unit(py, source, key, None)? else {
        return Ok(None);
    };
    let unit_type = unit.get_type();
    if !unit_types.iter().any(|ty| unit_type.is(&ty)) {
        return Ok(None);
    }
    // Same view operation as Astropy. This invokes the ndarray-input
    // finalizer. On a plain Quantity the second finalizer would see a
    // non-None unit, and there is no info field to propagate.
    // SAFETY: the exact ndarray row is live, cls is the actual type of
    // the checked NumPy source, and NULL keeps the original descriptor.
    // PyArray_View returns a new reference, or NULL with an exception.
    let result = unsafe {
        Bound::from_owned_ptr_or_err(
            py,
            numpy::npyffi::PY_ARRAY_API.PyArray_View(
                py,
                array.as_array_ptr(),
                std::ptr::null_mut(),
                cls.as_type_ptr(),
            ),
        )?
    };
    result.setattr(key, unit)?;
    Ok(Some(result))
}

fn gather<'py, T: Element + Copy>(
    py: Python<'py>,
    entries: &Bound<'py, PyAny>,
    n: usize,
    cls: &Bound<'py, PyType>,
    join: bool,
    wrap_angle: Option<&Bound<'py, PyAny>>,
) -> PyResult<Option<Batch<'py>>> {
    let first = entries.get_item(0)?;
    let Ok(array) = first.cast::<PyArrayDyn<T>>() else {
        return Ok(None);
    };
    // The first array establishes the exact NumPy subtype. Every subsequent
    // row must have this same type, even for a scalar with no dimensions.
    let row_type = array.get_type_ptr();
    if row_type.cast() != cls.as_ptr() {
        return Ok(None);
    }
    let shape = array.shape().to_vec();
    let Some((width, dims)) = layout(n, &shape, join) else {
        return Ok(None);
    };
    let dtype = numpy::dtype::<T>(py);
    let data = PyArrayDyn::<T>::zeros(py, IxDyn(&dims), false);
    let mut target = data.readwrite();
    let out = target.as_slice_mut()?;
    let list = entries.cast_exact::<PyList>().ok();
    let tuple = entries.cast_exact::<PyTuple>().ok();
    let unit_key = pyo3::intern!(py, "_unit");
    let mut units = Vec::<Bound<'py, PyAny>>::new();
    let mut labels = Vec::<u8>::new();
    for (i, row) in out.chunks_exact_mut(width).enumerate() {
        let item = match (list, tuple) {
            (Some(seq), _) => seq.get_item(i)?,
            (_, Some(seq)) => seq.get_item(i)?,
            _ => return Ok(None),
        };
        if item.get_type_ptr() != row_type {
            return Ok(None);
        }
        let Some(unit) = plain_unit(py, &item, unit_key, wrap_angle)? else {
            return Ok(None);
        };
        let code = match units.iter().position(|u| unit.is(u)) {
            Some(k) => k,
            None if units.len() == MAX_UNITS => return Ok(None),
            None => {
                units.push(unit);
                if units.len() == 2 {
                    labels.reserve_exact(n);
                    labels.resize(i, 0);
                }
                units.len() - 1
            }
        };
        if units.len() > 1 {
            labels.push(code as u8);
        }

        // SAFETY: exact type equality to the checked first NumPy array,
        // independent of the Python type argument. Dtype and shape are
        // per-instance properties and must still be checked on every row.
        let a = unsafe { item.cast_unchecked::<PyUntypedArray>() };
        if !a.dtype().is(&dtype) || a.ndim() != shape.len() || !a.is_c_contiguous() {
            return Ok(None);
        }
        if !shape.is_empty() && a.shape() != shape {
            return Ok(None);
        }
        // SAFETY: a is a NumPy array with the canonical T descriptor. The
        // checked, nonempty shape gives exactly width contiguous elements.
        // No Python calls or GIL release occur between the last check and
        // copying. The owner remains pinned and the fresh destination cannot
        // overlap. No shared Rust slice is made over mutable input storage.
        let src = unsafe { a.cast_unchecked::<PyArrayDyn<T>>() }.data();
        if src.is_null() || src.align_offset(std::mem::align_of::<T>()) != 0 {
            return Ok(None);
        }
        if width == 1 {
            // No dynamic-size memcpy for each scalar measurement.
            row[0] = unsafe { src.read() };
        } else {
            unsafe { std::ptr::copy_nonoverlapping(src, row.as_mut_ptr(), width) };
        }
    }
    drop(target);
    let codes = (!labels.is_empty()).then(|| labels.into_pyarray(py).into_any());
    Ok(Some((data.into_any(), units, codes)))
}

#[pyfunction(signature = (entries, cls, join, *, wrap_angle=None))]
pub(crate) fn quantity_collect<'py>(
    py: Python<'py>,
    entries: &Bound<'py, PyAny>,
    cls: &Bound<'py, PyType>,
    join: bool,
    wrap_angle: Option<&Bound<'py, PyAny>>,
) -> PyResult<Option<Batch<'py>>> {
    if !entries.is_exact_instance_of::<PyList>() && !entries.is_exact_instance_of::<PyTuple>() {
        return Ok(None);
    }
    let n = entries.len()?;
    if !(2..=MAX_INPUTS).contains(&n) {
        return Ok(None);
    }
    let first = entries.get_item(0)?;
    if !first.get_type().is(cls) {
        return Ok(None);
    }
    if first.cast::<PyArrayDyn<f64>>().is_ok() {
        gather::<f64>(py, entries, n, cls, join, wrap_angle)
    } else if first.cast::<PyArrayDyn<f32>>().is_ok() {
        gather::<f32>(py, entries, n, cls, join, wrap_angle)
    } else {
        Ok(None)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bounded_axis_zero_layout() {
        assert_eq!(layout(3, &[], false), Some((1, vec![3])));
        assert_eq!(layout(3, &[], true), None);
        assert_eq!(layout(3, &[2, 4], false), Some((8, vec![3, 2, 4])));
        assert_eq!(layout(3, &[2, 4], true), Some((8, vec![6, 4])));
        assert_eq!(
            layout(MAX_INPUTS, &[16], true),
            Some((16, vec![MAX_VALUES]))
        );
        assert!(layout(MAX_INPUTS, &[17], false).is_none());
        assert!(layout(MAX_INPUTS + 1, &[2], true).is_none());
        for shape in [&[usize::MAX, 2][..], &[0, 1], &[1; 7]] {
            assert!(layout(2, shape, true).is_none());
        }
    }
}
