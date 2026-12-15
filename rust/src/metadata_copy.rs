//! Container part of CPython deepcopy for Astropy metadata and object state.
//! Hold the GIL and use the caller's memo throughout. Python retains control
//! of leaf objects, including all descriptors, arrays and custom reductions.

use pyo3::prelude::*;
use pyo3::types::{PyBool, PyBytes, PyDict, PyFloat, PyInt, PyList, PyModule, PyString, PyTuple};

fn id(x: &Bound<'_, PyAny>) -> usize {
    x.as_ptr() as usize
}

struct Copier<'a, 'py> {
    memo: &'a Bound<'py, PyDict>,
    deepcopy: Bound<'py, PyAny>,
    keep: Bound<'py, PyAny>,
    nil: Bound<'py, PyAny>,
    // Only a new, private memo allows us to omit lookups for atoms.
    // An arbitrary Python callback can insert even an id(str) mapping.
    private: bool,
    atoms: [usize; 6],
}

impl<'py> Copier<'_, 'py> {
    #[inline]
    fn atomic(&self, item: &Bound<'py, PyAny>) -> bool {
        self.atoms.contains(&(item.get_type_ptr() as usize))
    }

    fn atomic_tuple(&self, source: &Bound<'py, PyTuple>) -> bool {
        // Borrowed elements of an immutable tuple need no reference count
        // changes. In a homogeneous sequence, compare one type per element.
        let items = source.as_slice();
        let Some(first) = items.first() else {
            return true;
        };
        let ty = first.get_type_ptr();
        self.atomic(first)
            && items[1..]
                .iter()
                .all(|v| v.get_type_ptr() == ty || self.atomic(v))
    }

    fn python(&mut self, item: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
        self.private = false;
        self.deepcopy.call1((item, self.memo))
    }

    fn visit(&mut self, x: &Bound<'py, PyAny>, depth: usize) -> PyResult<Bound<'py, PyAny>> {
        if self.private && self.atomic(x) {
            return Ok(x.clone());
        }
        if depth >= 24 {
            return self.python(x);
        }
        if let Some(prior) = self.memo.get_item(id(x))? {
            if !prior.is(&self.nil) {
                return Ok(prior);
            }
        }
        if self.atomic(x) {
            return Ok(x.clone());
        }
        let py = x.py();
        let result = if let Ok(source) = x.cast_exact::<PyDict>() {
            let out = PyDict::new(py);
            self.memo.set_item(id(x), &out)?;
            // Python dict iterators raise on mutation. Don't hold a PyDict
            // Rust iterator across callbacks that could resize the source.
            for pair in source.call_method0("items")?.try_iter()? {
                let pair = pair?;
                let pair = pair.cast_exact::<PyTuple>()?;
                let key = pair.get_item(0)?;
                if !self.atomic(&key) {
                    self.private = false;
                }
                // Assignment evaluates the right hand side before the key.
                let v = self.visit(&pair.get_item(1)?, depth + 1)?;
                let k = self.visit(&key, depth + 1)?;
                out.set_item(k, v)?;
            }
            out.into_any()
        } else if let Ok(source) = x.cast_exact::<PyList>() {
            if self.private && source.iter().all(|v| self.atomic(&v)) {
                // An exact list with only atomic elements has no back edge.
                source.get_slice(0, source.len()).into_any()
            } else {
                let out = PyList::empty(py);
                self.memo.set_item(id(x), &out)?;
                for v in source.try_iter()? {
                    out.append(self.visit(&v?, depth + 1)?)?;
                }
                out.into_any()
            }
        } else if let Ok(source) = x.cast_exact::<PyTuple>() {
            if self.private && self.atomic_tuple(source) {
                return Ok(x.clone());
            }
            let mut items = Vec::with_capacity(source.len().min(1024));
            let mut changed = false;
            for v in source.iter() {
                let item = self.visit(&v, depth + 1)?;
                changed |= !item.is(&v);
                items.push(item);
            }
            // A tuple may have been reached through a recursive list.
            if let Some(prior) = self.memo.get_item(id(x))? {
                prior
            } else if changed {
                PyTuple::new(py, items)?.into_any()
            } else {
                return Ok(x.clone());
            }
        } else {
            return self.python(x);
        };
        if !result.is(x) {
            self.memo.set_item(id(x), &result)?;
            self.keep.call1((x, self.memo))?;
        }
        Ok(result)
    }
}

#[pyfunction]
pub fn metadata_copy<'py>(
    py: Python<'py>,
    data: &Bound<'py, PyDict>,
    memo: &Bound<'py, PyDict>,
    module: &Bound<'py, PyModule>,
) -> PyResult<Bound<'py, PyAny>> {
    let deepcopy = module.getattr("deepcopy")?;
    if !memo.is_exact_instance_of::<PyDict>() || !data.is_exact_instance_of::<PyDict>() {
        return deepcopy.call1((data, memo));
    }
    let mut copier = Copier {
        memo,
        nil: deepcopy.getattr("__defaults__")?.get_item(1)?,
        deepcopy,
        keep: module.getattr("_keep_alive")?,
        private: memo.is_empty(),
        atoms: [
            py.get_type::<PyString>().as_ptr() as usize,
            py.get_type::<PyInt>().as_ptr() as usize,
            py.get_type::<PyFloat>().as_ptr() as usize,
            py.get_type::<PyBool>().as_ptr() as usize,
            py.get_type::<PyBytes>().as_ptr() as usize,
            py.None().bind(py).get_type_ptr() as usize,
        ],
    };
    copier.visit(data.as_any(), 0)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn alias_cycle_and_seeded_atoms() {
        Python::initialize();
        Python::attach(|py| -> PyResult<()> {
            let copy = PyModule::import(py, "copy")?;
            let data = PyDict::new(py);
            let list = PyList::empty(py);
            let s = PyString::new(py, "entry");
            data.set_item("first", &list)?;
            data.set_item("second", &list)?;
            list.append(&s)?;
            list.append(&data)?;
            let memo = PyDict::new(py);
            memo.set_item(id(&s), 9)?;
            let out = metadata_copy(py, &data, &memo, &copy)?;
            let child = out.get_item("first")?;
            assert!(!child.is(&list));
            assert!(child.is(out.get_item("second")?));
            assert!(child.get_item(1)?.is(&out));
            assert_eq!(child.get_item(0)?.extract::<i32>()?, 9);
            assert_eq!(memo.get_item(id(&memo))?.unwrap().len()?, 2);
            Ok(())
        })
        .unwrap();
    }
}
