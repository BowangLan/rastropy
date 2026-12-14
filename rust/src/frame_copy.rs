//! Copy the representation metadata cached on an ordinary coordinate frame.
//!
//! The graph has a fixed depth. Its mutable nodes are the root dictionary,
//! per-representation dictionaries, and optional lists of names and units.
//! Preflight every leaf *before* touching the caller's deepcopy memo. All
//! identity keys here are CPython ids, valid only for this one call.

use pyo3::prelude::*;
use pyo3::types::{PyDict, PyInt, PyList, PyString, PyTuple, PyType};

const MAX_ROWS: usize = 64;
const MAX_COLUMNS: usize = 16;
const MAX_MEMO: usize = 4096;

fn address(x: &Bound<'_, PyAny>) -> usize {
    x.as_ptr() as usize
}

struct Domain<'a, 'py> {
    memo: &'a Bound<'py, PyDict>,
    meta: &'a Bound<'py, PyType>,
    unit: &'a Bound<'py, PyType>,
    composite: &'a Bound<'py, PyType>,
}

impl Domain<'_, '_> {
    fn leaf(&self, item: &Bound<'_, PyAny>) -> PyResult<bool> {
        if self.memo.contains(address(item))? {
            return Ok(false);
        }
        if item.is_none() || item.is_exact_instance_of::<PyString>() {
            return Ok(true);
        }
        let ty = item.get_type();
        if !ty.is(self.unit) && !ty.is(self.composite) {
            return Ok(false);
        }
        // UnitBase.__deepcopy__ returns self. Respect instance overrides.
        let attrs = item.getattr("__dict__")?;
        let Ok(attrs) = attrs.cast_exact::<PyDict>() else {
            return Ok(false);
        };
        Ok(!attrs.contains("__deepcopy__")?)
    }

    fn sequence(&self, seq: &Bound<'_, PyAny>) -> PyResult<bool> {
        if self.memo.contains(address(seq))? {
            return Ok(false);
        }
        if let Ok(list) = seq.cast_exact::<PyList>() {
            if list.len() > MAX_COLUMNS
                || self
                    .memo
                    .get_item(address(self.memo))?
                    .is_some_and(|keep| keep.is(list))
            {
                return Ok(false);
            }
            for v in list.iter() {
                if !self.leaf(&v)? {
                    return Ok(false);
                }
            }
        } else if let Ok(tuple) = seq.cast_exact::<PyTuple>() {
            if tuple.len() > MAX_COLUMNS {
                return Ok(false);
            }
            for v in tuple.iter() {
                if !self.leaf(&v)? {
                    return Ok(false);
                }
            }
        } else {
            return Ok(false);
        }
        Ok(true)
    }

    fn admits(&self, info: &Bound<'_, PyDict>) -> PyResult<bool> {
        if !info.is_exact_instance_of::<PyDict>()
            || !self.memo.is_exact_instance_of::<PyDict>()
            || self.memo.len() > MAX_MEMO
            || !(1..=MAX_ROWS).contains(&info.len())
            || self
                .memo
                .iter()
                .any(|(k, _)| !k.is_exact_instance_of::<PyInt>())
            || self.memo.contains(address(info))?
        {
            return Ok(false);
        }
        if let Some(items) = self.memo.get_item(address(self.memo))? {
            if !items.is_exact_instance_of::<PyList>() {
                return Ok(false);
            }
        }
        for (repr, fields) in info.iter() {
            if !repr.get_type().is(self.meta)
                || self.memo.contains(address(&repr))?
                || self.memo.contains(address(&fields))?
            {
                return Ok(false);
            }
            let Ok(row) = fields.cast_exact::<PyDict>() else {
                return Ok(false);
            };
            if row.len() != 2 {
                return Ok(false);
            }
            for (key, seq) in row.iter() {
                if !key.is_exact_instance_of::<PyString>()
                    || !(key.eq("names")? || key.eq("units")?)
                    || self.memo.contains(address(&key))?
                    || !self.sequence(&seq)?
                {
                    return Ok(false);
                }
            }
        }
        Ok(true)
    }
}

// Same visit order as copy._deepcopy_dict. In CPython a mutable node is
// memoized before its children. The keep-alive list sees it after them.
#[pyfunction]
pub fn frame_info_copy<'py>(
    py: Python<'py>,
    info: &Bound<'py, PyDict>,
    memo: &Bound<'py, PyDict>,
    meta: &Bound<'py, PyType>,
    unit: &Bound<'py, PyType>,
    composite: &Bound<'py, PyType>,
) -> PyResult<Option<Bound<'py, PyDict>>> {
    let domain = Domain {
        memo,
        meta,
        unit,
        composite,
    };
    if !domain.admits(info)? {
        return Ok(None);
    }
    let result = PyDict::new(py);
    memo.set_item(address(info), &result)?;
    let previous = memo.get_item(address(memo))?;
    let keep = match &previous {
        Some(k) => k.cast_exact::<PyList>()?.clone(),
        None => PyList::empty(py),
    };
    let mut registered = previous.is_some();
    let mut retain = |obj: &Bound<'py, PyAny>| -> PyResult<()> {
        if !registered {
            memo.set_item(address(memo), &keep)?;
            registered = true;
        }
        keep.append(obj)
    };
    for (repr, fields) in info.iter() {
        if let Some(existing) = memo.get_item(address(&fields))? {
            result.set_item(&repr, existing)?;
            continue;
        }
        let source = fields.cast_exact::<PyDict>()?;
        let row = PyDict::new(py);
        memo.set_item(address(source), &row)?;
        for (key, seq) in source.iter() {
            if let Ok(list) = seq.cast_exact::<PyList>() {
                if let Some(existing) = memo.get_item(address(list))? {
                    row.set_item(key, existing)?;
                } else {
                    let copied = PyList::empty(py);
                    memo.set_item(address(list), &copied)?;
                    for item in list.iter() {
                        copied.append(item)?;
                    }
                    retain(list)?;
                    row.set_item(key, copied)?;
                }
            } else {
                // Every tuple component is unchanged, so deepcopy returns
                // the original tuple and creates no memo entry.
                row.set_item(key, seq)?;
            }
        }
        retain(source)?;
        result.set_item(repr, row)?;
    }
    retain(info)?;
    Ok(Some(result))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn clone_shared_fields_and_defer_unsafe_memos() {
        Python::initialize();
        Python::attach(|py| -> PyResult<()> {
            let meta = py.get_type::<PyType>();
            let unit = py.get_type::<PyInt>();
            let row = PyDict::new(py);
            let names = PyList::new(py, ["x", "y"])?;
            row.set_item("names", &names)?;
            row.set_item("units", PyTuple::empty(py))?;
            let info = PyDict::new(py);
            info.set_item(&unit, &row)?;
            info.set_item(&meta, &row)?;
            let memo = PyDict::new(py);
            let result = frame_info_copy(py, &info, &memo, &meta, &unit, &unit)?.unwrap();
            let first = result.get_item(&unit)?.unwrap();
            assert!(!first.is(&row));
            assert!(first.is(result.get_item(&meta)?.unwrap()));
            assert!(!first.get_item("names")?.is(&names));
            let kept = memo.get_item(address(&memo))?.unwrap();
            assert_eq!(kept.len()?, 3);
            assert!(kept.get_item(0)?.is(&names));
            assert!(kept.get_item(1)?.is(&row));
            assert!(kept.get_item(2)?.is(&info));
            for id in [Some(address(&row)), Some(address(&names)), None] {
                let seeded = PyDict::new(py);
                seeded.set_item(id.unwrap_or_else(|| address(&seeded)), &names)?;
                assert!(frame_info_copy(py, &info, &seeded, &meta, &unit, &unit)?.is_none());
                assert_eq!(seeded.len(), 1);
            }
            Ok(())
        })
        .unwrap();
    }
}
