//! Stable positions for numeric and fixed-width byte columns, with no cached table state.
//! Keep Python's Column allocation and finalization separate from the permutation.

use crate::table::compact_run_starts;
use numpy::{
    PyArray1, PyArrayDescrMethods, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2,
    PyUntypedArrayMethods,
};
use pyo3::{exceptions::PyValueError, prelude::*};

pub(crate) const MAX_ROWS: usize = 32_000_000;
const LEAF: usize = 16;

// Stable most-significant-digit partitioning. Skip shared high bits again
// within each bucket. All comparisons use source row as the final tie break.
fn partition(keys: &[i64], rows: &mut [u32], spare: &mut [u32]) {
    if rows.len() <= LEAF {
        rows.sort_unstable_by_key(|&r| (keys[r as usize], r));
        return;
    }
    let first = keys[rows[0] as usize];
    let varying = rows
        .iter()
        .fold(0_u64, |mask, &r| mask | ((keys[r as usize] ^ first) as u64));
    if varying == 0 {
        return;
    }
    // If the sign bit varies, it is necessarily the highest varying bit.
    // The unsigned representation of (x ^ MIN) has the order of signed x.
    let shift = (64 - varying.leading_zeros()).saturating_sub(8);
    let digit = |r: u32| (((keys[r as usize] ^ i64::MIN) as u64 >> shift) & 255) as usize;
    let mut offsets = [0usize; 256];
    for &r in rows.iter() {
        offsets[digit(r)] += 1;
    }
    let mut next = 0;
    for offset in &mut offsets {
        let count = *offset;
        *offset = next;
        next += count;
    }
    for &r in rows.iter() {
        let pos = &mut offsets[digit(r)];
        spare[*pos] = r;
        *pos += 1;
    }
    // The cursors now point one past each bucket. At most eight levels
    // are needed, including the final pass at shift zero.
    if shift != 0 {
        let mut begin = 0;
        for end in offsets {
            if end - begin > 1 {
                partition(keys, &mut spare[begin..end], &mut rows[begin..end]);
            }
            begin = end;
        }
    }
    rows.copy_from_slice(spare);
}

pub(crate) fn permutation(keys: &[i64]) -> Vec<u32> {
    assert!(keys.len() <= MAX_ROWS);
    let mut rows: Vec<_> = (0..keys.len() as u32).collect();
    partition(keys, &mut rows, &mut vec![0; keys.len()]);
    rows
}

fn write_order(keys: &[i64], out: &mut [i64]) -> &'static str {
    if keys.windows(2).all(|p| p[0] <= p[1]) {
        for (i, row) in out.iter_mut().enumerate() {
            *row = i as i64;
        }
        return "ascending";
    }
    if let Some(starts) = compact_run_starts(keys.len(), |a, b| keys[a] == keys[b]) {
        let runs: Vec<_> = starts[..starts.len() - 1]
            .iter()
            .map(|&i| keys[i])
            .collect();
        let mut pos = 0;
        for j in permutation(&runs) {
            let j = j as usize;
            let start = starts[j];
            let len = starts[j + 1] - start;
            for (offset, row) in out[pos..pos + len].iter_mut().enumerate() {
                *row = (start + offset) as i64;
            }
            pos += len;
        }
        return "runs";
    }
    for (dst, i) in out.iter_mut().zip(permutation(keys)) {
        *dst = i64::from(i);
    }
    "radix"
}

// Transform IEEE encodings without executing any floating-point operations.
// The Python adapter sign-extends the raw binary32 bits to i64. Treat both
// zeros equally and all quiet NaNs as the last equivalence class. Decline
// signaling NaNs so that the reference remains responsible for FP effects.
fn float_key<const WIDTH: u32>(bits: i64) -> Option<i64> {
    let mask = if WIDTH == 32 {
        i32::MAX as i64
    } else {
        i64::MAX
    };
    let infinity = if WIDTH == 32 {
        0x7f80_0000
    } else {
        0x7ff0_0000_0000_0000
    };
    let quiet = if WIDTH == 32 { 1 << 22 } else { 1 << 51 };
    let mag = bits & mask;
    if mag > infinity {
        return (mag & quiet != 0).then_some(i64::MAX);
    }
    Some(if bits < 0 { -mag } else { mag })
}

#[pyfunction]
pub fn index_order<'py>(
    keys: PyReadonlyArray1<'py, i64>,
    output: &Bound<'py, PyArray1<i64>>,
    float_bits: u8,
) -> PyResult<Option<&'static str>> {
    if !keys.is_c_contiguous()
        || !output.is_c_contiguous()
        || keys.dtype().is_native_byteorder() != Some(true)
        || output.dtype().is_native_byteorder() != Some(true)
        || keys.data().align_offset(std::mem::align_of::<i64>()) != 0
        || output.data().align_offset(std::mem::align_of::<i64>()) != 0
    {
        return Err(PyValueError::new_err(
            "expected aligned contiguous native index arrays",
        ));
    }
    let n = keys.len();
    if n > MAX_ROWS || output.len() != n {
        return Ok(None);
    }
    // Also catch aliases with independent Python owners over the same bytes.
    if (keys.data() as usize).abs_diff(output.data() as usize) < n * std::mem::size_of::<i64>() {
        return Err(PyValueError::new_err("overlapping index arrays"));
    }
    let data = keys.as_slice()?;
    let transformed: Option<Vec<i64>> = match float_bits {
        0 => None,
        32 => {
            let Some(v) = data
                .iter()
                .map(|&b| i32::try_from(b).ok().and_then(|_| float_key::<32>(b)))
                .collect()
            else {
                return Ok(None);
            };
            Some(v)
        }
        64 => {
            let Some(v) = data.iter().copied().map(float_key::<64>).collect() else {
                return Ok(None);
            };
            Some(v)
        }
        _ => return Ok(None),
    };
    let mut dest = output.try_readwrite()?;
    let out = dest.as_slice_mut()?;
    Ok(Some(write_order(
        transformed.as_deref().unwrap_or(data),
        out,
    )))
}

// Only move a row past strictly greater keys. Bound the work on arbitrary
// input by charging one shift per row plus a small allowance for early ties.
// The caller discards this private scratch buffer on a decline.
fn byte_order(keys: numpy::ndarray::ArrayView2<'_, u8>, out: &mut [i64]) -> bool {
    let mut shifts = 0;
    for (i, key) in keys.outer_iter().enumerate() {
        let key = key.as_slice().unwrap(); // unit inner stride checked at entry
        let mut pos = i;
        while pos > 0 {
            let prev = out[pos - 1];
            if keys.row(prev as usize).as_slice().unwrap() <= key {
                break;
            }
            shifts += 1;
            if shifts > i + 64 {
                return false;
            }
            out[pos] = prev;
            pos -= 1;
        }
        out[pos] = i as i64;
    }
    true
}

#[pyfunction]
pub fn index_byte_order<'py>(
    keys: PyReadonlyArray2<'py, u8>,
    output: &Bound<'py, PyArray1<i64>>,
) -> PyResult<bool> {
    let n = keys.shape()[0];
    let width = keys.shape()[1];
    let stride = keys.strides()[0];
    if !(1..=MAX_ROWS).contains(&n)
        || !(1..=64).contains(&width)
        || !(width as isize..=4096).contains(&stride)
        || keys.strides()[1] != 1
        || output.len() != n
    {
        return Ok(false);
    }
    if !output.is_c_contiguous()
        || output.dtype().is_native_byteorder() != Some(true)
        || output.data().align_offset(std::mem::align_of::<i64>()) != 0
    {
        return Err(PyValueError::new_err(
            "expected aligned contiguous native index output",
        ));
    }
    // Include gaps between fields in the overlap check. Distinct buffer
    // owners can expose the same allocation to NumPy.
    let start = keys.data() as usize;
    let dest = output.data() as usize;
    let Some(span) = n
        .checked_mul(stride as usize)
        .filter(|&v| v <= isize::MAX as usize)
    else {
        return Ok(false);
    };
    if dest < start.saturating_add(span - stride as usize + width)
        && start < dest.saturating_add(n * std::mem::size_of::<i64>())
    {
        return Err(PyValueError::new_err("overlapping index arrays"));
    }
    let mut result = output.try_readwrite()?;
    Ok(byte_order(keys.as_array(), result.as_slice_mut()?))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn stable_bytes_exhaustive() {
        use numpy::ndarray::Array2;
        // Three prefix-related keys with padding, embedded zero and high bit.
        let alphabet = [[0, 0, 0], [0, 0, 255], [128, 0, 0]];
        for n in 1..=9 {
            for mut v in 0..3usize.pow(n as u32) {
                let mut data = Array2::zeros((n, 3));
                for mut row in data.outer_iter_mut() {
                    row.as_slice_mut()
                        .unwrap()
                        .copy_from_slice(&alphabet[v % 3]);
                    v /= 3;
                }
                let mut out = vec![-1; n];
                assert!(byte_order(data.view(), &mut out));
                let mut expected: Vec<_> = (0..n as i64).collect();
                expected.sort_by_key(|&i| [data[(i as usize, 0)], data[(i as usize, 2)]]);
                assert_eq!(out, expected);
            }
        }
    }

    #[test]
    fn byte_shift_limit() {
        use numpy::ndarray::Array2;
        for extra in [0, 1] {
            // Twelve reversed rows require 66 shifts. Inserting row
            // 12 past ten more equals its budget. Eleven exceeds it.
            let mut a: Vec<_> = (1u8..=12).rev().collect();
            a.push(2 - extra);
            let data = Array2::from_shape_vec((a.len(), 1), a).unwrap();
            assert_eq!(
                byte_order(data.view(), &mut vec![0; data.nrows()]),
                extra == 0
            );
        }
        let data = Array2::from_shape_fn((1000, 1), |(i, _)| (255 - i % 256) as u8);
        assert!(!byte_order(data.view(), &mut vec![0; data.nrows()]));
    }

    fn check(keys: &[i64]) -> &'static str {
        let mut actual = vec![-1; keys.len()];
        let route = write_order(keys, &mut actual);
        let mut expected: Vec<_> = (0..keys.len() as i64).collect();
        expected.sort_by_key(|&row| keys[row as usize]);
        assert_eq!(actual, expected);
        route
    }

    #[test]
    fn every_small_word_and_tie_placement() {
        for n in 0..=8 {
            for pattern in 0..3_usize.pow(n) {
                let values: Vec<_> = (0..n)
                    .map(|j| [i64::MIN, 0, i64::MAX][(pattern / 3_usize.pow(j)) % 3])
                    .collect();
                check(&values);
            }
        }
    }

    #[test]
    fn variable_common_prefixes_signs_and_leaf_boundaries() {
        let mut value = 91_u64;
        for bits in 0..=64 {
            let mask = u64::MAX.checked_shr(64 - bits).unwrap_or(0);
            for n in [15, 16, 17, 255, 256, 257, 2051] {
                let keys: Vec<_> = (0..n)
                    .map(|_| {
                        value = value.wrapping_mul(6364136223846793005).wrapping_add(1);
                        ((value & mask) ^ 0x8877_6655_4433_2211) as i64
                    })
                    .collect();
                check(&keys);
            }
        }
    }

    #[test]
    fn disjoint_equal_spans_preserve_the_row_tie_break() {
        let v: Vec<_> = (0..1201)
            .flat_map(|i| std::iter::repeat((i % 113) - 40).take(48 + i as usize % 21))
            .collect();
        assert_eq!(check(&v), "runs");
        assert_eq!(check(&vec![i64::MIN; 10000]), "ascending");
        assert_eq!(check(&(0..4096).rev().collect::<Vec<_>>()), "radix");
    }

    #[test]
    fn ieee_ranks_handle_signed_zero_infinities_and_nan_classes() {
        for bits in [0i64, i64::MIN] {
            assert_eq!(float_key::<64>(bits), Some(0));
        }
        for bits in [0i64, i32::MIN as i64] {
            assert_eq!(float_key::<32>(bits), Some(0));
        }
        assert_eq!(float_key::<32>(0x7f80_0001), None);
        assert_eq!(float_key::<64>(0x7ff0_0000_0000_0001), None);
        let words = [
            f64::NEG_INFINITY,
            -1.0,
            -f64::from_bits(1),
            0.0,
            f64::from_bits(1),
            1.0,
            f64::INFINITY,
            -f64::NAN,
        ];
        let ranks = words.map(|v| float_key::<64>(v.to_bits() as i64).unwrap());
        assert!(ranks.windows(2).all(|p| p[0] < p[1]));
    }
}
