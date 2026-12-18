//! Private, per-argument deepcopy for plain celestial region graphs.
//! Validate the whole graph before invoking any Python copy operation.
//! Nodes are numbered by identity in postorder, never by equality.

use numpy::{PyUntypedArray, PyUntypedArrayMethods};
use pyo3::prelude::*;
use pyo3::types::{PyBool, PyDict, PyFloat, PyInt, PyList, PySet, PyString, PyTuple, PyType};
use std::collections::HashMap;

const VISITING: usize = usize::MAX;
const MAX_NODES: usize = 8192;
const MAX_DEPTH: usize = 128;

type Obj<'py> = Bound<'py, PyAny>;

enum Value<'py> {
    Atom(Obj<'py>),
    Node(usize),
}

impl<'py> Value<'py> {
    fn get<'a>(&'a self, copies: &'a [Obj<'py>]) -> &'a Obj<'py> {
        match self {
            Value::Atom(obj) => obj,
            Value::Node(i) => &copies[*i],
        }
    }
}

enum Op<'py> {
    Plain(Obj<'py>, usize),
    Array(Obj<'py>),
    Mapping(Obj<'py>, Vec<(Obj<'py>, Value<'py>)>),
    List(Vec<Value<'py>>),
    EmptySet,
}

struct Plan<'a, 'py> {
    // Exact, reviewed types and functions supplied by the Python admission check.
    plain: &'a Bound<'py, PyTuple>,
    angles: &'a Bound<'py, PyTuple>,
    units: &'a Bound<'py, PyTuple>,
    meta: &'a Bound<'py, PyTuple>,
    default: &'a Obj<'py>,
    operators: &'a Bound<'py, PyTuple>,
    abc: &'a Obj<'py>,
    map_arrays: Option<&'a Bound<'py, PyTuple>>,
    seen: HashMap<usize, usize>,
    ops: Vec<Op<'py>>,
}

fn member(value: &Obj<'_>, choices: &Bound<'_, PyTuple>) -> bool {
    choices.iter().any(|c| value.is(&c))
}

fn state<'py>(o: &Obj<'py>) -> PyResult<Bound<'py, PyDict>> {
    Ok(o.getattr(pyo3::intern!(o.py(), "__dict__"))?
        .cast_into_exact::<PyDict>()?)
}

impl<'py> Plan<'_, 'py> {
    // Only tuples whose children are atomic are returned by identity.
    fn atom(&self, x: &Obj<'py>) -> PyResult<bool> {
        if x.is_none()
            || x.is_exact_instance_of::<PyString>()
            || x.is_exact_instance_of::<PyBool>()
            || x.is_exact_instance_of::<PyInt>()
            || x.is_exact_instance_of::<PyFloat>()
        {
            return Ok(true);
        }
        let t = x.get_type();
        if t.is(self.abc) || x.is_exact_instance_of::<PyType>() {
            return Ok(true);
        }
        if member(&t, self.units) {
            return Ok(!state(x)?.contains("__deepcopy__")?);
        }
        Ok(member(x, self.operators))
    }

    fn constant(&self, x: &Obj<'py>) -> PyResult<bool> {
        if let Ok(tuple) = x.cast_exact::<PyTuple>() {
            if tuple.len() > 16 {
                return Ok(false);
            }
            for item in tuple.iter() {
                if !self.atom(&item)? {
                    return Ok(false);
                }
            }
            return Ok(true);
        }
        self.atom(x)
    }

    fn visit(&mut self, x: Obj<'py>, depth: usize) -> PyResult<Option<Value<'py>>> {
        if depth > MAX_DEPTH {
            return Ok(None);
        }
        if self.constant(&x)? {
            return Ok(Some(Value::Atom(x)));
        }
        let key = x.as_ptr() as usize;
        if let Some(&idx) = self.seen.get(&key) {
            return Ok((idx != VISITING).then_some(Value::Node(idx)));
        }
        if self.seen.len() >= MAX_NODES {
            return Ok(None);
        }
        self.seen.insert(key, VISITING);
        let t = x.get_type().into_any();
        let op = if let Ok(items) = x.cast_exact::<PyList>() {
            if items.len() > 64 {
                return Ok(None);
            }
            let mut values = Vec::with_capacity(items.len());
            for item in items.iter() {
                let Some(v) = self.visit(item, depth + 1)? else {
                    return Ok(None);
                };
                values.push(v);
            }
            Op::List(values)
        } else if let Ok(set) = x.cast_exact::<PySet>() {
            if !set.is_empty() {
                return Ok(None);
            }
            Op::EmptySet
        } else if x.is_exact_instance_of::<PyDict>() || t.is(self.default) || member(&t, self.meta)
        {
            if t.is(self.default) {
                if !x
                    .getattr("default_factory")?
                    .is(x.py().get_type::<PyDict>())
                {
                    return Ok(None);
                }
            } else if !x.is_exact_instance_of::<PyDict>() && !state(&x)?.is_empty() {
                return Ok(None);
            }
            let items = x.cast::<PyDict>()?;
            if items.len() > 64 {
                return Ok(None);
            }
            let mut fields = Vec::with_capacity(items.len());
            for (k, v) in items.iter() {
                if !self.constant(&k)? {
                    return Ok(None);
                }
                let Some(item) = self.visit(v, depth + 1)? else {
                    return Ok(None);
                };
                fields.push((k, item));
            }
            Op::Mapping(t, fields)
        } else if member(&t, self.plain) {
            let attrs = state(&x)?;
            for (k, _) in attrs.iter() {
                let Ok(name) = k.cast_exact::<PyString>() else {
                    return Ok(None);
                };
                if name.to_string_lossy().starts_with("__") {
                    return Ok(None);
                }
            }
            let Some(Value::Node(i)) = self.visit(attrs.into_any(), depth + 1)? else {
                return Ok(None);
            };
            Op::Plain(t, i)
        } else if self.map_arrays.is_some_and(|types| member(&t, types)) {
            // Rank zero or one makes ndarray.copy() and deepcopy's order=K
            // equivalent. Neither can recurse into a numeric element. All
            // reads (including strided/unaligned inputs) stay in NumPy.
            let array = x.cast::<PyUntypedArray>()?;
            if array.ndim() > 1
                || array.len() > MAX_NODES
                || !(array.dtype().is(numpy::dtype::<f64>(x.py()))
                    || array.dtype().is(numpy::dtype::<f32>(x.py())))
            {
                return Ok(None);
            }
            if !x.is_exact_instance_of::<PyUntypedArray>() {
                let attrs = state(&x)?;
                if attrs.len() != 1
                    || !attrs.iter().all(|(k, v)| {
                        k.cast_exact::<PyString>()
                            .is_ok_and(|key| key.to_string_lossy() == "_unit")
                            && member(&v.get_type(), self.units)
                    })
                {
                    return Ok(None);
                }
            }
            Op::Array(x)
        } else if member(&t, self.angles) {
            // Quantity.__deepcopy__ calls self.copy(). Astropy retains the unit
            // and longitude wrap angle through its normal array finalizer.
            let attrs = state(&x)?;
            if !attrs.contains("_unit")? || x.getattr("ndim")?.extract::<usize>()? != 0 {
                return Ok(None);
            }
            for (k, v) in attrs.iter() {
                if !k.is_exact_instance_of::<PyString>() {
                    return Ok(None);
                }
                if k.eq("_unit")? {
                    if !member(&v.get_type(), self.units) {
                        return Ok(None);
                    }
                } else if !k.eq("_wrap_angle")? || !member(&v.get_type(), self.angles) {
                    return Ok(None);
                }
            }
            Op::Array(x)
        } else {
            return Ok(None);
        };
        let idx = self.ops.len();
        self.ops.push(op);
        self.seen.insert(key, idx);
        Ok(Some(Value::Node(idx)))
    }

    fn execute(&self, py: Python<'py>, new: &Obj<'py>) -> PyResult<Option<Obj<'py>>> {
        let mut copies: Vec<Obj<'py>> = Vec::with_capacity(self.ops.len());
        for op in &self.ops {
            let value = match op {
                Op::Array(src) => src.call_method0(pyo3::intern!(py, "copy"))?,
                Op::EmptySet => PySet::empty(py)?.into_any(),
                Op::Plain(cls, i) => {
                    let out = new.call1((cls,))?;
                    state(&out)?.update(copies[*i].cast()?)?;
                    out
                }
                Op::Mapping(cls, fields) => {
                    let out = if cls.is(py.get_type::<PyDict>()) {
                        PyDict::new(py).into_any()
                    } else if cls.is(self.default) {
                        cls.call1((py.get_type::<PyDict>(),))?
                    } else {
                        py.get_type::<PyDict>().call_method1("__new__", (cls,))?
                    };
                    for (k, v) in fields {
                        out.set_item(k, v.get(&copies))?;
                    }
                    out
                }
                Op::List(items) => {
                    PyList::new(py, items.iter().map(|item| item.get(&copies)))?.into_any()
                }
            };
            copies.push(value);
        }
        if self.map_arrays.is_some() {
            // The owning geometry keeps every source alive. Continue with
            // Python's deepcopy in this memo so aliases across the prefix
            // and the ordinary WCS copy resolve to the very same objects.
            let memo = PyDict::new(py);
            for (&source, &i) in &self.seen {
                memo.set_item(source, &copies[i])?;
            }
            return Ok(Some(memo.into_any()));
        }
        Ok(copies.pop())
    }
}

type Kinds<'py> = (
    Bound<'py, PyTuple>,
    Bound<'py, PyTuple>,
    Bound<'py, PyTuple>,
    Bound<'py, PyTuple>,
    Obj<'py>,
    Bound<'py, PyTuple>,
    Obj<'py>,
    Obj<'py>,
);

#[pyfunction]
#[pyo3(signature = (root, kinds, *, map_arrays=None))]
pub fn region_copy<'py>(
    py: Python<'py>,
    root: Obj<'py>,
    kinds: &Bound<'py, PyTuple>,
    map_arrays: Option<&Bound<'py, PyTuple>>,
) -> PyResult<Option<Obj<'py>>> {
    let (plain, angles, units, meta, default, operators, abc, new): Kinds<'py> = kinds.extract()?;
    let mut plan = Plan {
        plain: &plain,
        angles: &angles,
        units: &units,
        meta: &meta,
        default: &default,
        operators: &operators,
        abc: &abc,
        map_arrays,
        seen: HashMap::new(),
        ops: Vec::new(),
    };
    if map_arrays.is_some() {
        let parts = root.cast_exact::<PyTuple>()?;
        if parts.len() != 3 {
            return Ok(None);
        }
        for part in parts.iter() {
            if plan.visit(part, 0)?.is_none() {
                return Ok(None);
            }
        }
    } else if !member(&root.get_type(), &plain) || plan.visit(root, 0)?.is_none() {
        return Ok(None);
    }
    plan.execute(py, &new)
}
