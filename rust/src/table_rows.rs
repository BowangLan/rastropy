//! Prepare columns for Astropy's own Table initializer. No Python callbacks
//! on row values, no borrowed pointers surviving a call, and no GIL release.
use numpy::{dtype, PyArray1, PyArrayDescrMethods};
use pyo3::{
    prelude::*,
    types::{PyBool, PyDict, PyFloat, PyInt, PyList, PyString, PyTuple, PyType},
};

const MAX_ROWS: usize = 4_000_000;
const MAX_CELLS: usize = 32_000_000;
const MAX_COLS: usize = 128;

enum Sequence<'py> {
    List(Bound<'py, PyList>),
    Tuple(Bound<'py, PyTuple>),
}

impl<'py> Sequence<'py> {
    fn new(obj: &Bound<'py, PyAny>) -> Option<Self> {
        if let Ok(list) = obj.cast_exact::<PyList>() {
            Some(Self::List(list.clone()))
        } else {
            obj.cast_exact::<PyTuple>().ok().cloned().map(Self::Tuple)
        }
    }
    fn len(&self) -> usize {
        match self {
            Self::List(v) => v.len(),
            Self::Tuple(v) => v.len(),
        }
    }
    fn get(&self, i: usize) -> PyResult<Bound<'py, PyAny>> {
        match self {
            Self::List(v) => v.get_item(i),
            Self::Tuple(v) => v.get_item(i),
        }
    }
}

fn allowed(n: usize, m: usize) -> bool {
    (1..=MAX_COLS).contains(&m) && (1..=MAX_ROWS).contains(&n) && n <= MAX_CELLS / m
}

/// Row is a Python object with an integer index into its original table.
/// Do not coerce arbitrary objects with __index__ or ask the table for len().
#[pyfunction]
pub fn table_row_indices<'py>(
    py: Python<'py>,
    rows: &Bound<'py, PyAny>,
    cls: &Bound<'py, PyType>,
    source: &Bound<'py, PyAny>,
    size: usize,
) -> PyResult<Option<Bound<'py, PyArray1<usize>>>> {
    let Some(seq) = Sequence::new(rows) else {
        return Ok(None);
    };
    let n = seq.len();
    if !allowed(n, 1) {
        return Ok(None);
    }
    let parent = pyo3::intern!(py, "_table");
    let index = pyo3::intern!(py, "_index");
    let attrs = pyo3::intern!(py, "__dict__");
    let mut result = Vec::with_capacity(n);
    for i in 0..n {
        let item = seq.get(i)?;
        if !item.get_type().is(cls) {
            return Ok(None);
        }
        // A per-instance keys override would change dict.update(row). Do
        // not perform a lookup against any caller-defined dictionary key.
        let state = item.getattr(attrs)?;
        let Ok(dict) = state.cast_exact::<PyDict>() else {
            return Ok(None);
        };
        if dict.len() != 2 {
            return Ok(None);
        }
        let mut number = None;
        for (key, value) in dict.iter() {
            if key.is(index) {
                number = Some(value);
            } else if !key.is(parent) || !value.is(source) {
                return Ok(None);
            }
        }
        let Some(val) = number else { return Ok(None) };
        if !val.is_exact_instance_of::<PyInt>() {
            return Ok(None);
        }
        let Ok(k) = val.extract::<usize>() else {
            return Ok(None);
        };
        if k >= size {
            return Ok(None);
        }
        result.push(k);
    }
    Ok(Some(PyArray1::from_vec(py, result)))
}

enum Field<'py> {
    Float(Vec<f64>),
    Int(Vec<i64>),
    Bool(Vec<bool>),
    Scalars(Bound<'py, PyType>, Bound<'py, PyList>),
}

impl<'py> Field<'py> {
    fn new(value: &Bound<'py, PyAny>, n: usize) -> Option<Self> {
        if value.is_exact_instance_of::<PyFloat>() {
            Some(Self::Float(Vec::with_capacity(n)))
        } else if value.is_exact_instance_of::<PyInt>() {
            Some(Self::Int(Vec::with_capacity(n)))
        } else if value.is_exact_instance_of::<PyBool>() {
            Some(Self::Bool(Vec::with_capacity(n)))
        } else {
            let py = value.py();
            let cls = value.get_type();
            if value.is_exact_instance_of::<PyString>()
                || [
                    dtype::<f64>(py),
                    dtype::<f32>(py),
                    dtype::<i64>(py),
                    dtype::<i32>(py),
                    dtype::<i16>(py),
                    dtype::<i8>(py),
                    dtype::<u64>(py),
                    dtype::<u32>(py),
                    dtype::<u16>(py),
                    dtype::<u8>(py),
                    dtype::<bool>(py),
                ]
                .iter()
                .any(|d| cls.is(d.typeobj()))
            {
                Some(Self::Scalars(cls, PyList::empty(py)))
            } else {
                None
            }
        }
    }

    fn append(&mut self, value: &Bound<'py, PyAny>) -> PyResult<bool> {
        match self {
            Self::Float(v) if value.is_exact_instance_of::<PyFloat>() => v.push(value.extract()?),
            Self::Int(v) if value.is_exact_instance_of::<PyInt>() => {
                let Ok(x) = value.extract() else {
                    return Ok(false);
                };
                v.push(x);
            }
            Self::Bool(v) if value.is_exact_instance_of::<PyBool>() => v.push(value.extract()?),
            Self::Scalars(cls, v) if value.get_type().is(&*cls) => v.append(value)?,
            _ => return Ok(false),
        }
        Ok(true)
    }

    fn finish(self, py: Python<'py>) -> Bound<'py, PyAny> {
        // from_slice returns NumPy-owned storage, as np.array(list) does.
        match self {
            Self::Float(v) => PyArray1::from_slice(py, &v).into_any(),
            Self::Int(v) => PyArray1::from_slice(py, &v).into_any(),
            Self::Bool(v) => PyArray1::from_slice(py, &v).into_any(),
            // Keep NumPy's string-width and NumPy scalar dtype inference.
            Self::Scalars(_, v) => v.into_any(),
        }
    }
}

type Columns<'py> = (Vec<Bound<'py, PyString>>, Vec<Bound<'py, PyAny>>);

/// The key order of every dictionary is checked before accepting. Iterating
/// entries avoids calling a foreign key's hash/equality method before decline.
#[pyfunction]
pub fn table_row_columns<'py>(
    py: Python<'py>,
    rows: &Bound<'py, PyAny>,
    positional: bool,
) -> PyResult<Option<Columns<'py>>> {
    let Some(seq) = Sequence::new(rows) else {
        return Ok(None);
    };
    let n = seq.len();
    if !allowed(n, 1) {
        return Ok(None);
    }
    let first = seq.get(0)?;
    let mut keys = Vec::new();
    let mut cols = Vec::new();
    if let Ok(row) = first.cast_exact::<PyDict>() {
        if !allowed(n, row.len()) {
            return Ok(None);
        }
        for (k, v) in row.iter() {
            let Ok(k) = k.cast_into_exact::<PyString>() else {
                return Ok(None);
            };
            let Some(col) = Field::new(&v, n) else {
                return Ok(None);
            };
            keys.push(k);
            cols.push(col);
        }
        for i in 0..n {
            let item = seq.get(i)?;
            let Ok(row) = item.cast_exact::<PyDict>() else {
                return Ok(None);
            };
            if row.len() != cols.len() {
                return Ok(None);
            }
            for (j, (k, v)) in row.iter().enumerate() {
                if !k.is_exact_instance_of::<PyString>()
                    || !(keys[j].is(&k) || keys[j].as_any().eq(&k)?)
                    || !cols[j].append(&v)?
                {
                    return Ok(None);
                }
            }
        }
    } else if positional {
        let Some(row) = Sequence::new(&first) else {
            return Ok(None);
        };
        if !allowed(n, row.len()) {
            return Ok(None);
        }
        for j in 0..row.len() {
            let Some(col) = Field::new(&row.get(j)?, n) else {
                return Ok(None);
            };
            cols.push(col);
        }
        for i in 0..n {
            let Some(row) = Sequence::new(&seq.get(i)?) else {
                return Ok(None);
            };
            if row.len() != cols.len() {
                return Ok(None);
            }
            for (j, col) in cols.iter_mut().enumerate() {
                if !col.append(&row.get(j)?)? {
                    return Ok(None);
                }
            }
        }
    } else {
        return Ok(None);
    }
    Ok(Some((
        keys,
        cols.into_iter().map(|v| v.finish(py)).collect(),
    )))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn storage_bounds() {
        assert!(allowed(MAX_ROWS, 8));
        assert!(!allowed(MAX_ROWS, 9));
        assert!(allowed(1, MAX_COLS));
        assert!(!allowed(MAX_ROWS + 1, 1));
        assert!(!allowed(0, 1));
        assert!(!allowed(1, 0));
        assert!(!allowed(usize::MAX, usize::MAX));
    }
}
