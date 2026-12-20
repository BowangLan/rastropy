//! A Quantity made from one number has a fresh zero-dimensional ndarray as
//! its base. Preserve both owners, the scalar dtype, and every floating bit.
use numpy::npyffi::{self, NpyTypes, PY_ARRAY_API};
use pyo3::{
    exceptions::{PyKeyError, PyTypeError},
    prelude::*,
    types::{PyDict, PyFloat, PyFloatMethods, PyInt, PyList, PyTuple, PyType},
};
use std::ptr::null_mut;

const LIMIT: i64 = 1 << 53;

fn exact_integer(number: i64) -> Option<f64> {
    if (-LIMIT..=LIMIT).contains(&number) {
        Some(number as f64)
    } else {
        None
    }
}

fn numpy_type<const N: usize>(value: &Bound<'_, PyAny>, types: [NpyTypes; N]) -> bool {
    let kind = value.get_type_ptr();
    let py = value.py();
    types
        .into_iter()
        // SAFETY: all callers supply built-in scalar types from the NumPy API.
        .any(|ty| kind == unsafe { PY_ARRAY_API.get_type_object(py, ty) })
}

fn ordinary_numpy_scalar(value: &Bound<'_, PyAny>) -> bool {
    numpy_type(
        value,
        [
            NpyTypes::PyFloatArrType_Type,
            NpyTypes::PyDoubleArrType_Type,
            NpyTypes::PyCFloatArrType_Type,
            NpyTypes::PyCDoubleArrType_Type,
        ],
    )
}

fn integer(value: &Bound<'_, PyAny>) -> bool {
    value.cast_exact::<PyInt>().is_ok()
        || numpy_type(
            value,
            [
                NpyTypes::PyByteArrType_Type,
                NpyTypes::PyShortArrType_Type,
                NpyTypes::PyIntArrType_Type,
                NpyTypes::PyLongArrType_Type,
                NpyTypes::PyLongLongArrType_Type,
                NpyTypes::PyUByteArrType_Type,
                NpyTypes::PyUShortArrType_Type,
                NpyTypes::PyUIntArrType_Type,
                NpyTypes::PyULongArrType_Type,
                NpyTypes::PyULongLongArrType_Type,
            ],
        )
}

enum Value {
    Double(f64),
    Integer,
    Numpy,
}

fn classify(value: &Bound<'_, PyAny>) -> Option<Value> {
    if let Ok(x) = value.cast_exact::<PyFloat>() {
        Some(Value::Double(x.value()))
    } else if ordinary_numpy_scalar(value) {
        Some(Value::Numpy)
    } else if integer(value) {
        Some(Value::Integer)
    } else {
        None
    }
}

fn owner<'py>(
    value: &Bound<'py, PyAny>,
    kind: Value,
    ndarray: *mut pyo3::ffi::PyTypeObject,
) -> PyResult<Option<Bound<'py, PyAny>>> {
    let py = value.py();
    let number = match kind {
        Value::Double(x) => x,
        Value::Integer => {
            // Only exact Python ints and NumPy's built-in integer scalars.
            // Astropy creates an integer array then casts it to binary64.
            let mut overflow = 0;
            // SAFETY: a live Python integer or exact NumPy integer with the
            // standard __index__ method, plus a writable overflow indicator.
            let n =
                unsafe { pyo3::ffi::PyLong_AsLongLongAndOverflow(value.as_ptr(), &mut overflow) };
            if n == -1 {
                if let Some(e) = PyErr::take(py) {
                    return Err(e);
                }
            }
            let Some(x) = exact_integer(n).filter(|_| overflow == 0) else {
                return Ok(None);
            };
            x
        }
        Value::Numpy => {
            // SAFETY: only exact floating and complex NumPy scalars arrive here. NULL keeps
            // the scalar dtype. FromScalar returns a new owner or an exception.
            return unsafe {
                Bound::from_owned_ptr_or_err(
                    py,
                    PY_ARRAY_API.PyArray_FromScalar(py, value.as_ptr(), null_mut()),
                )
                .map(Some)
            };
        }
    };

    // SAFETY: ndarray is NumPy's own type. This is the C API equivalent of
    // PyArray_SimpleNew(0, NULL, NPY_DOUBLE). No user buffer, shape or stride
    // is supplied. A 0-d array has one slot. Initialize all eight bytes before
    // any other Python operation can expose this owner or run its finalizer.
    unsafe {
        let base = Bound::from_owned_ptr_or_err(
            py,
            PY_ARRAY_API.PyArray_New(
                py,
                ndarray,
                0,
                null_mut(),
                npyffi::NPY_TYPES::NPY_DOUBLE as i32,
                null_mut(),
                null_mut(),
                0,
                0,
                null_mut(),
            ),
        )?;
        let a = base.as_ptr().cast::<npyffi::PyArrayObject>();
        (*a).data.cast::<u64>().write_unaligned(number.to_bits());
        Ok(Some(base))
    }
}

/// Python supplies an already checked ordinary unit and the original Quantity.
/// Recheck the actual scalar type and ndarray ancestry even for private callers.
fn kernel<'py>(
    cls: &Bound<'py, PyType>,
    value: &Bound<'py, PyAny>,
    kind: Value,
    unit: &Bound<'py, PyAny>,
) -> PyResult<Option<Bound<'py, PyAny>>> {
    let py = value.py();
    // SAFETY: both pointers refer to live Python types. Use the actual C
    // subtype check, which cannot be overridden by a metaclass.
    let ndarray = unsafe { PY_ARRAY_API.get_type_object(py, NpyTypes::PyArray_Type) };
    if cls.as_type_ptr() == ndarray
        || unsafe { pyo3::ffi::PyType_IsSubtype(cls.as_type_ptr(), ndarray) } == 0
    {
        return Ok(None);
    }
    let Some(array) = owner(value, kind, ndarray)? else {
        return Ok(None);
    };
    // SAFETY: owner() only returns fresh ndarrays. The checked subclass
    // view invokes __array_finalize__ and retains its own reference to the
    // owner. No reinterpretation, raw references or aliases escape.
    let result = unsafe {
        Bound::from_owned_ptr_or_err(
            py,
            PY_ARRAY_API.PyArray_View(py, array.as_ptr().cast(), null_mut(), cls.as_type_ptr()),
        )?
    };
    result.setattr(pyo3::intern!(py, "_unit"), unit)?;
    Ok(Some(result))
}

fn unchanged(py: Python<'_>, checks: &Bound<'_, PyAny>) -> PyResult<bool> {
    // The scope passes mapping proxies for classes and actual module dicts.
    // Compare the exact descriptor, without calling its getter.
    let groups = checks.cast::<PyTuple>()?.as_slice().chunks_exact(3);
    if !groups.remainder().is_empty() {
        return Ok(false);
    }
    for group in groups {
        match group[0].get_item(&group[1]) {
            Ok(current) if current.is(&group[2]) => {}
            Ok(_) => return Ok(false),
            Err(err) if err.is_instance_of::<PyKeyError>(py) => return Ok(false),
            Err(err) => return Err(err),
        }
    }
    Ok(true)
}

/// The only keywords considered here are exact ASCII "unit" keys. Preserve
/// the caller's original kwargs for every other spelling and failure.
fn unit_keyword<'py>(kw: &Bound<'py, PyDict>) -> PyResult<Option<Bound<'py, PyAny>>> {
    if kw.len() == 1 {
        if let Some((k, unit)) = kw.iter().next() {
            if k.cast_exact::<pyo3::types::PyString>().is_ok()
                && k.eq(pyo3::intern!(kw.py(), "unit"))?
            {
                return Ok(Some(unit));
            }
        }
    }
    Ok(None)
}

/// Bound with functools.partial, keeping every Python reference visible to
/// the cyclic GC. Don't consume a keyword meant for the original constructor.
#[pyfunction(signature=(policy, /, *args, **kwargs))]
pub(crate) fn quantity_scalar<'py>(
    policy: &Bound<'py, PyTuple>,
    args: &Bound<'py, PyTuple>,
    kwargs: Option<&Bound<'py, PyDict>>,
) -> PyResult<Bound<'py, PyAny>> {
    let py = args.py();
    // See _quantity_scalar.wrap. Keeping the immutable tuple on the
    // partial avoids storing user objects or raw pointers in global state.
    let invalid = || PyTypeError::new_err("invalid scalar policy");
    let [fallback, objects, unit_types, bindings, active, switch, trace, ctor] = policy.as_slice()
    else {
        return Err(invalid());
    };
    let [scope, state, qty, namespace, target] = objects.cast::<PyTuple>()?.as_slice() else {
        return Err(invalid());
    };
    let [get_context, get_backend, auto, get_ident, owner_id] =
        active.cast::<PyTuple>()?.as_slice()
    else {
        return Err(invalid());
    };
    let [env, disabled, enabled] = switch.cast::<PyTuple>()?.as_slice() else {
        return Err(invalid());
    };
    let [audit, report] = trace.cast::<PyTuple>()?.as_slice() else {
        return Err(invalid());
    };
    let [new, defaults, lookup] = ctor.cast::<PyTuple>()?.as_slice() else {
        return Err(invalid());
    };
    // The collection hook only handles exact lists and tuples. Preserve
    // its keyword binding and all stack options. Other misses can go
    // straight to Astropy, skipping a second Python argument wrapper.
    let delegate = || match args.as_slice() {
        [_] => fallback.call(args, kwargs),
        [_, v] | [_, v, _]
            if v.cast_exact::<PyList>().is_ok() || v.cast_exact::<PyTuple>().is_ok() =>
        {
            fallback.call(args, kwargs)
        }
        _ => new.call(args, kwargs),
    };
    let keyword;
    let (cls, value, unit) = match (args.as_slice(), kwargs) {
        ([cls, value, unit], None) => (cls, value, unit),
        ([cls, value], None) => (cls, value, target),
        ([cls, value], Some(kw)) => {
            let Some(u) = unit_keyword(kw)? else {
                return delegate();
            };
            keyword = u;
            (cls, value, &keyword)
        }
        _ => return delegate(),
    };
    let unit = if unit.is_none() { target } else { unit };
    let Some(kind) = classify(value) else {
        return delegate();
    };
    if !cls.is(qty)
        || !get_context.call0()?.is(scope)
        || !get_backend.call0()?.is(auto)
        || !get_ident.call0()?.eq(owner_id)?
        || !unchanged(py, bindings)?
        || (env.cast::<PyDict>()?.contains(disabled)? && !enabled.call0()?.is_truthy()?)
        || !new.getattr(pyo3::intern!(py, "__defaults__"))?.is(defaults)
        || !namespace
            .get_item(pyo3::intern!(py, "__new__"))
            .is_ok_and(|s| {
                state
                    .get_item(pyo3::intern!(py, "_builder"))
                    .is_ok_and(|d| s.is(&d))
            })
    {
        return delegate();
    }
    let resolved;
    let text = unit.cast_exact::<pyo3::types::PyString>().is_ok();
    let unit = if text {
        resolved = lookup.call1((unit,))?;
        &resolved
    } else {
        unit
    };
    if !unit_types.cast::<PyTuple>()?.as_slice().iter()
            .any(|ty| ty.as_ptr().cast() == unit.get_type_ptr())
        // Unit(unit) reads its cached physical type. Leave any first
        // computation, lazy mutation and associated failures to Astropy.
        || (!text && !unit.getattr(pyo3::intern!(py, "__dict__"))?
            .contains(pyo3::intern!(py, "_physical_type_id"))?)
    {
        return delegate();
    }
    let Some(result) = kernel(cls.cast::<PyType>()?, value, kind, unit)? else {
        return delegate();
    };
    let key = pyo3::intern!(py, "accepted");
    let n = state.get_item(key)?.extract::<usize>()?;
    state.set_item(key, n.saturating_add(1))?;
    if !audit.call0()?.is_none() {
        let route = if text { "scalar unit name" } else { "scalar" };
        report.call1(("Quantity.__new__", "rust", route))?;
    }
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn binary64_integer_bounds() {
        for n in [i64::MIN, -LIMIT - 1, LIMIT + 1, i64::MAX] {
            assert_eq!(exact_integer(n), None);
        }
        for n in [-LIMIT, -LIMIT + 1, -1, 0, 1, LIMIT - 1, LIMIT] {
            assert_eq!(exact_integer(n).unwrap() as i64, n);
        }
    }
}
