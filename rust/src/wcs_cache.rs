//! Scope-local reuse of exact WCSLIB results. Keys and values own all bytes.
use numpy::{
    PyArray1, PyArray2, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods,
};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use std::collections::VecDeque;
use std::mem::size_of;

struct Entry {
    model: Box<[u8]>,
    columns: bool,
    grid: Option<[usize; 2]>,
    offset: bool,
    input: Box<[f64]>,
    output: Box<[f64]>,
}

fn charge(key_len: usize, n: usize) -> usize {
    key_len + 2 * n * size_of::<f64>()
}

pub(crate) fn matrix<'a>(a: &'a PyReadonlyArray2<'_, f64>) -> PyResult<&'a [f64]> {
    if !a.is_c_contiguous() || a.data().align_offset(std::mem::align_of::<f64>()) != 0 {
        return Err(PyValueError::new_err("expected aligned contiguous doubles"));
    }
    if a.shape()[1] != 2 || !(1..=16_777_216).contains(&a.shape()[0]) {
        return Err(PyValueError::new_err("expected an N by 2 transform"));
    }
    Ok(a.as_slice()?)
}

pub(crate) fn column<'a>(a: &'a PyReadonlyArray1<'_, f64>) -> PyResult<&'a [f64]> {
    if !a.is_c_contiguous() || a.data().align_offset(std::mem::align_of::<f64>()) != 0 {
        return Err(PyValueError::new_err("expected aligned contiguous doubles"));
    }
    if !(1..=16_777_216).contains(&a.len()) {
        return Err(PyValueError::new_err("invalid coordinate column length"));
    }
    Ok(a.as_slice()?)
}

// Reduce bitwise differences, including the sign of zero. No subtraction,
// tolerance or floating-point comparison of possibly signaling NaNs.
fn same(a: &[f64], b: &[f64]) -> bool {
    a.len() == b.len()
        && a.iter()
            .zip(b)
            .fold(0u64, |diff, (x, y)| diff | (x.to_bits() ^ y.to_bits()))
            == 0
}

// Recognize exactly the zero-based, C-flattened meshgrid in Reproject.
// A cache entry can originate with an arbitrary user-supplied pixel list.
// Never infer a grid from shape, endpoints, or a sample of its contents.
fn regular_grid(x: &[f64], y: &[f64]) -> Option<[usize; 2]> {
    if x.len() != y.len() || x.first()?.to_bits() != 0 || y[0].to_bits() != 0 {
        return None;
    }
    let width = y.iter().position(|v| v.to_bits() != 0)?;
    if width < 2 || x.len() % width != 0 {
        return None;
    }
    let mut diff = 0;
    for (j, (xs, ys)) in x.chunks_exact(width).zip(y.chunks_exact(width)).enumerate() {
        for (i, (&u, &v)) in xs.iter().zip(ys).enumerate() {
            diff |= (u.to_bits() ^ (i as f64).to_bits()) | (v.to_bits() ^ (j as f64).to_bits());
        }
    }
    (diff == 0).then_some([x.len() / width, width])
}

fn reusable(v: &[f64], offset: bool) -> bool {
    // Astropy's origin-zero p2s adds one and later subtracts one *in place*.
    // A skipped call must leave precisely the bits that this would produce.
    v.iter()
        .all(|&x| x.is_finite() && (!offset || ((x + 1.0) - 1.0).to_bits() == x.to_bits()))
}

impl Entry {
    fn matches(&self, key: &[u8], offset: bool, input: &[f64]) -> bool {
        !self.columns
            && self.input.len() == input.len()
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
        Some(self.promote(pos))
    }

    fn find_columns(&mut self, key: &[u8], x: &[f64], y: &[f64]) -> Option<&[f64]> {
        let pos = self.entries.iter().position(|e| {
            e.columns
                && e.input.len() == 2 * x.len()
                && e.model.as_ref() == key
                && same(&e.input[..x.len()], x)
                && same(&e.input[x.len()..], y)
        })?;
        Some(self.promote(pos))
    }

    fn promote(&mut self, pos: usize) -> &[f64] {
        if pos != 0 {
            let e = self
                .entries
                .remove(pos)
                .expect("position from the same queue");
            self.entries.push_front(e);
        }
        &self.entries[0].output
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
        self.reserve(charge(key.len(), input.len()));
        self.entries.push_front(Entry {
            model: key.into(),
            columns: false,
            grid: None,
            offset,
            input: input.into(),
            output: output.into(),
        });
        true
    }

    fn reserve(&mut self, bytes: usize) {
        while self.used + bytes > self.max_bytes || self.entries.len() >= self.max_entries {
            let e = self.entries.pop_back().expect("a single entry fits");
            self.used -= charge(e.model.len(), e.input.len());
            self.evicted += 1;
        }
        self.used += bytes;
    }

    fn fits_columns(&self, key: &[u8], x: &[f64], y: &[f64]) -> bool {
        x.len() == y.len()
            && (1..=65536).contains(&key.len())
            && charge(key.len(), 2 * x.len()) <= self.max_bytes
    }

    fn insert_columns(&mut self, key: &[u8], x: &[f64], y: &[f64], output: &[f64]) -> bool {
        if !self.fits_columns(key, x, y)
            || output.len() != 2 * x.len()
            || !reusable(x, false)
            || !reusable(y, false)
            || !reusable(output, false)
            || self.find_columns(key, x, y).is_some()
        {
            return false;
        }
        self.reserve(charge(key.len(), output.len()));
        self.entries.push_front(Entry {
            model: key.into(),
            columns: true,
            grid: regular_grid(x, y),
            offset: false,
            input: [x, y].concat().into_boxed_slice(),
            output: output.into(),
        });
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

    fn lookup_columns<'py>(
        &mut self,
        py: Python<'py>,
        key: &[u8],
        x: PyReadonlyArray1<'py, f64>,
        y: PyReadonlyArray1<'py, f64>,
    ) -> PyResult<Lookup<'py>> {
        let (x, y) = (column(&x)?, column(&y)?);
        if !self.fits_columns(key, x, y) {
            return Ok((false, None));
        }
        if let Some(values) = self.find_columns(key, x, y) {
            let out = PyArray2::zeros(py, [x.len(), 2], false);
            out.readwrite().as_slice_mut()?.copy_from_slice(values);
            Ok((true, Some(out)))
        } else {
            Ok((reusable(x, false) && reusable(y, false), None))
        }
    }

    fn store_columns(
        &mut self,
        key: &[u8],
        x: PyReadonlyArray1<'_, f64>,
        y: PyReadonlyArray1<'_, f64>,
        result: PyReadonlyArray2<'_, f64>,
    ) -> PyResult<bool> {
        Ok(self.insert_columns(key, column(&x)?, column(&y)?, matrix(&result)?))
    }

    /// Use the saved coordinates in place. No detector image or result is retained.
    fn sample_grid<'py>(
        &mut self,
        py: Python<'py>,
        key: &[u8],
        shape: [usize; 2],
        image: &Bound<'py, PyArray2<u8>>,
        options: [bool; 3],
    ) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
        let Some(pos) = self
            .entries
            .iter()
            .position(|e| e.grid == Some(shape) && e.model.as_ref() == key)
        else {
            return Ok(None);
        };
        let [single, swapped, linear] = options;
        let xy = &self.entries[pos].output;
        let result = crate::wcs_sample::render::<true>(py, image, xy, single, swapped, linear)?;
        if result.is_some() {
            self.promote(pos);
        }
        Ok(result)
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
    fn only_exact_row_major_grids_are_reusable() {
        for (rows, cols) in [(2, 2), (3, 7), (67, 83)] {
            let mut x: Vec<_> = (0..rows * cols).map(|i| (i % cols) as f64).collect();
            let mut y: Vec<_> = (0..rows * cols).map(|i| (i / cols) as f64).collect();
            assert_eq!(regular_grid(&x, &y), Some([rows, cols]));
            assert_eq!(regular_grid(&y, &x), None);
            for i in 0..x.len() {
                x[i] = f64::from_bits(x[i].to_bits() ^ 1);
                assert_eq!(regular_grid(&x, &y), None);
                x[i] = (i % cols) as f64;
                y[i] = -y[i];
                assert_eq!(regular_grid(&x, &y), None);
                y[i] = -y[i];
            }
        }
    }

    #[test]
    fn coordinate_columns_are_exact_owned_and_distinct_from_matrix_calls() {
        let mut c = WcsGridCache::new(130, 2).unwrap();
        let mut x = [0., -0.];
        let y = [2., 3.];
        let mut out = [5., 6., 7., 8.];
        assert!(!c.insert_columns(b"k", &x, &y[..1], &out));
        assert!(!c.insert_columns(b"k", &x, &y, &out[..3]));
        assert!(!c.insert_columns(b"k", &x, &y, &[f64::NAN; 4]));
        assert!(c.insert_columns(b"k", &x, &y, &out));
        assert!(!c.insert_columns(b"k", &x, &y, &out));
        assert!(c.find(b"k", false, &[0., -0., 2., 3.]).is_none());
        assert!(c.find_columns(b"k", &y, &x).is_none());
        out[0] = 1.;
        x[1] = 0.;
        assert!(c.find_columns(b"k", &x, &y).is_none());
        x[1] = -0.;
        assert_eq!(c.find_columns(b"k", &x, &y).unwrap()[0], 5.);
        assert!(c.insert(b"k", false, &out, &out));
        assert_eq!(c.stats(), (2, 130, 0));
        assert!(c.insert_columns(b"q", &x, &y, &out));
        assert_eq!(c.stats(), (2, 130, 1));
        assert!(c.find_columns(b"k", &x, &y).is_none());
        assert!(!same(&x, &x[..1]));
    }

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
