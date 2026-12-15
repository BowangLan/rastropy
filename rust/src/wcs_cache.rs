//! Scope-local reuse of exact WCSLIB results. Keys and values own all bytes.
use numpy::{PyArray2, PyArrayMethods, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use std::collections::VecDeque;
use std::mem::size_of;

struct Entry {
    model: Box<[u8]>,
    offset: bool,
    input: Box<[f64]>,
    output: Box<[f64]>,
}

fn charge(key_len: usize, n: usize) -> usize {
    key_len + 2 * n * size_of::<f64>()
}

fn matrix<'a>(a: &'a PyReadonlyArray2<'_, f64>) -> PyResult<&'a [f64]> {
    if !a.is_c_contiguous() || a.data().align_offset(std::mem::align_of::<f64>()) != 0 {
        return Err(PyValueError::new_err("expected aligned contiguous doubles"));
    }
    if a.shape()[1] != 2 || !(1..=16_777_216).contains(&a.shape()[0]) {
        return Err(PyValueError::new_err("expected an N by 2 transform"));
    }
    Ok(a.as_slice()?)
}

fn reusable(v: &[f64], offset: bool) -> bool {
    // Astropy's origin-zero p2s adds one and later subtracts one *in place*.
    // A skipped call must leave precisely the bits that this would produce.
    v.iter()
        .all(|&x| x.is_finite() && (!offset || ((x + 1.0) - 1.0).to_bits() == x.to_bits()))
}

impl Entry {
    fn matches(&self, key: &[u8], offset: bool, input: &[f64]) -> bool {
        self.input.len() == input.len()
            && self.offset == offset
            && self.model.as_ref() == key
            && self
                .input
                .iter()
                .zip(input)
                .all(|(x, y)| x.to_bits() == y.to_bits())
    }
}

#[pyclass(module = "rastropy._native")]
pub struct WcsGridCache {
    entries: VecDeque<Entry>,
    max_bytes: usize,
    max_entries: usize,
    used: usize,
    evicted: usize,
}

impl WcsGridCache {
    fn fits(&self, key: &[u8], input: &[f64]) -> bool {
        (1..=65536).contains(&key.len()) && charge(key.len(), input.len()) <= self.max_bytes
    }

    fn find(&mut self, key: &[u8], offset: bool, input: &[f64]) -> Option<&[f64]> {
        let pos = self
            .entries
            .iter()
            .position(|e| e.matches(key, offset, input))?;
        if pos != 0 {
            let e = self.entries.remove(pos)?;
            self.entries.push_front(e);
        }
        Some(&self.entries[0].output)
    }

    fn insert(&mut self, key: &[u8], offset: bool, input: &[f64], output: &[f64]) -> bool {
        if input.len() != output.len()
            || !self.fits(key, input)
            || !reusable(input, offset)
            || !reusable(output, false)
            || self.find(key, offset, input).is_some()
        {
            return false;
        }
        let bytes = charge(key.len(), input.len());
        while self.used + bytes > self.max_bytes || self.entries.len() >= self.max_entries {
            let e = self.entries.pop_back().expect("a single entry fits");
            self.used -= charge(e.model.len(), e.input.len());
            self.evicted += 1;
        }
        self.entries.push_front(Entry {
            model: key.into(),
            offset,
            input: input.into(),
            output: output.into(),
        });
        self.used += bytes;
        true
    }
}

type Lookup<'py> = (bool, Option<Bound<'py, PyArray2<f64>>>);

#[pymethods]
impl WcsGridCache {
    #[new]
    fn new(max_bytes: usize, max_entries: usize) -> PyResult<Self> {
        if max_bytes > 1 << 30 || !(1..=256).contains(&max_entries) {
            return Err(PyValueError::new_err("invalid WCS cache limits"));
        }
        Ok(Self {
            entries: VecDeque::new(),
            max_bytes,
            max_entries,
            used: 0,
            evicted: 0,
        })
    }

    fn lookup<'py>(
        &mut self,
        py: Python<'py>,
        key: &[u8],
        offset: bool,
        x: PyReadonlyArray2<'py, f64>,
    ) -> PyResult<Lookup<'py>> {
        let input = matrix(&x)?;
        if !self.fits(key, input) {
            return Ok((false, None));
        }
        if let Some(values) = self.find(key, offset, input) {
            let out = PyArray2::zeros(py, [input.len() / 2, 2], false);
            out.readwrite().as_slice_mut()?.copy_from_slice(values);
            Ok((true, Some(out)))
        } else {
            Ok((reusable(input, offset), None))
        }
    }

    fn store(
        &mut self,
        key: &[u8],
        offset: bool,
        x: PyReadonlyArray2<'_, f64>,
        result: PyReadonlyArray2<'_, f64>,
    ) -> PyResult<bool> {
        Ok(self.insert(key, offset, matrix(&x)?, matrix(&result)?))
    }

    fn stats(&self) -> (usize, usize, usize) {
        (self.entries.len(), self.used, self.evicted)
    }

    fn clear(&mut self) {
        self.entries.clear();
        self.used = 0;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn origin_zero_side_effect() {
        for x in [-0.0, 0.1, 1e-16, f64::from_bits(1)] {
            assert!(reusable(&[x], false));
            assert!(!reusable(&[x], true));
        }
        assert!(reusable(&[-1.0, 0.0, 2.5, 1e5], true));
    }

    #[test]
    fn keys_and_lru() {
        let mut c = WcsGridCache::new(66, 2).unwrap();
        let mut v = [-0.0, 2.0];
        assert!(c.insert(b"a", false, &v, &v));
        v[0] = 0.0;
        assert!(c.find(b"a", false, &v).is_none());
        assert!(c.insert(b"a", false, &v, &v));
        assert!(!c.insert(b"a", false, &v, &[5.0, 6.0]));
        v[0] = -0.0;
        assert_eq!(
            c.find(b"a", false, &v).unwrap()[0].to_bits(),
            (-0.0f64).to_bits()
        );
        assert!(c.insert(b"b", false, &v, &v));
        assert!(c.find(b"a", false, &v).is_some());
        assert!(c.find(b"a", true, &v).is_none());
        assert_eq!(c.stats(), (2, 66, 1));
        assert!(!c.insert(b"z", false, &v, &[1.0, f64::NAN]));
        assert!(!c.insert(b"z", false, &v, &[1.0]));
        assert!(!c.insert(b"abc", false, &[0.0; 4], &[2.0; 4]));
        assert!(c.insert(b"xy", false, &v, &v));
        assert_eq!(c.stats(), (1, 34, 3));
        c.clear();
        assert_eq!(c.stats(), (0, 0, 3));
    }
}
