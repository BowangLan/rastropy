//! Integer, ASCII and Time matches in an existing Astropy SortedArray. Integer columns are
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
            let first = if col == 0 && j < count - count % LANES {
                if j % LANES == 0 {
                    starts = lower_bounds(&keys[..n], &requests[j..j + LANES]);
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

// A byte string or little-endian UCS-4 row, padded only at the right.
// ASCII leaves the sign bit of every big-endian word clear. Compare the
// resulting columns with the existing exact integer prefix search.
fn ascii_words(data: &[u8], stride: usize, unicode: bool, width: usize) -> Option<Vec<i64>> {
    let unit = if unicode { 4 } else { 1 };
    if !(1..=MAX_WIDTH).contains(&width)
        || stride == 0
        || stride % unit != 0
        || stride / unit > width * 8
        || data.len() % stride != 0
    {
        return None;
    }
    let count = data.len() / stride;
    let cells = count.checked_mul(width)?;
    if cells > MAX_CELLS {
        return None;
    }
    let mut words = Vec::new();
    words.try_reserve_exact(cells).ok()?;
    words.resize(cells, 0);
    for (i, row) in data.chunks_exact(stride).enumerate() {
        let mut scratch = [0; MAX_WIDTH * 8];
        let text = &mut scratch[..stride / unit];
        if unicode {
            for (dest, bytes) in text.iter_mut().zip(row.chunks_exact(4)) {
                if bytes[1..] != [0; 3] {
                    return None;
                }
                *dest = bytes[0];
            }
        } else {
            text.copy_from_slice(row);
        }
        if !text.is_ascii() {
            return None;
        }
        if let Some(zero) = text.iter().position(|&b| b == 0) {
            if text[zero..].iter().any(|&b| b != 0) {
                return None;
            }
        }
        for (k, block) in scratch.chunks_exact(8).take(width).enumerate() {
            words[k * count + i] = i64::from_be_bytes(block.try_into().ok()?);
        }
    }
    Some(words)
}

// Dense, equal-width requests can index each distinct sorted run once.
// Bytes are borrowed directly from FITS. For Unicode, validate the complete
// little-endian UCS-4 code units before narrowing. No string normalization.
fn ascii_bytes(data: &[u8], unicode: bool, width: usize) -> Option<std::borrow::Cow<'_, [u8]>> {
    use std::borrow::Cow;
    let bytes = if unicode {
        if data.len() % 4 != 0 {
            return None;
        }
        let mut text = Vec::new();
        text.try_reserve_exact(data.len() / 4).ok()?;
        // One destination byte per complete little-endian code unit. The
        // reduction validates every high bit before any bytes are exposed.
        // Keep the loop free of variable-sized appends so LLVM can vectorize.
        text.resize(data.len() / 4, 0);
        let mut bad = 0u32;
        for (dst, unit) in text.iter_mut().zip(data.chunks_exact(4)) {
            let bits = u32::from_le_bytes(unit.try_into().ok()?);
            *dst = bits as u8;
            bad |= bits;
        }
        if bad > 0x7f {
            return None;
        }
        Cow::Owned(text)
    } else {
        if !data.is_ascii() {
            return None;
        }
        Cow::Borrowed(data)
    };
    if bytes.contains(&0)
        && bytes.chunks_exact(width).any(|row| {
            row.iter()
                .position(|&v| v == 0)
                .is_some_and(|i| row[i..].iter().any(|&v| v != 0))
        })
    {
        return None;
    }
    Some(bytes)
}

// Hashes only select a starting bucket. Every hit compares the full row.
// Overlap the last word with its predecessor to avoid reading any padding
// beyond the row for widths that aren't multiples of eight.
fn name_bucket(name: &[u8], mask: usize) -> usize {
    fn word(bytes: &[u8]) -> u64 {
        u64::from_le_bytes(bytes[..8].try_into().unwrap())
    }
    let mut hash = word(name);
    if name.len() > 16 {
        hash ^= word(&name[8..]).rotate_left(19);
    }
    if name.len() > 24 {
        hash ^= word(&name[16..]).rotate_left(37);
    }
    hash ^= word(&name[name.len() - 8..]).rotate_left(53);
    hash = (hash ^ (hash >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
    hash = (hash ^ (hash >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
    ((hash ^ (hash >> 31)) as usize) & mask
}

fn dense_names(
    keys: &[u8],
    rows: &[i64],
    queries: &[u8],
    width: usize,
    budget: usize,
) -> Option<Vec<i64>> {
    const PROBES: usize = 48;
    if !(8..=32).contains(&width)
        || rows.is_empty()
        || rows.len() > MAX_CELLS / width.div_ceil(8)
        || keys.len() != width * rows.len()
        || queries.len() % width != 0
    {
        return None;
    }
    let count = queries.len() / width;
    if count > MAX_REQUESTS || count > budget || count * 8 < rows.len() || count < 64 {
        return None;
    }
    // At most 2^23 eight-byte entries, independent of duplicate expansion.
    // A sparse or collision-heavy workload returns to the ordered search.
    let size = (2 * rows.len()).min(4 * count).next_power_of_two();
    let mask = size - 1;
    let mut buckets = Vec::new();
    buckets.try_reserve_exact(size).ok()?;
    buckets.resize(size, (0u32, 0u32));
    let mut start = 0;
    while start < rows.len() {
        let key = &keys[start * width..(start + 1) * width];
        let mut end = start + 1;
        while end < rows.len() {
            let next = &keys[end * width..(end + 1) * width];
            match next.cmp(key) {
                std::cmp::Ordering::Less => return None,
                std::cmp::Ordering::Greater => break,
                std::cmp::Ordering::Equal => end += 1,
            }
        }
        let hash = name_bucket(key, mask);
        let slot = (0..PROBES)
            .map(|n| (hash + n) & mask)
            .find(|&i| buckets[i].1 == 0)?;
        buckets[slot] = (start as u32, end as u32);
        start = end;
    }
    let mut out = Vec::new();
    out.try_reserve_exact(count).ok()?;
    for query in queries.chunks_exact(width) {
        let hash = name_bucket(query, mask);
        let mut found = false;
        for n in 0..PROBES {
            let (lo, hi) = buckets[(hash + n) & mask];
            if hi == 0 {
                return None;
            }
            let (lo, hi) = (lo as usize, hi as usize);
            if &keys[lo * width..(lo + 1) * width] == query {
                if hi - lo > budget - out.len() {
                    return None;
                }
                out.try_reserve(hi - lo).ok()?;
                out.extend_from_slice(&rows[lo..hi]);
                found = true;
                break;
            }
        }
        if !found {
            return None;
        }
    }
    Some(out)
}

#[pyfunction]
#[pyo3(signature = (keys, rows, requests, key_unicode, request_unicode, *, runs_only=false))]
pub fn index_lookup_ascii<'py>(
    py: Python<'py>,
    keys: PyReadonlyArray2<'py, u8>,
    rows: PyReadonlyArray1<'py, i64>,
    requests: PyReadonlyArray2<'py, u8>,
    key_unicode: bool,
    request_unicode: bool,
    runs_only: bool,
) -> PyResult<Option<Bound<'py, PyArray1<i64>>>> {
    if !keys.is_c_contiguous()
        || !rows.is_c_contiguous()
        || !requests.is_c_contiguous()
        || rows.dtype().is_native_byteorder() != Some(true)
        || rows.data().align_offset(std::mem::align_of::<i64>()) != 0
    {
        return Err(PyValueError::new_err(
            "expected aligned native contiguous index buffers",
        ));
    }
    let stride = keys.shape()[1];
    let width = stride.div_ceil(if key_unicode { 32 } else { 8 });
    if rows.is_empty()
        || keys.shape()[0] != rows.len()
        || requests.shape()[0] > MAX_REQUESTS
        || !(1..=MAX_WIDTH).contains(&width)
    {
        return Ok(None);
    }
    if runs_only {
        let chars = stride / if key_unicode { 4 } else { 1 };
        let count = requests.shape()[0];
        let qstride = chars * if request_unicode { 4 } else { 1 };
        if !(8..=32).contains(&chars)
            || (key_unicode && stride % 4 != 0)
            || requests.shape()[1] != qstride
            || rows.len() > MAX_CELLS / width
            || count < 64
            || count * 8 < rows.len()
        {
            return Ok(None);
        }
        let Some(k) = ascii_bytes(keys.as_slice()?, key_unicode, chars) else {
            return Ok(None);
        };
        let Some(q) = ascii_bytes(requests.as_slice()?, request_unicode, chars) else {
            return Ok(None);
        };
        let hits = dense_names(&k, rows.as_slice()?, &q, chars, MAX_MATCHES);
        return Ok(hits.map(|values| values.into_pyarray(py)));
    }
    let Some(q) = ascii_words(
        requests.as_slice()?,
        requests.shape()[1],
        request_unicode,
        width,
    ) else {
        return Ok(None);
    };
    let Some(k) = ascii_words(keys.as_slice()?, stride, key_unicode, width) else {
        return Ok(None);
    };
    let found = matches(&k, rows.as_slice()?, &q, width, MAX_MATCHES);
    Ok(found.map(|values| values.into_pyarray(py)))
}

// NumPy's stable lexsort keeps every position if these precise pairs are
// already in nondecreasing order. Do not replace the rounded high part and
// remainder by (day, fraction) or assume that time stamps are unique.
fn ordered_times(days: &[f64], fractions: &[f64]) -> bool {
    let mut previous = (f64::NEG_INFINITY, 0.0);
    for (&a, &b) in days.iter().zip(fractions) {
        let high = a + b;
        let low = (a - high) + b;
        if !high.is_finite() || !low.is_finite() || (high, low) < previous {
            return false;
        }
        previous = (high, low);
    }
    true
}

#[pyfunction]
pub fn time_index_ordered(
    days: PyReadonlyArray1<'_, f64>,
    fractions: PyReadonlyArray1<'_, f64>,
) -> PyResult<Option<bool>> {
    if !days.is_c_contiguous()
        || !fractions.is_c_contiguous()
        || days.dtype().is_native_byteorder() != Some(true)
        || fractions.dtype().is_native_byteorder() != Some(true)
        || days.data().align_offset(std::mem::align_of::<f64>()) != 0
        || fractions.data().align_offset(std::mem::align_of::<f64>()) != 0
        || days.len() != fractions.len()
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    Ok(Some(ordered_times(days.as_slice()?, fractions.as_slice()?)))
}

// Reproduce Time._time_comparison with the query on the left. In particular,
// JD + fraction rounded to a single double is NOT a suitable search key.
fn distance(q: &[f64], day: f64, fraction: f64) -> Option<f64> {
    let d = (q[0] - day) + (q[1] - fraction);
    d.is_finite().then_some(d)
}

// Use Astropy's precise midpoints for both searches. There is no preprocessing
// pass over the index, even when looking up one value in a very long exposure log.
fn bounds(days: &[f64], fractions: &[f64], q: &[f64]) -> Option<[i64; 2]> {
    let search = |right: bool| {
        let (mut lo, mut hi) = (0, days.len());
        while lo < hi {
            let m = lo + (hi - lo) / 2;
            let delta = distance(q, days[m], fractions[m])?;
            if delta > 0.0 || (right && delta == 0.0) {
                lo = m + 1;
            } else {
                hi = m;
            }
        }
        Some(lo)
    };
    let lo = search(false)?;
    let hi = search(true)?;
    if hi < lo || (lo < days.len() && (distance(q, days[lo], fractions[lo])? == 0.0) != (hi > lo)) {
        return None;
    }
    Some([lo as i64, hi as i64])
}

#[pyfunction]
pub fn time_index_bounds<'py>(
    py: Python<'py>,
    days: PyReadonlyArray1<'py, f64>,
    fractions: PyReadonlyArray1<'py, f64>,
    queries: PyReadonlyArray2<'py, f64>,
) -> PyResult<Option<Bound<'py, PyArray1<i64>>>> {
    if !days.is_c_contiguous()
        || !fractions.is_c_contiguous()
        || !queries.is_c_contiguous()
        || days.dtype().is_native_byteorder() != Some(true)
        || fractions.dtype().is_native_byteorder() != Some(true)
        || queries.dtype().is_native_byteorder() != Some(true)
        || days.data().align_offset(std::mem::align_of::<f64>()) != 0
        || fractions.data().align_offset(std::mem::align_of::<f64>()) != 0
        || queries.data().align_offset(std::mem::align_of::<f64>()) != 0
        || days.len() != fractions.len()
        || queries.shape()[1] != 2
        || queries.shape()[0] > MAX_REQUESTS
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    let (days, fractions) = (days.as_slice()?, fractions.as_slice()?);
    let mut out = Vec::new();
    if out.try_reserve_exact(queries.len()).is_err() {
        return Ok(None);
    }
    for pair in queries.as_slice()?.chunks_exact(2) {
        let Some(span) = bounds(days, fractions, pair) else {
            return Ok(None);
        };
        out.extend_from_slice(&span);
    }
    Ok(Some(out.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn runs_match_ordered_search_for_every_width_and_run_boundary() {
        for width in 8..=32 {
            // Equal prefixes, end differences, all ways to split
            // the three nonempty runs, including singleton runs.
            for n1 in 1..=7 {
                for n2 in 1..=8 - n1 {
                    let n3 = 9 - n1 - n2;
                    let mut keys = Vec::new();
                    let mut query = Vec::new();
                    for (i, n) in [n1, n2, n3].into_iter().enumerate() {
                        for _ in 0..n {
                            keys.extend(vec![b'a'; width - 1]);
                            keys.push(b'0' + i as u8);
                        }
                    }
                    let labels: Vec<_> = (0..9).rev().collect();
                    for i in 0..67 {
                        query.extend(vec![b'a'; width - 1]);
                        query.push(b'0' + (2 - i % 3) as u8);
                    }
                    let cols = width.div_ceil(8);
                    let k = ascii_words(&keys, width, false, cols).unwrap();
                    let q = ascii_words(&query, width, false, cols).unwrap();
                    let expected = matches(&k, &labels, &q, cols, MAX_MATCHES).unwrap();
                    assert_eq!(
                        dense_names(&keys, &labels, &query, width, expected.len()).unwrap(),
                        expected
                    );
                    assert!(
                        dense_names(&keys, &labels, &query, width, expected.len() - 1).is_none()
                    );
                    let wide: Vec<_> = query
                        .iter()
                        .flat_map(|&x| (x as u32).to_le_bytes())
                        .collect();
                    assert_eq!(&*ascii_bytes(&wide, true, width).unwrap(), query.as_slice());
                    *query.last_mut().unwrap() = b'9';
                    assert!(dense_names(&keys, &labels, &query, width, MAX_MATCHES).is_none());
                }
            }
        }
    }

    #[test]
    fn unrelated_names_with_identical_buckets_wrap_and_decline_safely() {
        let keys: Vec<_> = (0..200_000)
            .map(|i| format!("{i:08}"))
            .filter(|s| name_bucket(s.as_bytes(), 127) == 126)
            .take(49)
            .flat_map(String::into_bytes)
            .collect();
        assert_eq!(keys.len(), 49 * 8);
        let rows: Vec<i64> = (0..49).collect();
        let request = keys[47 * 8..48 * 8].repeat(64);
        assert_eq!(
            dense_names(&keys[..48 * 8], &rows[..48], &request, 8, 64),
            Some(vec![47; 64])
        );
        assert_eq!(dense_names(&keys, &rows, &request, 8, 64), None);
    }

    #[test]
    fn little_endian_ascii_all_tail_lengths_and_high_bits() {
        for width in 8..=32 {
            for n in [1, 2, 3, 30, 31, 32, 33, 127, 128, 129] {
                let mut bytes: Vec<u8> = (0..width * n).map(|i| (i % 127 + 1) as u8).collect();
                *bytes.last_mut().unwrap() = 0;
                let mut units: Vec<_> = bytes
                    .iter()
                    .flat_map(|&v| u32::from(v).to_le_bytes())
                    .collect();
                assert_eq!(&*ascii_bytes(&units, true, width).unwrap(), &bytes);
                let end = units.len() - 4;
                for bit in 7..32 {
                    units[end + bit / 8] = 1 << (bit % 8);
                    assert!(ascii_bytes(&units, true, width).is_none());
                    units[end + bit / 8] = 0;
                }
                assert!(ascii_bytes(&units[1..], true, width).is_none());
            }
        }
    }

    #[test]
    fn dense_name_admission_and_rejection() {
        for pos in 0..57 {
            let mut data = vec![0u8; 57 * 4];
            for kind in [0x80, 0x141, 0x10000, 0x01000000] {
                data[4 * pos..4 * pos + 4].copy_from_slice(&(kind as u32).to_le_bytes());
                assert!(ascii_bytes(&data, true, 19).is_none());
            }
        }
        let keys = b"aaaaaaabaaaaaaaa";
        let q = b"aaaaaaaa".repeat(64);
        assert!(dense_names(keys, &[0, 1], &q, 8, 64).is_none());
        assert!(dense_names(&q, &[1; 64], &q, 8, 4095).is_none());
        assert!(dense_names(&q, &[1; 64], &q, 8, 4096).is_some());
        assert!(ascii_bytes(b"abc\0\0\0\0d", false, 8).is_none());
        assert!(ascii_bytes(b"abc\0\0\0\0\0", false, 8).is_some());
    }

    #[test]
    fn padded_ascii_columns() {
        for len in 1..=32 {
            let mut bytes = vec![0; len * 3];
            bytes[len] = b'!';
            bytes[2 * len..].fill(b'!');
            bytes[3 * len - 1] = 127;
            let unicode: Vec<_> = bytes.iter().flat_map(|&v| [v, 0, 0, 0]).collect();
            let width = len.div_ceil(8);
            let words = ascii_words(&bytes, len, false, width).unwrap();
            assert_eq!(
                ascii_words(&unicode, len * 4, true, width),
                Some(words.clone())
            );
            assert_eq!(
                matches(&words, &[1, 5, 4], &words, width, 3),
                Some(vec![1, 5, 4])
            );
        }
        for bad in [&b"x\0y"[..], b"\x80", b"\xff\x00"] {
            assert_eq!(ascii_words(bad, bad.len(), false, 1), None);
        }
        assert_eq!(ascii_words(b"x\0\0\x01", 4, true, 1), None);
        assert_eq!(ascii_words(b"x", 1, true, 1), None);
        assert_eq!(ascii_words(&[0; 33], 33, false, 4), None);
        assert_eq!(ascii_words(&[], 0, false, 1), None);
    }

    #[test]
    fn ordered_epochs_require_the_residual_and_finite_parts() {
        let d = 2454833.;
        let days = [d, d, d, d, d + 1.];
        assert!(ordered_times(&days, &[-1e-13, -0., 0., 0.5, -0.5]));
        assert!(!ordered_times(&days, &[1e-13, -0., 0., 0.5, -0.5]));
        for invalid in [f64::NAN, f64::INFINITY, f64::NEG_INFINITY] {
            assert!(!ordered_times(&[d], &[invalid]));
        }
    }

    #[test]
    fn split_dates_preserve_sub_ulp_order_and_equal_noons() {
        let jd = 2454833.;
        let tiny = 1e-13;
        let days = [jd, jd, jd, jd, jd + 1.];
        let parts = [-tiny, -0., tiny, 0.5, -0.5];
        assert_eq!(jd + tiny, jd);
        assert_eq!(bounds(&days, &parts, &[jd, tiny]), Some([2, 3]));
        assert_eq!(bounds(&days, &parts, &[jd, 0.]), Some([1, 2]));
        assert_eq!(bounds(&days, &parts, &[jd, 0.5]), Some([3, 5]));
        assert_eq!(bounds(&days, &parts, &[jd, 0.2]), Some([3, 3]));
        assert_eq!(bounds(&days, &parts, &[jd, f64::NAN]), None);
    }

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
