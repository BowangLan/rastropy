//! Stable integer catalog indexing. Inputs are owned before releasing the GIL.

use std::collections::HashSet;

use numpy::{
    IntoPyArray, PyArray1, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2,
    PyUntypedArrayMethods,
};
use pyo3::{exceptions::PyValueError, prelude::*};

type GroupArrays<'py> = (Bound<'py, PyArray1<isize>>, Bound<'py, PyArray1<isize>>);
type GroupIndices = (Vec<isize>, Vec<isize>);
type JoinArrays<'py> = (
    Bound<'py, PyArray1<isize>>,
    Bound<'py, PyArray1<bool>>,
    Bound<'py, PyArray1<isize>>,
    Bound<'py, PyArray1<bool>>,
);

fn owned_i64(array: &PyReadonlyArray1<'_, i64>) -> PyResult<Vec<i64>> {
    if !array.is_c_contiguous() || array.data().align_offset(std::mem::align_of::<i64>()) != 0 {
        return Err(PyValueError::new_err(
            "native integer keys must be aligned and C-contiguous",
        ));
    }
    Ok(array.as_slice()?.to_vec())
}

/// Stable radix order over all signed 64-bit integers, including extrema.
/// XOR maps signed order to unsigned order without arithmetic overflow.
pub(crate) fn radix_order(values: &[i64]) -> Vec<usize> {
    let first = values.first().copied().unwrap_or(0) as u64;
    let varying = values
        .iter()
        .fold(0u64, |bits, &value| bits | ((value as u64) ^ first));
    // Large, wide IDs benefit from discarding shared prefixes within each
    // bucket. Retain the original byte passes for short or narrow columns.
    if (65536..=crate::index_order::MAX_ROWS).contains(&values.len())
        && varying.to_le_bytes().iter().filter(|&&v| v != 0).count() >= 4
    {
        return crate::index_order::permutation(values)
            .into_iter()
            .map(|i| i as usize)
            .collect();
    }
    let mut order: Vec<usize> = (0..values.len()).collect();
    let mut scratch = vec![0usize; values.len()];
    for shift in (0..64).step_by(8) {
        // A byte shared by every key is an identity stable counting pass.
        // Omitting it preserves the exact permutation and avoids six redundant
        // passes for the common case of small nonnegative catalog identifiers.
        if (varying >> shift) & 0xff == 0 {
            continue;
        }
        let mut counts = [0usize; 256];
        for &index in &order {
            let bucket = (((values[index] as u64) ^ (1u64 << 63)) >> shift) as u8;
            counts[bucket as usize] += 1;
        }
        let mut start = 0;
        for count in &mut counts {
            let length = *count;
            *count = start;
            start += length;
        }
        for &index in &order {
            let bucket = ((((values[index] as u64) ^ (1u64 << 63)) >> shift) as u8) as usize;
            scratch[counts[bucket]] = index;
            counts[bucket] += 1;
        }
        std::mem::swap(&mut order, &mut scratch);
    }
    order
}

const MIN_RUN_ROWS: usize = 256;
const MIN_ROWS_PER_RUN: usize = 8;
const RUN_PREFIX_COMPARISONS: usize = 32;
const RUN_SAMPLE_WINDOWS: usize = 4;
const RUN_WINDOW_COMPARISONS: usize = 16;

/// Admit compression only when a complete exact-key scan confirms that run
/// sorting is at least eight times smaller. The small probes reject typical
/// shuffled catalogs without another full pass. Probe false negatives affect
/// performance only: every omitted row is still handled by ordinary radix.
pub(crate) fn compact_run_starts<F>(row_count: usize, same: F) -> Option<Vec<usize>>
where
    F: Fn(usize, usize) -> bool,
{
    if row_count < MIN_RUN_ROWS {
        return None;
    }
    let prefix_equal = (1..=RUN_PREFIX_COMPARISONS)
        .filter(|&row| same(row - 1, row))
        .count();
    if prefix_equal * 4 < RUN_PREFIX_COMPARISONS * 3 {
        return None;
    }
    // Compare short contiguous windows to avoid periodic point-sampling bias.
    // Divide before multiplying so even a very large row count cannot overflow.
    let window_step = (row_count - RUN_WINDOW_COMPARISONS - 1) / (RUN_SAMPLE_WINDOWS - 1);
    let sample_equal = (0..RUN_SAMPLE_WINDOWS)
        .map(|window| {
            let start = window * window_step;
            (1..=RUN_WINDOW_COMPARISONS)
                .filter(|&offset| same(start + offset - 1, start + offset))
                .count()
        })
        .sum::<usize>();
    if sample_equal * 16 < RUN_SAMPLE_WINDOWS * RUN_WINDOW_COMPARISONS * 13 {
        return None;
    }
    let max_runs = row_count / MIN_ROWS_PER_RUN;
    let mut starts = Vec::with_capacity(max_runs.min(1024) + 1);
    starts.push(0);
    for row in 1..row_count {
        if !same(row - 1, row) {
            if starts.len() == max_runs {
                return None;
            }
            starts.push(row);
        }
    }
    starts.push(row_count);
    Some(starts)
}

/// Stable run order preserves original span order for complete-key ties.
/// Expanding each span in ascending row order therefore preserves the exact
/// stable row permutation. Equal runs, including originally nonadjacent runs,
/// share one group boundary after sorting.
fn expand_runs<F>(starts: &[usize], run_order: &[usize], same: F) -> GroupIndices
where
    F: Fn(usize, usize) -> bool,
{
    let row_count = *starts.last().expect("admitted runs have a final boundary");
    let mut order = Vec::with_capacity(row_count);
    let mut boundaries = vec![0];
    for (position, &run) in run_order.iter().enumerate() {
        if position > 0 && !same(run_order[position - 1], run) {
            boundaries.push(order.len() as isize);
        }
        order.extend((starts[run]..starts[run + 1]).map(|row| row as isize));
    }
    boundaries.push(row_count as isize);
    (order, boundaries)
}

fn compressed_group_indices(values: &[i64]) -> Option<GroupIndices> {
    let starts = compact_run_starts(values.len(), |a, b| values[a] == values[b])?;
    let run_values: Vec<_> = starts[..starts.len() - 1]
        .iter()
        .map(|&start| values[start])
        .collect();
    let run_order = radix_order(&run_values);
    Some(expand_runs(&starts, &run_order, |a, b| {
        run_values[a] == run_values[b]
    }))
}

fn group_indices(values: &[i64]) -> GroupIndices {
    if let Some(compressed) = compressed_group_indices(values) {
        return compressed;
    }
    let order = radix_order(values);
    let mut boundaries = Vec::new();
    if !values.is_empty() {
        boundaries.push(0);
        for index in 1..order.len() {
            if values[order[index]] != values[order[index - 1]] {
                boundaries.push(index as isize);
            }
        }
        boundaries.push(order.len() as isize);
    }
    (
        order.into_iter().map(|index| index as isize).collect(),
        boundaries,
    )
}

#[pyfunction]
pub fn table_group_indices<'py>(
    py: Python<'py>,
    values: PyReadonlyArray1<'py, i64>,
) -> PyResult<GroupArrays<'py>> {
    let owned = owned_i64(&values)?;
    let (order, boundaries) = py.detach(move || group_indices(&owned));
    Ok((order.into_pyarray(py), boundaries.into_pyarray(py)))
}

/// Stable byte passes for one already-monotone encoded unsigned key.
/// The caller's incoming order carries the less-significant key priorities.
pub(crate) fn radix_encoded_column(
    values: &[u64],
    order: &mut Vec<usize>,
    scratch: &mut Vec<usize>,
) {
    let first = values.first().copied().unwrap_or(0);
    let varying = values
        .iter()
        .fold(0u64, |bits, &value| bits | (value ^ first));
    for shift in (0..64).step_by(8) {
        if (varying >> shift) & 0xff == 0 {
            continue;
        }
        let mut counts = [0usize; 256];
        for &index in order.iter() {
            counts[((values[index] >> shift) & 0xff) as usize] += 1;
        }
        let mut start = 0;
        for count in &mut counts {
            let length = *count;
            *count = start;
            start += length;
        }
        for &index in order.iter() {
            let bucket = ((values[index] >> shift) & 0xff) as usize;
            scratch[counts[bucket]] = index;
            counts[bucket] += 1;
        }
        std::mem::swap(order, scratch);
    }
}

fn compressed_group_indices_multi(
    values: &[u64],
    key_count: usize,
    row_count: usize,
) -> Option<GroupIndices> {
    let same =
        |a, b| (0..key_count).all(|key| values[key * row_count + a] == values[key * row_count + b]);
    let starts = compact_run_starts(row_count, same)?;
    let run_count = starts.len() - 1;
    let mut order: Vec<_> = (0..run_count).collect();
    let mut scratch = vec![0usize; run_count];
    // Reuse one gathered column rather than allocating another full key matrix.
    let mut run_column = Vec::with_capacity(run_count);
    for key in (0..key_count).rev() {
        run_column.clear();
        run_column.extend(
            starts[..run_count]
                .iter()
                .map(|&row| values[key * row_count + row]),
        );
        radix_encoded_column(&run_column, &mut order, &mut scratch);
    }
    Some(expand_runs(&starts, &order, |a, b| {
        same(starts[a], starts[b])
    }))
}

fn group_indices_multi(
    values: &[u64],
    key_count: usize,
    row_count: usize,
) -> Result<GroupIndices, &'static str> {
    if !(1..=8).contains(&key_count)
        || key_count.checked_mul(row_count) != Some(values.len())
        || row_count > isize::MAX as usize
    {
        return Err("native encoded grouping requires 1..=8 keys and matching row dimensions");
    }
    if row_count == 0 {
        return Ok((Vec::new(), Vec::new()));
    }
    if let Some(compressed) = compressed_group_indices_multi(values, key_count, row_count) {
        return Ok(compressed);
    }
    let mut order: Vec<usize> = (0..row_count).collect();
    let mut scratch = vec![0usize; row_count];
    // Last key first: stability preserves the ordering of all less-primary
    // keys while each higher-priority column is sorted from low byte to high.
    for key in (0..key_count).rev() {
        let column = &values[key * row_count..(key + 1) * row_count];
        radix_encoded_column(column, &mut order, &mut scratch);
    }
    let mut boundaries = vec![0];
    for position in 1..row_count {
        let previous = order[position - 1];
        let current = order[position];
        if (0..key_count)
            .any(|key| values[key * row_count + previous] != values[key * row_count + current])
        {
            boundaries.push(position as isize);
        }
    }
    boundaries.push(row_count as isize);
    Ok((
        order.into_iter().map(|index| index as isize).collect(),
        boundaries,
    ))
}

#[pyfunction]
pub fn table_group_indices_multi<'py>(
    py: Python<'py>,
    values: PyReadonlyArray2<'py, u64>,
) -> PyResult<GroupArrays<'py>> {
    let key_count = values.shape()[0];
    let row_count = values.shape()[1];
    if !(1..=8).contains(&key_count) {
        return Err(PyValueError::new_err(
            "native encoded grouping requires 1..=8 keys",
        ));
    }
    if !values.is_c_contiguous() || values.data().align_offset(std::mem::align_of::<u64>()) != 0 {
        return Err(PyValueError::new_err(
            "native encoded keys must be aligned and C-contiguous",
        ));
    }
    // Check the raw pointer's alignment before numpy-rust constructs a slice.
    // No borrowed Python buffer is accessed while the GIL is released.
    let owned = if row_count == 0 {
        Vec::new()
    } else {
        values.as_slice()?.to_vec()
    };
    let (order, boundaries) = py
        .detach(move || group_indices_multi(&owned, key_count, row_count))
        .map_err(PyValueError::new_err)?;
    Ok((order.into_pyarray(py), boundaries.into_pyarray(py)))
}

fn duplicated(values: &[i64]) -> bool {
    let mut seen = HashSet::with_capacity(values.len());
    values.iter().any(|value| !seen.insert(*value))
}

type JoinIndices = (Vec<isize>, Vec<bool>, Vec<isize>, Vec<bool>);

fn join_indices(left: &[i64], right: &[i64], mode: &str) -> Result<Option<JoinIndices>, String> {
    if !matches!(mode, "inner" | "outer" | "left" | "right") {
        return Err("native join mode must be inner, outer, left or right".into());
    }
    // NumPy structured quicksort's duplicate row order is version-dependent.
    // Do not invent a different cartesian-product order: delegate those calls.
    if duplicated(left) || duplicated(right) {
        return Ok(None);
    }
    let mut keys = left.to_vec();
    keys.extend_from_slice(right);
    let order = radix_order(&keys);
    let mut left_out = Vec::new();
    let mut right_out = Vec::new();
    let mut left_mask = Vec::new();
    let mut right_mask = Vec::new();
    let mut index = 0;
    while index < order.len() {
        let key = keys[order[index]];
        let mut left_index = None;
        let mut right_index = None;
        while index < order.len() && keys[order[index]] == key {
            if order[index] < left.len() {
                left_index = Some(order[index]);
            } else {
                right_index = Some(order[index] - left.len());
            }
            index += 1;
        }
        let include = match mode {
            "inner" => left_index.is_some() && right_index.is_some(),
            "left" => left_index.is_some(),
            "right" => right_index.is_some(),
            _ => true,
        };
        if include {
            left_out.push(left_index.unwrap_or(0) as isize);
            right_out.push(right_index.unwrap_or(0) as isize);
            left_mask.push(left_index.is_none());
            right_mask.push(right_index.is_none());
        }
    }
    Ok(Some((left_out, left_mask, right_out, right_mask)))
}

#[pyfunction]
pub fn table_join_indices<'py>(
    py: Python<'py>,
    left: PyReadonlyArray1<'py, i64>,
    right: PyReadonlyArray1<'py, i64>,
    mode: &str,
) -> PyResult<Option<JoinArrays<'py>>> {
    let left = owned_i64(&left)?;
    let right = owned_i64(&right)?;
    let mode = mode.to_owned();
    let result = py
        .detach(move || join_indices(&left, &right, &mode))
        .map_err(PyValueError::new_err)?;
    Ok(result.map(|(left, left_mask, right, right_mask)| {
        (
            left.into_pyarray(py),
            left_mask.into_pyarray(py),
            right.into_pyarray(py),
            right_mask.into_pyarray(py),
        )
    }))
}

#[cfg(test)]
mod tests {
    use super::{
        compact_run_starts, compressed_group_indices, compressed_group_indices_multi,
        group_indices, group_indices_multi, join_indices, GroupIndices, MIN_ROWS_PER_RUN,
        MIN_RUN_ROWS, RUN_PREFIX_COMPARISONS,
    };
    use std::cell::Cell;

    fn signed_oracle(values: &[i64]) -> GroupIndices {
        let mut order: Vec<_> = (0..values.len()).collect();
        order.sort_by_key(|&row| values[row]);
        let mut boundaries = Vec::new();
        if !order.is_empty() {
            boundaries.push(0);
            boundaries.extend((1..order.len()).filter_map(|position| {
                (values[order[position - 1]] != values[order[position]])
                    .then_some(position as isize)
            }));
            boundaries.push(order.len() as isize);
        }
        (
            order.into_iter().map(|row| row as isize).collect(),
            boundaries,
        )
    }

    fn encoded_oracle(values: &[u64], keys: usize, rows: usize) -> GroupIndices {
        let mut order: Vec<_> = (0..rows).collect();
        order.sort_by(|&a, &b| {
            (0..keys)
                .map(|key| values[key * rows + a])
                .cmp((0..keys).map(|key| values[key * rows + b]))
        });
        let mut boundaries = Vec::new();
        if rows != 0 {
            boundaries.push(0);
            boundaries.extend((1..rows).filter_map(|position| {
                (0..keys)
                    .any(|key| {
                        values[key * rows + order[position - 1]]
                            != values[key * rows + order[position]]
                    })
                    .then_some(position as isize)
            }));
            boundaries.push(rows as isize);
        }
        (
            order.into_iter().map(|row| row as isize).collect(),
            boundaries,
        )
    }

    #[test]
    fn stable_signed_extrema_and_empty() {
        let values = [i64::MAX, 0, i64::MIN, 0, -1, i64::MAX];
        let (order, bounds) = group_indices(&values);
        assert_eq!(order, [2, 4, 1, 3, 0, 5]);
        assert_eq!(bounds, [0, 1, 2, 4, 6]);
        assert_eq!(group_indices(&[]), (vec![], vec![]));
        assert_eq!(group_indices(&[1i64 << 50; 3]), (vec![0, 1, 2], vec![0, 3]));
        assert_eq!(
            group_indices(&[-(1i64 << 50) + 7, -(1i64 << 50), -(1i64 << 50) + 7]).0,
            [1, 0, 2]
        );
    }

    #[test]
    fn multi_unsigned_extrema_key_priority_and_tie_stability() {
        let values = [
            u64::MAX,
            0,
            1u64 << 63,
            0,
            u64::MAX,
            0,
            0,
            u64::MAX,
            5,
            0,
            0,
            u64::MAX,
        ];
        let (order, boundaries) = group_indices_multi(&values, 2, 6).unwrap();
        assert_eq!(order, [3, 1, 5, 2, 0, 4]);
        assert_eq!(boundaries, [0, 1, 3, 4, 6]);
        // Reversing columns changes key priority, not just row tie order.
        let swapped = [&values[6..], &values[..6]].concat();
        let (order, boundaries) = group_indices_multi(&swapped, 2, 6).unwrap();
        assert_eq!(order, [3, 0, 4, 2, 1, 5]);
        assert_eq!(boundaries, [0, 1, 3, 4, 6]);
    }

    #[test]
    fn multi_empty_singleton_constant_and_invalid_dimensions() {
        for keys in 1..=8 {
            assert_eq!(group_indices_multi(&[], keys, 0), Ok((vec![], vec![])));
        }
        assert_eq!(
            group_indices_multi(&[u64::MAX, 0, 1], 3, 1),
            Ok((vec![0], vec![0, 1]))
        );
        assert_eq!(
            group_indices_multi(&[9; 24], 8, 3),
            Ok((vec![0, 1, 2], vec![0, 3]))
        );
        assert!(group_indices_multi(&[], 0, 0).is_err());
        assert!(group_indices_multi(&[], 9, 0).is_err());
        assert!(group_indices_multi(&[1, 2], 2, 2).is_err());
        assert!(group_indices_multi(&[], 8, usize::MAX).is_err());
    }

    #[test]
    fn multi_mixed_monotone_encodings_and_change_in_any_key() {
        let signed = [i64::MAX, i64::MIN, 0, i64::MIN, 0, 0];
        let unsigned = [0, u64::MAX, 5, 0, 5, 5];
        let boolean = [1u64, 1, 1, 0, 0, 1];
        let mut encoded: Vec<_> = signed.iter().map(|v| (*v as u64) ^ (1u64 << 63)).collect();
        encoded.extend(unsigned);
        encoded.extend(boolean);
        let (order, boundaries) = group_indices_multi(&encoded, 3, 6).unwrap();
        assert_eq!(order, [3, 1, 4, 2, 5, 0]);
        assert_eq!(boundaries, [0, 1, 2, 3, 5, 6]);
    }

    #[test]
    fn multi_varying_bytes_matches_stable_tuple_comparison() {
        let rows = 257;
        let mut values = Vec::new();
        // A low-byte primary key, full-width secondary words and a constant
        // final column cover per-byte skips, key priority and preserved ties.
        for key in 0..8u64 {
            values.extend((0..rows).map(|row| {
                match key {
                    0 => 0xfedc_ba98_7654_3200 | (row as u64 % 17),
                    7 => 9,
                    _ => {
                        ((row as u64 / (key + 1)) % 37)
                            .wrapping_mul(0x9e3779b97f4a7c15u64.wrapping_add(key * 2))
                            ^ (key << 40)
                    }
                }
            }));
        }
        for keys in 1..=8 {
            let data = &values[..keys * rows];
            let mut expected: Vec<_> = (0..rows).collect();
            expected.sort_by(|&a, &b| {
                (0..keys)
                    .map(|key| data[key * rows + a])
                    .cmp((0..keys).map(|key| data[key * rows + b]))
            });
            let (order, boundaries) = group_indices_multi(data, keys, rows).unwrap();
            assert_eq!(
                order,
                expected.iter().map(|&row| row as isize).collect::<Vec<_>>()
            );
            let mut expected_boundaries = vec![0];
            expected_boundaries.extend((1..rows).filter_map(|position| {
                (0..keys)
                    .any(|key| {
                        data[key * rows + expected[position - 1]]
                            != data[key * rows + expected[position]]
                    })
                    .then_some(position as isize)
            }));
            expected_boundaries.push(rows as isize);
            assert_eq!(boundaries, expected_boundaries);
        }
    }

    #[test]
    fn run_admission_size_ratio_and_cheap_shuffled_rejection() {
        assert!(compact_run_starts(MIN_RUN_ROWS - 1, |_, _| true).is_none());
        assert_eq!(
            compact_run_starts(MIN_RUN_ROWS, |_, _| true),
            Some(vec![0, MIN_RUN_ROWS])
        );
        let comparisons = Cell::new(0usize);
        assert!(compact_run_starts(1_000_000, |_, _| {
            comparisons.set(comparisons.get() + 1);
            false
        })
        .is_none());
        assert_eq!(comparisons.get(), RUN_PREFIX_COMPARISONS);

        let mut values: Vec<_> = (0..4096)
            .map(|row| (row / MIN_ROWS_PER_RUN) as i64)
            .collect();
        let starts = compact_run_starts(values.len(), |a, b| values[a] == values[b]).unwrap();
        assert_eq!(starts.len() - 1, values.len() / MIN_ROWS_PER_RUN);
        assert_eq!(
            compressed_group_indices(&values),
            Some(signed_oracle(&values))
        );
        // One extra run crosses the exact admission threshold. The probes do
        // not inspect this middle row; the complete scan must reject it.
        values[2048] = i64::MAX;
        assert!(compact_run_starts(values.len(), |a, b| values[a] == values[b]).is_none());
        assert!(compressed_group_indices(&values).is_none());
        assert_eq!(group_indices(&values), signed_oracle(&values));
    }

    #[test]
    fn compressed_signed_nonadjacent_runs_merge_with_exact_stable_order() {
        let keys = [i64::MAX, i64::MIN, 0, i64::MAX, -1, i64::MIN];
        let lengths = [64, 128, 1, 256, 64, 17];
        let mut values = Vec::new();
        for (&key, &length) in keys.iter().zip(&lengths) {
            values.extend((0..length).map(|_| key));
        }
        let expected = signed_oracle(&values);
        assert_eq!(compressed_group_indices(&values), Some(expected.clone()));
        assert_eq!(group_indices(&values), expected);
        let constant = [i64::MIN; 4096];
        assert_eq!(group_indices(&constant), signed_oracle(&constant));
    }

    #[test]
    fn compressed_encoded_full_tuples_priorities_and_nonadjacent_ties() {
        let rows = 4096;
        let primary = [u64::MAX, 0, 1u64 << 63, 0, u64::MAX];
        let secondary = [0, u64::MAX, 5, 0, 0];
        let flags = [1, 0, 1, 1, 1];
        let mut values = Vec::new();
        for representatives in [&primary[..], &secondary[..], &flags[..]] {
            values.extend((0..rows).map(|row| representatives[(row / 64) % primary.len()]));
        }
        assert_eq!(
            compressed_group_indices_multi(&values, 3, rows),
            Some(encoded_oracle(&values, 3, rows))
        );
        assert_eq!(
            group_indices_multi(&values, 3, rows).unwrap(),
            encoded_oracle(&values, 3, rows)
        );
        let swapped = [
            &values[rows..2 * rows],
            &values[..rows],
            &values[2 * rows..],
        ]
        .concat();
        assert_eq!(
            compressed_group_indices_multi(&swapped, 3, rows),
            Some(encoded_oracle(&swapped, 3, rows))
        );

        // Repetition of only a prefix of a tuple must not compress distinct
        // full keys: the secondary key changes on every original row.
        let alternating = [
            vec![0; rows],
            (0..rows).map(|row| (row % 2) as u64).collect(),
        ]
        .concat();
        assert!(compressed_group_indices_multi(&alternating, 2, rows).is_none());
        assert_eq!(
            group_indices_multi(&alternating, 2, rows).unwrap(),
            encoded_oracle(&alternating, 2, rows)
        );
    }

    #[test]
    fn compressed_encoded_ratio_boundary_and_all_key_counts() {
        let rows = 4096;
        for keys in 1..=8 {
            let mut values = Vec::new();
            for key in 0..keys {
                values.extend((0..rows).map(|row| {
                    ((row / MIN_ROWS_PER_RUN) as u64).wrapping_mul(0x9e3779b97f4a7c15)
                        ^ ((key as u64) << 53)
                }));
            }
            assert_eq!(
                compressed_group_indices_multi(&values, keys, rows),
                Some(encoded_oracle(&values, keys, rows))
            );
            // A difference in the last-listed key also creates an extra run.
            values[(keys - 1) * rows + 2048] ^= 1;
            assert!(compressed_group_indices_multi(&values, keys, rows).is_none());
            assert_eq!(
                group_indices_multi(&values, keys, rows).unwrap(),
                encoded_oracle(&values, keys, rows)
            );
        }
    }

    #[test]
    fn unique_outer_and_duplicate_delegation() {
        let (left, lm, right, rm) = join_indices(&[3, 1], &[2, 3], "outer").unwrap().unwrap();
        assert_eq!(left, [1, 0, 0]);
        assert_eq!(right, [0, 0, 1]);
        assert_eq!(lm, [false, true, false]);
        assert_eq!(rm, [true, false, false]);
        assert!(join_indices(&[1, 1], &[1], "inner").unwrap().is_none());
        assert!(join_indices(&[1], &[1], "invalid").is_err());
    }
}
