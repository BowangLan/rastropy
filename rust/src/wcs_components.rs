//! Copy a WCS component cache with CPython's alias and memo order. All work
//! stays private until the last edge has been checked. No retained cache.
use pyo3::prelude::*;
use pyo3::types::{PyBool, PyDict, PyFloat, PyInt, PyList, PyString, PyTuple, PyType};

type Obj<'py> = Bound<'py, PyAny>;

struct Walk<'a, 'py> {
    memo: &'a Bound<'py, PyDict>,
    added: Bound<'py, PyDict>,
    keep: Bound<'py, PyList>,
    pending: Vec<usize>,
    remaining: usize,
    frames: &'a Bound<'py, PyTuple>,
    units: &'a Bound<'py, PyTuple>,
    function: &'a Bound<'py, PyType>,
    meta: &'a Bound<'py, PyType>,
    new: &'a Obj<'py>,
    frame: Option<Obj<'py>>,
    epoch_kind: Option<Obj<'py>>,
    epoch: Option<Obj<'py>>,
    frame_state: Option<(Obj<'py>, Obj<'py>)>,
}

fn among(x: &Obj<'_>, options: &Bound<'_, PyTuple>) -> bool {
    options.iter().any(|v| v.is(x))
}

impl<'py> Walk<'_, 'py> {
    fn key(&self, x: &Obj<'py>) -> bool {
        x.is_exact_instance_of::<PyString>()
            || x.is_exact_instance_of::<PyType>()
            || x.get_type().is(self.meta)
    }

    fn copy(&mut self, x: &Obj<'py>) -> PyResult<Option<Obj<'py>>> {
        if self.remaining == 0 || self.pending.len() >= 20 {
            return Ok(None);
        }
        self.remaining -= 1;
        let id = x.as_ptr() as usize;
        if self.memo.contains(id)? {
            // In particular, respect caller substitutions for atomic objects.
            return Ok(None);
        }
        // One scalar FK5 equinox may be copied by Astropy. Reserve its
        // exact memo and keep-alive positions, but postpone Time.copy
        // until all later entries have passed. A second edge declines.
        if self.epoch_kind.as_ref().is_some_and(|t| x.get_type().is(t)) {
            if self.epoch.is_some() {
                return Ok(None);
            }
            self.epoch = Some(x.clone());
            self.added.set_item(id, x)?;
            self.keep.append(x)?;
            return Ok(Some(x.clone()));
        }
        if x.is_none()
            || x.is_exact_instance_of::<PyInt>()
            || x.is_exact_instance_of::<PyFloat>()
            || x.is_exact_instance_of::<PyBool>()
            || self.key(x)
            || x.get_type().is(self.function)
        {
            return Ok(Some(x.clone()));
        }
        if self.pending.contains(&id) {
            return Ok(None);
        }
        if let Some(previous) = self.added.get_item(id)? {
            return Ok(Some(previous));
        }
        let py = x.py();
        self.pending.push(id);
        let result = if let Ok(items) = x.cast_exact::<PyTuple>() {
            if items.len() > self.remaining {
                return Ok(None);
            }
            // Tuples only acquire a memo entry after all their children, and
            // only when at least one child changed identity.
            let mut changed = false;
            let mut children = Vec::with_capacity(items.len());
            for child in items.iter() {
                let Some(value) = self.copy(&child)? else {
                    return Ok(None);
                };
                changed |= !child.is(&value);
                children.push(value);
            }
            if !changed {
                self.pending.pop();
                return Ok(Some(x.clone()));
            }
            let out = PyTuple::new(py, children)?;
            self.added.set_item(id, &out)?;
            out.into_any()
        } else if let Ok(items) = x.cast_exact::<PyList>() {
            let out = PyList::empty(py);
            self.added.set_item(id, &out)?;
            for child in items.iter() {
                let Some(value) = self.copy(&child)? else {
                    return Ok(None);
                };
                out.append(value)?;
            }
            out.into_any()
        } else if let Ok(items) = x.cast_exact::<PyDict>() {
            let out = PyDict::new(py);
            self.added.set_item(id, &out)?;
            for (key, child) in items.iter() {
                // CPython copies the value before the key. Keys must be
                // unchanged atomic strings or class objects.
                if !self.key(&key) || self.memo.contains(key.as_ptr() as usize)? {
                    return Ok(None);
                }
                let Some(value) = self.copy(&child)? else {
                    return Ok(None);
                };
                out.set_item(key, value)?;
            }
            out.into_any()
        } else {
            let kind = x.get_type().into_any();
            if among(&kind, self.units) {
                let state = x.getattr(pyo3::intern!(py, "__dict__"))?;
                let Ok(attrs) = state.cast_exact::<PyDict>() else {
                    return Ok(None);
                };
                if attrs.len() > 64
                    || attrs
                        .iter()
                        .any(|(k, _)| !k.is_exact_instance_of::<PyString>())
                    || attrs.contains("__deepcopy__")?
                {
                    return Ok(None);
                }
                self.pending.pop();
                return Ok(Some(x.clone()));
            }
            if self.frame.is_some()
                || !among(&kind, self.frames)
                || self.memo.contains(kind.as_ptr() as usize)?
            {
                return Ok(None);
            }
            let state = x.getattr(pyo3::intern!(py, "__dict__"))?;
            let Ok(attrs) = state.cast_exact::<PyDict>() else {
                return Ok(None);
            };
            if attrs.len() > 16 {
                return Ok(None);
            }
            for (name, _) in attrs.iter() {
                let Ok(name) = name.cast_exact::<PyString>() else {
                    return Ok(None);
                };
                if !name.to_str().is_ok_and(|s| !s.starts_with("__")) {
                    return Ok(None);
                }
            }
            if !attrs.contains("representation_info")? {
                return Ok(None);
            }
            // For a plain, slotless frame, copy._reconstruct memoizes the
            // new object first, then updates its separate instance dict.
            let out = self.new.call1((&kind,))?;
            self.frame = Some(kind);
            self.added.set_item(id, &out)?;
            let Some(cloned) = self.copy(&state)? else {
                return Ok(None);
            };
            let target = out.getattr(pyo3::intern!(py, "__dict__"))?;
            target
                .cast_exact::<PyDict>()?
                .update(cloned.cast_exact::<PyDict>()?.as_mapping())?;
            if self.epoch_kind.is_some() {
                self.frame_state = Some((cloned, target));
            }
            out
        };
        self.pending.pop();
        self.keep.append(x)?;
        Ok(Some(result))
    }
}

#[pyfunction]
pub fn wcs_components_copy<'py>(
    py: Python<'py>,
    cache: &Bound<'py, PyTuple>,
    memo: &Bound<'py, PyDict>,
    kinds: &Bound<'py, PyTuple>,
) -> PyResult<Option<(Obj<'py>, Obj<'py>)>> {
    if !cache.is_exact_instance_of::<PyTuple>()
        || cache.len() != 2
        || !memo.is_exact_instance_of::<PyDict>()
        || memo.len() > 4096
        || memo.iter().any(|(k, _)| !k.is_exact_instance_of::<PyInt>())
        || !matches!(kinds.len(), 5 | 8)
    {
        return Ok(None);
    }
    // The Wcsprm copy has normally created the keep-alive list already.
    let Some(keep) = memo.get_item(memo.as_ptr() as usize)? else {
        return Ok(None);
    };
    let Ok(keep) = keep.cast_exact::<PyList>() else {
        return Ok(None);
    };
    let frames = kinds.get_item(0)?;
    let units = kinds.get_item(1)?;
    let function = kinds.get_item(2)?;
    let meta = kinds.get_item(3)?;
    let mut walk = Walk {
        memo,
        added: PyDict::new(py),
        keep: PyList::empty(py),
        pending: Vec::with_capacity(20),
        remaining: 2048,
        frames: frames.cast_exact::<PyTuple>()?,
        units: units.cast_exact::<PyTuple>()?,
        function: function.cast_exact::<PyType>()?,
        meta: meta.cast_exact::<PyType>()?,
        new: &kinds.get_item(4)?,
        frame: None,
        epoch_kind: if kinds.len() == 8 {
            Some(kinds.get_item(6)?)
        } else {
            None
        },
        epoch: None,
        frame_state: None,
    };
    let Some(result) = walk.copy(cache)? else {
        return Ok(None);
    };
    let Some(frame) = walk.frame else {
        return Ok(None);
    };
    if walk.added.contains(keep.as_ptr() as usize)? {
        return Ok(None);
    }
    if kinds.len() == 8 {
        let is_fk5 = frame.is(&kinds.get_item(5)?);
        if is_fk5 != walk.epoch.is_some() {
            return Ok(None);
        }
        if let Some(epoch) = walk.epoch {
            let Some((state, target)) = walk.frame_state else {
                return Ok(None);
            };
            // Only the direct _equinox attribute can own the deferred
            // reference. The reconstructed object and copied state dict
            // are distinct, as in CPython's _reconstruct.
            let attr = pyo3::intern!(py, "_equinox");
            if !state
                .cast_exact::<PyDict>()?
                .get_item(attr)?
                .is_some_and(|v| v.is(&epoch))
            {
                return Ok(None);
            }
            let copied = kinds.get_item(7)?.call1((&epoch,))?;
            if copied.is_none() {
                return Ok(None);
            }
            state.set_item(attr, &copied)?;
            target.set_item(attr, &copied)?;
            walk.added.set_item(epoch.as_ptr() as usize, copied)?;
        }
    }
    memo.update(walk.added.as_mapping())?;
    keep.call_method1(pyo3::intern!(py, "extend"), (walk.keep,))?;
    Ok(Some((result, frame)))
}
