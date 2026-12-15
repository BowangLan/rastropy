//! Bind a composition search to the exact ordered SI or CGS module contents.
//! Unit equality can accept different scales. Never use equality, hashing or
//! conversions on the Python objects in a module to establish this invariant.
use pyo3::prelude::*;
use pyo3::types::PyDict;

#[pyclass(frozen, module = "rastropy._native")]
pub(crate) struct UnitNamespace {
    // Strong references prevent address reuse if a binding disappears.
    bindings: Vec<(Py<PyAny>, Py<PyAny>)>,
}

#[pymethods]
impl UnitNamespace {
    #[new]
    fn new(namespace: &Bound<'_, PyDict>) -> Self {
        let bindings = pyo3::sync::with_critical_section(namespace, || {
            namespace
                .iter()
                .map(|(key, value)| (key.unbind(), value.unbind()))
                .collect()
        });
        Self { bindings }
    }

    fn matches(&self, namespace: &Bound<'_, PyDict>) -> bool {
        pyo3::sync::with_critical_section(namespace, || {
            self.bindings.len() == namespace.len()
                && self
                    .bindings
                    .iter()
                    .zip(namespace.iter())
                    .all(|((k, v), (key, value))| {
                        k.as_ptr() == key.as_ptr() && v.as_ptr() == value.as_ptr()
                    })
        })
    }
}
