//! Exact integer interval union for the original downsampling keep mask.
//!
//! The Python owner computes insertion endpoints with genuine NumPy
//! longdouble searchsorted. This module does not interpret or round times.
use numpy::{
    IntoPyArray, PyArray1, PyArrayDescrMethods, PyArrayMethods, PyUntypedArray,
    PyUntypedArrayMethods,
};
use pyo3::{
    exceptions::{PyMemoryError, PyValueError},
    prelude::*,
};
use std::collections::TryReserveError;

const MAX_ROWS: usize = 10_000_000;
const MAX_INTERVALS: usize = 10_000_000;
const MAX_OWNED_BYTES: usize = 128 * 1024 * 1024;

fn supported_shape(n: usize, left: usize, right: usize) -> bool {
    n <= MAX_ROWS
        && left == right
        && left <= MAX_INTERVALS
        // Peak native-owned bytes: u8 keep snapshot, bool result, endpoints.
        // NumPy/Python allocator metadata and caller buffers are separate.
        && n.checked_mul(2)
            .and_then(|keep| {
                left.checked_mul(std::mem::size_of::<isize>())
                    .and_then(|one_side| one_side.checked_mul(2))
                    .and_then(|endpoints| keep.checked_add(endpoints))
            })
            .is_some_and(|bytes| bytes <= MAX_OWNED_BYTES && bytes <= isize::MAX as usize)
}

fn valid_intervals(n: usize, left: &[isize], right: &[isize]) -> bool {
    if !supported_shape(n, left.len(), right.len()) {
        return false;
    }
    let mut previous_left = 0;
    let mut previous_right = 0;
    for (&begin, &end) in left.iter().zip(right) {
        if begin < 0
            || end < begin
            || end as usize > n
            || begin < previous_left
            || end < previous_right
        {
            return false;
        }
        previous_left = begin;
        previous_right = end;
    }
    true
}

/// Preconditions are checked on the entire interval sequence before entry.
/// Each cell is cleared at most once, including for overlapping intervals.
fn clear_union(keep: &mut [u8], left: &[isize], right: &[isize]) -> usize {
    let mut cleared_until = 0;
    let mut written = 0;
    for (&begin, &end) in left.iter().zip(right) {
        let stop = end as usize;
        let start = (begin as usize).max(cleared_until);
        if start < stop {
            keep[start..stop].fill(0);
            written += stop - start;
        }
        cleared_until = cleared_until.max(stop);
    }
    debug_assert!(written <= keep.len());
    written
}

fn finish_owned(
    mut keep: Vec<u8>,
    left: Vec<isize>,
    right: Vec<isize>,
) -> Result<Option<Vec<bool>>, TryReserveError> {
    if !valid_intervals(keep.len(), &left, &right) || keep.iter().any(|&byte| byte > 1) {
        return Ok(None);
    }
    clear_union(&mut keep, &left, &right);
    let mut output = Vec::new();
    output.try_reserve_exact(keep.len())?;
    output.extend(keep.into_iter().map(|byte| byte != 0));
    Ok(Some(output))
}

fn own<T: Copy>(slice: &[T]) -> PyResult<Vec<T>> {
    let mut result = Vec::new();
    result
        .try_reserve_exact(slice.len())
        .map_err(|_| PyMemoryError::new_err("native gap snapshot allocation failed"))?;
    result.extend_from_slice(slice);
    Ok(result)
}

fn exact_array<'a, 'py, T: numpy::Element>(
    value: &'a Bound<'py, PyAny>,
    label: &str,
) -> PyResult<&'a Bound<'py, PyArray1<T>>> {
    if !value.is_exact_instance_of::<PyUntypedArray>() {
        return Err(PyValueError::new_err(format!(
            "native gap {label} must be an exact ndarray"
        )));
    }
    let array = value.cast::<PyArray1<T>>().map_err(|_| {
        PyValueError::new_err(format!("native gap {label} has the wrong dtype or rank"))
    })?;
    if !array.dtype().getattr("metadata")?.is_none() {
        return Err(PyValueError::new_err(format!(
            "native gap {label} dtype metadata is unsupported"
        )));
    }
    // NumPy marks byte-order-independent bool as '|', represented by None
    // here. Only the one-byte bool specialization can admit that value.
    let native_order = array
        .dtype()
        .is_native_byteorder()
        .unwrap_or(std::mem::size_of::<T>() == 1);
    if !native_order
        || !array.is_c_contiguous()
        || array.data().align_offset(std::mem::align_of::<T>()) != 0
    {
        return Err(PyValueError::new_err(format!(
            "native gap {label} must be native-endian, aligned and C-contiguous"
        )));
    }
    Ok(array)
}

/// Return a fresh canonical bool mask or decline an unsupported interval set.
///
/// NumPy bool storage can contain bytes other than 0/1. We never create a Rust
/// `&[bool]` from its buffer: retain the readonly borrow, snapshot as raw u8,
/// and reject noncanonical bytes before constructing any Rust bool values.
#[pyfunction]
pub fn downsample_gap_keep<'py>(
    py: Python<'py>,
    keep: &Bound<'py, PyAny>,
    left: &Bound<'py, PyAny>,
    right: &Bound<'py, PyAny>,
) -> PyResult<Option<Bound<'py, PyArray1<bool>>>> {
    let keep = exact_array::<bool>(keep, "keep")?;
    let left = exact_array::<isize>(left, "left")?;
    let right = exact_array::<isize>(right, "right")?;
    let n = keep.shape()[0];
    if !supported_shape(n, left.shape()[0], right.shape()[0]) {
        return Ok(None);
    }
    // Validate the complete partition before any snapshot or output allocation.
    let left_borrow = left
        .try_readonly()
        .map_err(|_| PyValueError::new_err("native gap left has a conflicting borrow"))?;
    let right_borrow = right
        .try_readonly()
        .map_err(|_| PyValueError::new_err("native gap right has a conflicting borrow"))?;
    let left_slice = left_borrow
        .as_slice()
        .map_err(|_| PyValueError::new_err("native gap left must be C-contiguous"))?;
    let right_slice = right_borrow
        .as_slice()
        .map_err(|_| PyValueError::new_err("native gap right must be C-contiguous"))?;
    if !valid_intervals(n, left_slice, right_slice) {
        return Ok(None);
    }
    let owned_keep = {
        let _keep_borrow = keep
            .try_readonly()
            .map_err(|_| PyValueError::new_err("native gap keep has a conflicting borrow"))?;
        let bytes = if n == 0 {
            &[]
        } else {
            // SAFETY: exact rank1 C NumPy bool has one byte per element;
            // n is preflight bounded; the readonly guard and GIL remain held.
            // No bool value/reference is formed from this pointer. Ordinary
            // valid NumPy allocations and no out-of-band native mutation are
            // required, as for the other private ndarray kernels.
            unsafe { std::slice::from_raw_parts(keep.data().cast::<u8>(), n) }
        };
        own(bytes)?
    };
    if owned_keep.iter().any(|&byte| byte > 1) {
        return Ok(None);
    }
    let owned_left = own(left_slice)?;
    let owned_right = own(right_slice)?;
    drop(left_borrow);
    drop(right_borrow);
    let result = py
        .detach(move || finish_owned(owned_keep, owned_left, owned_right))
        .map_err(|_| PyMemoryError::new_err("native gap result allocation failed"))?;
    Ok(result.map(|output| output.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn oracle(keep: &[u8], left: &[isize], right: &[isize]) -> Vec<bool> {
        keep.iter()
            .enumerate()
            .map(|(index, &byte)| {
                byte != 0
                    && !left
                        .iter()
                        .zip(right)
                        .any(|(&begin, &end)| begin as usize <= index && index < end as usize)
            })
            .collect()
    }

    #[test]
    fn resource_preflight_has_no_large_allocation() {
        assert!(supported_shape(0, 0, 0));
        assert!(supported_shape(MAX_ROWS, 0, 0));
        assert!(supported_shape(MAX_ROWS, 1_000_000, 1_000_000));
        assert!(!supported_shape(MAX_ROWS + 1, 0, 0));
        assert!(!supported_shape(0, MAX_INTERVALS + 1, MAX_INTERVALS + 1));
        assert!(!supported_shape(1, 0, 1));
        assert!(!supported_shape(usize::MAX, usize::MAX, usize::MAX));
        let at_budget = MAX_OWNED_BYTES / (2 * std::mem::size_of::<isize>());
        if at_budget <= MAX_INTERVALS {
            assert!(supported_shape(0, at_budget, at_budget));
            assert!(!supported_shape(0, at_budget + 1, at_budget + 1));
        }
    }

    #[test]
    fn empty_and_zero_width_intervals_preserve_values() {
        assert_eq!(finish_owned(vec![], vec![], vec![]).unwrap(), Some(vec![]));
        assert_eq!(
            finish_owned(vec![], vec![0, 0], vec![0, 0]).unwrap(),
            Some(vec![])
        );
        let keep = vec![0, 1, 1, 0, 1];
        assert_eq!(
            finish_owned(keep.clone(), vec![0, 2, 5], vec![0, 2, 5]).unwrap(),
            Some(keep.iter().map(|&byte| byte != 0).collect())
        );
    }

    #[test]
    fn rejects_full_malformed_sequence_and_noncanonical_bool_bytes() {
        for (left, right) in [
            (vec![0], vec![]),
            (vec![-1], vec![0]),
            (vec![3], vec![2]),
            (vec![0], vec![6]),
            (vec![3, 2], vec![3, 4]),
            (vec![0, 2], vec![4, 3]),
            (vec![0, 3, 4], vec![1, 4, 6]),
        ] {
            assert!(finish_owned(vec![1; 5], left, right).unwrap().is_none());
        }
        for byte in [2, 127, 128, 255] {
            assert!(finish_owned(vec![1, byte, 0], vec![], vec![])
                .unwrap()
                .is_none());
        }
    }

    #[test]
    fn overlapping_touching_duplicate_and_disjoint_ranges_form_one_union() {
        let mut keep = vec![1; 12];
        let left = vec![0, 0, 2, 4, 8, 10];
        let right = vec![1, 3, 5, 5, 8, 12];
        let expected = oracle(&keep, &left, &right);
        let writes = clear_union(&mut keep, &left, &right);
        assert_eq!(writes, 7);
        assert!(writes <= keep.len());
        assert_eq!(
            keep.iter().map(|&byte| byte != 0).collect::<Vec<_>>(),
            expected
        );
        let again = finish_owned(keep, left, right).unwrap().unwrap();
        assert_eq!(again, expected);
    }

    #[test]
    fn exhaustive_small_masks_and_single_ranges_match_membership_oracle() {
        for n in 0..=8 {
            for pattern in 0..(1_u16 << n) {
                let keep = (0..n)
                    .map(|i| u8::from(pattern & (1 << i) != 0))
                    .collect::<Vec<_>>();
                for begin in 0..=n {
                    for end in begin..=n {
                        let left = vec![begin as isize];
                        let right = vec![end as isize];
                        assert_eq!(
                            finish_owned(keep.clone(), left.clone(), right.clone())
                                .unwrap()
                                .unwrap(),
                            oracle(&keep, &left, &right)
                        );
                    }
                }
            }
        }
    }

    #[test]
    fn exhaustive_two_ordered_ranges_never_clear_outside_the_union() {
        for n in 0..=5 {
            for a in 0..=n {
                for b in a..=n {
                    for c in a..=n {
                        for d in b.max(c)..=n {
                            let left = vec![a as isize, c as isize];
                            let right = vec![b as isize, d as isize];
                            for pattern in 0..(1_u8 << n) {
                                let mut keep = (0..n)
                                    .map(|i| u8::from(pattern & (1 << i) != 0))
                                    .collect::<Vec<_>>();
                                let expected = oracle(&keep, &left, &right);
                                let writes = clear_union(&mut keep, &left, &right);
                                assert!(writes <= n);
                                assert_eq!(
                                    keep.iter().map(|&byte| byte != 0).collect::<Vec<_>>(),
                                    expected
                                );
                            }
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn linear_union_work_bound_with_many_overlaps() {
        let n = 65_536;
        let mut keep = (0..n).map(|i| u8::from(i % 7 != 0)).collect::<Vec<_>>();
        let left = (0..4097).map(|i| (i * 8) as isize).collect::<Vec<_>>();
        let right = left.iter().map(|&begin| begin + 8192).collect::<Vec<_>>();
        let expected = oracle(&keep, &left, &right);
        let writes = clear_union(&mut keep, &left, &right);
        assert_eq!(writes, 40_960);
        assert!(writes <= n);
        assert_eq!(
            keep.iter().map(|&byte| byte != 0).collect::<Vec<_>>(),
            expected
        );
    }
}
