//! Integer-only bounded relabeling for the genuine SortedArray row permutation.
use numpy::{IntoPyArray, PyArray1, PyArrayDescrMethods, PyArrayMethods, PyUntypedArrayMethods};
use pyo3::{
    exceptions::{PyMemoryError, PyValueError},
    prelude::*,
    types::{PyInt, PyList},
};
use std::collections::TryReserveError;

const MAX_ROWS: usize = 10_000_000;
const MAX_WORK_BYTES: usize = 128 * 1024 * 1024;
type Arrays<'py> = (Bound<'py, PyArray1<bool>>, Bound<'py, PyArray1<isize>>);
type Relabeled = (Vec<bool>, Vec<isize>);

fn work_bytes(n: usize, k: usize) -> Option<usize> {
    n.checked_mul(std::mem::size_of::<isize>())?
        .checked_add(n.checked_mul(std::mem::size_of::<bool>())?)?
        .checked_add(k.checked_mul(std::mem::size_of::<isize>())?)?
        .checked_add(n.checked_add(7)? / 8)
}

fn shape_supported(n: usize, k: usize) -> bool {
    n > 0
        && n <= MAX_ROWS
        && k > 0
        && k <= n
        && work_bytes(n, k).is_some_and(|bytes| bytes <= MAX_WORK_BYTES)
}

fn filled<T: Clone>(n: usize, value: T) -> Result<Vec<T>, TryReserveError> {
    let mut result = Vec::new();
    result.try_reserve_exact(n)?;
    result.resize(n, value);
    Ok(result)
}

fn mark(seen: &mut [u8], value: isize, n: usize) -> bool {
    if value < 0 || value as usize >= n {
        return false;
    }
    let value = value as usize;
    let mask = 1u8 << (value % 8);
    let slot = &mut seen[value / 8];
    if *slot & mask != 0 {
        return false;
    }
    *slot |= mask;
    true
}

fn relabel(labels: &[isize], gather: &[isize]) -> Result<Option<Relabeled>, TryReserveError> {
    let n = labels.len();
    if !shape_supported(n, gather.len()) {
        return Ok(None);
    }
    // Complete validation precedes inverse construction and every output slot.
    // The bitset is bounded scratch, not a replacement Python set/dictionary.
    let mut seen = filled(n.div_ceil(8), 0u8)?;
    if labels.iter().any(|&value| !mark(&mut seen, value, n)) {
        return Ok(None);
    }
    seen.fill(0);
    if gather.iter().any(|&value| !mark(&mut seen, value, n)) {
        return Ok(None);
    }
    let mut inverse = filled(n, -1isize)?;
    for (new_row, &old_row) in gather.iter().enumerate() {
        inverse[old_row as usize] = new_row as isize;
    }
    let mut keep = filled(n, false)?;
    let mut rows = Vec::new();
    rows.try_reserve_exact(gather.len())?;
    for (position, &old_row) in labels.iter().enumerate() {
        let new_row = inverse[old_row as usize];
        if new_row >= 0 {
            keep[position] = true;
            rows.push(new_row);
        }
    }
    debug_assert_eq!(rows.len(), gather.len());
    Ok(Some((keep, rows)))
}

fn array<'py>(value: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyArray1<isize>>> {
    if !value.is_exact_instance_of::<PyArray1<isize>>() {
        return Err(PyValueError::new_err(
            "index relabel requires exact ndarray buffers",
        ));
    }
    let value = value
        .cast::<PyArray1<isize>>()
        .map_err(|_| PyValueError::new_err("index relabel requires rank1 intp arrays"))?;
    if !value.dtype().getattr("metadata")?.is_none() {
        return Err(PyValueError::new_err(
            "index relabel dtype metadata is unsupported",
        ));
    }
    if value.dtype().is_native_byteorder() != Some(true)
        || !value.is_c_contiguous()
        || value.data().align_offset(std::mem::align_of::<isize>()) != 0
    {
        return Err(PyValueError::new_err(
            "index relabel arrays must be native aligned C buffers",
        ));
    }
    Ok(value.clone())
}

#[pyfunction]
pub fn index_dense_relabel<'py>(
    py: Python<'py>,
    labels: &Bound<'py, PyAny>,
    gather: &Bound<'py, PyAny>,
) -> PyResult<Option<Arrays<'py>>> {
    let labels = array(labels)?;
    let gather = array(gather)?;
    if !shape_supported(labels.shape()[0], gather.shape()[0]) {
        return Ok(None);
    }
    let labels = labels
        .try_readonly()
        .map_err(|_| PyValueError::new_err("conflicting row-label borrow"))?;
    let gather = gather
        .try_readonly()
        .map_err(|_| PyValueError::new_err("conflicting gather borrow"))?;
    // GIL remains held: borrowed Python buffers are never detached or copied.
    // No Python callbacks, floating-point arithmetic or source mutation occur.
    let result = relabel(labels.as_slice()?, gather.as_slice()?)
        .map_err(|_| PyMemoryError::new_err("bounded index relabel allocation failed"))?;
    Ok(result.map(|(keep, rows)| (keep.into_pyarray(py), rows.into_pyarray(py))))
}

// Astropy loc_indices returns a real list of NumPy intp scalars. Building
// one native vector preserves that public list and avoids converting it
// independently for each column. Never coerce a foreign __index__ method.
#[pyfunction]
pub fn table_list_positions<'py>(
    py: Python<'py>,
    item: &Bound<'py, PyAny>,
    n: usize,
) -> PyResult<Option<Bound<'py, PyArray1<isize>>>> {
    let Ok(positions) = item.cast_exact::<PyList>() else {
        return Ok(None);
    };
    if !(128..=4_000_000).contains(&positions.len()) || !(1..=MAX_ROWS).contains(&n) {
        return Ok(None);
    }
    let scalar = numpy::dtype::<isize>(py).typeobj();
    let mut values = Vec::new();
    values
        .try_reserve_exact(positions.len())
        .map_err(|_| PyMemoryError::new_err("position list allocation failed"))?;
    for entry in positions.iter() {
        if !entry.is_exact_instance_of::<PyInt>() && !entry.get_type().is(&scalar) {
            return Ok(None);
        }
        let Ok(value) = entry.extract::<isize>() else {
            return Ok(None);
        };
        if value < 0 || value as usize >= n {
            return Ok(None);
        }
        values.push(value);
    }
    Ok(Some(values.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn maintains_existing_key_order_and_gather_inverse() {
        let (keep, rows) = relabel(&[4, 1, 3, 0, 2], &[2, 4, 0]).unwrap().unwrap();
        assert_eq!(keep, [true, false, false, true, true]);
        assert_eq!(rows, [1, 2, 0]);
    }

    #[test]
    fn all_ordered_reversed_and_singleton() {
        assert_eq!(
            relabel(&[2, 0, 1], &[2, 0, 1]).unwrap(),
            Some((vec![true; 3], vec![0, 1, 2]))
        );
        assert_eq!(relabel(&[0], &[0]).unwrap(), Some((vec![true], vec![0])));
        assert_eq!(
            relabel(&[2, 0, 1], &[1]).unwrap(),
            Some((vec![false, false, true], vec![0]))
        );
    }

    #[test]
    fn rejects_before_output_duplicate_gathers_and_nonpermutation_labels() {
        for (labels, gather) in [
            (vec![0, 1], vec![]),
            (vec![], vec![0]),
            (vec![0, 1], vec![0, 0]),
            (vec![0, 1], vec![-1]),
            (vec![0, 1], vec![2]),
            (vec![0, 0], vec![0]),
            (vec![0, 2], vec![0]),
            (vec![-1, 0], vec![0]),
        ] {
            assert!(relabel(&labels, &gather).unwrap().is_none());
        }
    }

    #[test]
    fn resource_fences_without_large_allocations() {
        assert!(shape_supported(1_000_000, 1_000_000));
        assert!(shape_supported(MAX_ROWS, 1));
        assert!(!shape_supported(MAX_ROWS, MAX_ROWS));
        assert!(!shape_supported(MAX_ROWS + 1, 1));
        assert!(!shape_supported(10, 11));
        assert!(!shape_supported(0, 0));
        assert!(work_bytes(usize::MAX, usize::MAX).is_none());
    }

    #[test]
    fn differential_small_permutations_against_literal_mapping_model() {
        for n in 1..65 {
            let labels: Vec<_> = (0..n as isize).rev().collect();
            for step in 1..5 {
                let gather: Vec<_> = (0..n as isize).step_by(step).collect();
                let mapping: std::collections::HashMap<_, _> = gather
                    .iter()
                    .copied()
                    .enumerate()
                    .map(|(i, row)| (row, i as isize))
                    .collect();
                let expected_keep: Vec<_> =
                    labels.iter().map(|row| mapping.contains_key(row)).collect();
                let expected_rows: Vec<_> = labels
                    .iter()
                    .filter_map(|row| mapping.get(row).copied())
                    .collect();
                assert_eq!(
                    relabel(&labels, &gather).unwrap(),
                    Some((expected_keep, expected_rows))
                );
            }
        }
    }
}
