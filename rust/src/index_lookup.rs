//! Bulk integer matches in an existing Astropy SortedArray. Columns are
//! contiguous in the two (width, count) matrices. Never retain an index.

use numpy::{
    IntoPyArray, PyArray1, PyArrayDescrMethods, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2,
    PyUntypedArrayMethods,
};
use pyo3::{exceptions::PyValueError, prelude::*};

const MAX_CELLS: usize = 32_000_000;
const MAX_REQUESTS: usize = 2_000_000;
const MAX_MATCHES: usize = 4_000_000;
const MAX_WIDTH: usize = 4;
const LANES: usize = 8;

// Interleave independent probes on one thread. At every step each true
// lower bound lies in [base, base + len], including the past-end value.
// Keep the same interval length for every lane, even on odd-sized inputs.
fn lower_bounds(keys: &[i64], queries: &[i64]) -> [usize; LANES] {
    debug_assert!(!keys.is_empty() && queries.len() == LANES);
    let mut bases = [0; LANES];
    let mut len = keys.len();
    while len > 1 {
        let mid = len / 2;
        for lane in 0..LANES {
            let probe = bases[lane] + mid;
            if keys[probe] < queries[lane] {
                bases[lane] = probe;
            }
        }
        len -= mid;
    }
    for lane in 0..LANES {
        bases[lane] += usize::from(keys[bases[lane]] < queries[lane]);
    }
    bases
}

fn ordered(keys: &[i64], n: usize) -> bool {
    for (j, pair) in keys[..n].windows(2).enumerate() {
        if pair[0] < pair[1] {
            continue;
        }
        if pair[0] > pair[1] {
            return false;
        }
        for tail in keys[n..].chunks_exact(n) {
            if tail[j] < tail[j + 1] {
                break;
            }
            if tail[j] > tail[j + 1] {
                return false;
            }
        }
    }
    true
}

fn matches(
    keys: &[i64],
    rows: &[i64],
    requests: &[i64],
    width: usize,
    budget: usize,
) -> Option<Vec<i64>> {
    let n = rows.len();
    if !(1..=MAX_WIDTH).contains(&width)
        || n == 0
        || keys.len() > MAX_CELLS
        || keys.len() != n.checked_mul(width)?
        || requests.len() % width != 0
    {
        return None;
    }
    let count = requests.len() / width;
    if count > MAX_REQUESTS || count > budget || !ordered(keys, n) {
        return None;
    }
    let mut out = Vec::new();
    out.try_reserve_exact(count).ok()?;
    let mut starts = [0; LANES];
    for j in 0..count {
        let (mut lo, mut hi) = (0, n);
        for col in 0..width {
            let key = requests[col * count + j];
            let begin = col * n;
            let segment = &keys[begin + lo..begin + hi];
            let first = if width == 1 && j < count - count % LANES {
                if j % LANES == 0 {
                    starts = lower_bounds(keys, &requests[j..j + LANES]);
                }
                starts[j % LANES]
            } else {
                segment.partition_point(|v| *v < key)
            };
            if segment.get(first) != Some(&key) {
                // Delegate the entire operation so the original implementation
                // chooses the exception type, key string, and first miss.
                return None;
            }
            lo += first;
            // Unique keys need no second binary search. Test against the
            // current prefix interval, never against the next prefix.
            let rest = &segment[first + 1..];
            hi = lo + 1;
            if rest.first() == Some(&key) {
                hi += rest.partition_point(|v| *v == key);
            }
        }
        if hi - lo > budget - out.len() {
            return None;
        }
        out.try_reserve(hi - lo).ok()?;
        out.extend_from_slice(&rows[lo..hi]);
    }
    Some(out)
}

#[pyfunction]
pub fn index_lookup<'py>(
    py: Python<'py>,
    keys: PyReadonlyArray2<'py, i64>,
    rows: PyReadonlyArray1<'py, i64>,
    requests: PyReadonlyArray2<'py, i64>,
) -> PyResult<Option<Bound<'py, PyArray1<i64>>>> {
    if !keys.is_c_contiguous()
        || !rows.is_c_contiguous()
        || !requests.is_c_contiguous()
        || keys.dtype().is_native_byteorder() != Some(true)
        || rows.dtype().is_native_byteorder() != Some(true)
        || requests.dtype().is_native_byteorder() != Some(true)
        || keys.data().align_offset(std::mem::align_of::<i64>()) != 0
        || rows.data().align_offset(std::mem::align_of::<i64>()) != 0
        || requests.data().align_offset(std::mem::align_of::<i64>()) != 0
    {
        return Err(PyValueError::new_err(
            "expected aligned native contiguous index buffers",
        ));
    }
    if keys.shape()[0] != requests.shape()[0] || keys.shape()[1] != rows.len() {
        return Ok(None);
    }
    let found = matches(
        keys.as_slice()?,
        rows.as_slice()?,
        requests.as_slice()?,
        keys.shape()[0],
        MAX_MATCHES,
    );
    Ok(found.map(|values| values.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn interleaved_lower_bounds_cover_every_insertion_position() {
        for n in 1..=257 {
            let keys: Vec<i64> = (0..n).map(|x| (x / 3) * 2).collect();
            for start in -2..=keys[n as usize - 1] + 2 {
                let q: [i64; LANES] = std::array::from_fn(|i| start + i as i64 - 3);
                assert_eq!(
                    lower_bounds(&keys, &q),
                    q.map(|value| keys.partition_point(|&k| k < value))
                );
            }
        }
        let keys = [i64::MIN, -10, -10, 0, i64::MAX];
        let rows = [1, 0, 4, 2, 3];
        for len in LANES..=3 * LANES {
            let mut req: Vec<i64> = keys.iter().rev().copied().cycle().take(len).collect();
            let expected: Vec<_> = req
                .iter()
                .flat_map(|k| {
                    keys.iter()
                        .zip(rows)
                        .filter_map(move |(v, r)| (v == k).then_some(r))
                })
                .collect();
            assert_eq!(
                matches(&keys, &rows, &req, 1, expected.len()),
                Some(expected)
            );
            for i in 0..len {
                let saved = req[i];
                req[i] = -9;
                assert_eq!(matches(&keys, &rows, &req, 1, 100), None);
                req[i] = saved;
            }
        }
    }

    #[test]
    fn all_tiny_sorted_indices_match_exhaustive_scan() {
        for n in 1..=6 {
            for i in 0..3_usize.pow(n) {
                let mut values: Vec<i64> = (0..n)
                    .map(|k| (i / 3_usize.pow(k) % 3) as i64 - 1)
                    .collect();
                let mut rows: Vec<i64> = (0..n as i64).collect();
                rows.sort_by_key(|&k| values[k as usize]);
                values.sort();
                for a in -2..=2 {
                    for b in -2..=2 {
                        let mut expected = Vec::new();
                        let mut complete = true;
                        for k in [a, b] {
                            let len = expected.len();
                            expected.extend(
                                values
                                    .iter()
                                    .zip(&rows)
                                    .filter_map(|(&value, &row)| (value == k).then_some(row)),
                            );
                            complete &= expected.len() != len;
                        }
                        assert_eq!(
                            matches(&values, &rows, &[a, b], 1, 12),
                            complete.then_some(expected)
                        );
                    }
                }
            }
        }
    }

    #[test]
    fn prefix_boundaries_and_multiplicity() {
        let keys = [i64::MIN, -2, -2, -2, i64::MAX, 1, 0, 1, 1, 1];
        let rows = [1, 3, 4, 0, 2];
        let req = [-2, i64::MAX, i64::MIN, -2, 1, 1, 1, 1];
        assert_eq!(
            matches(&keys, &rows, &req, 2, 6),
            Some(vec![4, 0, 2, 1, 4, 0])
        );
        assert_eq!(matches(&keys, &rows, &req, 2, 5), None);
        assert_eq!(matches(&keys, &rows, &[-2, 3], 2, 1), None);
    }

    #[test]
    fn invalid_index_or_shape_declines() {
        assert_eq!(matches(&[0, 1], &[0, 1], &[], 1, 1), Some(vec![]));
        for (keys, width) in [
            (vec![1, 0], 1),
            (vec![0, 0, 1, 0], 2),
            (vec![0, 0, 2, 2, 1, 0], 3),
            (vec![0], 1),
            (vec![0; 10], 5),
            (vec![], 0),
        ] {
            assert_eq!(matches(&keys, &[0, 1], &[0; 2], width, 3), None);
        }
        assert_eq!(matches(&[], &[], &[], 1, 1), None);
    }
}
