//! Indirect lexicographic sorting of ordinary numeric catalog columns.
//! Never read an unaligned typed value. Each source is a read-only byte view.
use crate::{table::radix_encoded_column, table_duplicates::structured_order};
use numpy::{PyArray1, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::{exceptions::PyValueError, prelude::*};
use std::cmp::Ordering;

#[derive(Copy, Clone)]
struct Field<'a> {
    bytes: &'a [u8],
    kind: u8,
    width: usize,
    big: bool,
}

impl<'a> Field<'a> {
    fn parse(bytes: &'a [u8], dtype: &str) -> Option<Self> {
        let &[endian, kind, size] = dtype.as_bytes() else {
            return None;
        };
        let width = size.checked_sub(b'0')? as usize;
        if !(match kind {
            b'u' | b'i' => matches!(width, 1 | 2 | 4 | 8),
            b'b' => width == 1,
            b'f' => matches!(width, 4 | 8),
            _ => false,
        }) || !(match endian {
            b'|' => width == 1,
            b'<' | b'>' => width > 1,
            _ => false,
        }) || bytes.len() % width != 0
        {
            return None;
        }
        Some(Self {
            bytes,
            kind,
            width,
            big: endian == b'>',
        })
    }

    #[inline]
    fn bits(self, i: usize) -> u64 {
        let pos = self.width * i;
        let b = &self.bytes[pos..pos + self.width];
        match (self.width, self.big) {
            (1, _) => b[0] as u64,
            (2, false) => u16::from_le_bytes(b.try_into().unwrap()) as u64,
            (2, true) => u16::from_be_bytes(b.try_into().unwrap()) as u64,
            (4, false) => u32::from_le_bytes(b.try_into().unwrap()) as u64,
            (4, true) => u32::from_be_bytes(b.try_into().unwrap()) as u64,
            (8, false) => u64::from_le_bytes(b.try_into().unwrap()),
            (8, true) => u64::from_be_bytes(b.try_into().unwrap()),
            _ => unreachable!(),
        }
    }

    fn valid(self) -> bool {
        match self.kind {
            b'b' => self.bytes.iter().all(|x| *x <= 1),
            b'f' => {
                let (sign, infinity, quiet) = if self.width == 8 {
                    (1u64 << 63, 0x7ff0_0000_0000_0000, 1u64 << 51)
                } else {
                    (1u64 << 31, 0x7f80_0000, 1u64 << 22)
                };
                !(0..self.len()).any(|i| {
                    let a = self.bits(i) & (sign - 1);
                    a > infinity && a & quiet == 0
                })
            }
            _ => true,
        }
    }

    fn len(self) -> usize {
        self.bytes.len() / self.width
    }

    #[inline]
    fn key(self, i: usize) -> u64 {
        let bits = self.bits(i);
        let sign = 1u64 << (8 * self.width - 1);
        match self.kind {
            b'i' => bits ^ sign,
            b'f' => {
                // NumPy's real order equates signed zeros and puts every NaN
                // in a single class above +inf. No float casts or arithmetic.
                let abs = bits & (sign - 1);
                let infinity = if self.width == 8 {
                    0x7ff0_0000_0000_0000
                } else {
                    0x7f80_0000
                };
                if abs > infinity {
                    u64::MAX
                } else if abs == 0 {
                    sign
                } else if bits & sign == 0 {
                    bits ^ sign
                } else {
                    !bits & (sign - 1)
                }
            }
            _ => bits,
        }
    }
}

#[derive(Clone, Copy, PartialEq)]
enum Method {
    Stable,
    Quick,
}

#[inline]
fn compare(keys: &[Field<'_>], i: usize, j: usize) -> Ordering {
    for &k in keys {
        let result = k.key(i).cmp(&k.key(j));
        if result != Ordering::Equal {
            return result;
        }
    }
    Ordering::Equal
}

#[inline]
fn ordered(keys: &[Field<'_>], previous: usize, current: usize, stable: bool) -> bool {
    match compare(keys, previous, current) {
        Ordering::Less => true,
        Ordering::Equal => stable,
        Ordering::Greater => false,
    }
}

// This is an exact property test on all rows. There is no assumption that
// observation epochs are sorted or that an object occurs in just one run.
fn spans(keys: &[Field<'_>], stable: bool, out: &mut [isize]) -> bool {
    let n = out.len();
    if n == 0 {
        return true;
    }
    let mut starts = Vec::with_capacity(n / 32 + 1);
    let mut last = keys[0].key(0);
    let mut monotone = true;
    starts.push(0);
    for i in 1..n {
        let v = keys[0].key(i);
        if v == last {
            if !ordered(&keys[1..], i - 1, i, stable) {
                return false;
            }
        } else {
            monotone &= last < v;
            if starts.len() <= n / 4 {
                starts.push(i);
            } else if !monotone {
                return false;
            }
            last = v;
        }
    }
    expand(keys, stable, out, starts, monotone)
}

// A common time series layout has an i64/u64 identifier and a nonnegative
// f64 epoch. Validate and compare both in one sequential pass. An unsigned
// integer comparison orders the nonnegative finite bit patterns exactly.
// Any declined layout still goes through the full floating-point checks.
fn chronological(keys: &[Field<'_>], stable: bool, out: &mut [isize]) -> bool {
    let &[id, time] = keys else {
        return false;
    };
    if id.width != 8
        || !matches!(id.kind, b'i' | b'u')
        || id.big
        || time.width != 8
        || time.kind != b'f'
        || time.big
        || out.is_empty()
    {
        return false;
    }
    let sign = if id.kind == b'i' { 1 << 63 } else { 0 };
    let mut starts = Vec::with_capacity(out.len() / 16 + 1);
    let mut monotone = true;
    let (mut last, mut previous) = (0, 0);
    let ids = id.bytes.chunks_exact(8);
    let epochs = time.bytes.chunks_exact(8);
    for (i, (a, b)) in ids.zip(epochs).enumerate() {
        let v = u64::from_le_bytes(a.try_into().unwrap()) ^ sign;
        let t = u64::from_le_bytes(b.try_into().unwrap());
        if t >= 0x7ff0_0000_0000_0000 {
            return false;
        }
        if i == 0 || v != last {
            if starts.len() >= out.len() / 4 {
                return false;
            }
            starts.push(i);
            monotone &= i == 0 || last < v;
            last = v;
        } else if t < previous || (!stable && t == previous) {
            return false;
        }
        previous = t;
    }
    expand(keys, stable, out, starts, monotone)
}

fn expand(
    keys: &[Field<'_>],
    stable: bool,
    out: &mut [isize],
    mut starts: Vec<usize>,
    monotone: bool,
) -> bool {
    let n = out.len();
    if monotone {
        for (i, dst) in out.iter_mut().enumerate() {
            *dst = i as isize;
        }
        return true;
    }
    if starts.len() > n / 4 {
        return false;
    }
    let values: Vec<_> = starts.iter().map(|&i| keys[0].key(i)).collect();
    let mut order: Vec<_> = (0..starts.len()).collect();
    radix_encoded_column(&values, &mut order, &mut vec![0; starts.len()]);
    starts.push(n);
    // A key might recur in disjoint runs. Check secondary keys across
    // their new boundary before publishing any output.
    for pair in order.windows(2) {
        let (a, b) = (pair[0], pair[1]);
        if values[a] == values[b] && !ordered(&keys[1..], starts[a + 1] - 1, starts[b], stable) {
            return false;
        }
    }
    let mut at = 0;
    for k in order {
        let lo = starts[k];
        let len = starts[k + 1] - lo;
        for (j, dst) in out[at..at + len].iter_mut().enumerate() {
            *dst = (lo + j) as isize;
        }
        at += len;
    }
    true
}

fn general(keys: &[Field<'_>], method: Method, out: &mut [isize]) -> &'static str {
    let n = out.len();
    let mut order: Vec<_> = (0..n).collect();
    let mut scratch = vec![0; n];
    let mut words = vec![0; n];
    for &field in keys.iter().rev() {
        for (i, word) in words.iter_mut().enumerate() {
            *word = field.key(i);
        }
        radix_encoded_column(&words, &mut order, &mut scratch);
    }
    drop(scratch);
    let mut path = "radix";
    if method != Method::Stable && n > 1 {
        // The stable permutation is final if the order is unique. For
        // equal records encode their equivalence classes in input order,
        // then restart NumPy's generic algorithm from the identity order.
        let mut rank = 0;
        words[order[0]] = 0;
        for pair in order.windows(2) {
            rank += (compare(keys, pair[0], pair[1]) != Ordering::Equal) as u64;
            words[pair[1]] = rank;
        }
        if rank + 1 < n as u64 {
            drop(order);
            order = structured_order(&words);
            path = "ranked";
        }
    }
    for (dst, index) in out.iter_mut().zip(order) {
        *dst = index as isize;
    }
    path
}

type ResultOrder<'py> = Option<(Bound<'py, PyArray1<isize>>, &'static str)>;

#[pyfunction]
pub fn table_argsort<'py>(
    py: Python<'py>,
    columns: Vec<(PyReadonlyArray1<'py, u8>, String)>,
    kind: &str,
) -> PyResult<ResultOrder<'py>> {
    if !(1..=8).contains(&columns.len()) {
        return Err(PyValueError::new_err(
            "expected one to eight numeric sort keys",
        ));
    }
    let method = match kind {
        "stable" | "mergesort" => Method::Stable,
        // NumPy 2.5.5 PyArray_ArgSort clears _NPY_SORT_HEAPSORT before
        // selecting the generic implementation (item_selection.c).
        "quicksort" | "heapsort" => Method::Quick,
        _ => return Err(PyValueError::new_err("invalid structured sort kind")),
    };
    let mut keys = Vec::with_capacity(columns.len());
    for (column, dtype) in &columns {
        if !column.is_c_contiguous() {
            return Err(PyValueError::new_err("expected contiguous key bytes"));
        }
        let field = Field::parse(column.as_slice()?, dtype)
            .ok_or_else(|| PyValueError::new_err("invalid key dtype or byte length"))?;
        keys.push(field);
    }
    let n = keys[0].len();
    if keys.iter().any(|k| k.len() != n) {
        return Err(PyValueError::new_err("mismatched key lengths"));
    }
    if n > 32_000_000 || !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(None);
    }
    let output = PyArray1::<isize>::zeros(py, n, false);
    let path = {
        let mut write = output.try_readwrite()?;
        let out = write.as_slice_mut()?;
        let stable = method == Method::Stable;
        if chronological(&keys, stable, out) {
            "chronological"
        } else if keys.iter().any(|k| !k.valid()) {
            return Ok(None);
        } else if spans(&keys, stable, out) {
            "runs"
        } else {
            general(&keys, method, out)
        }
    };
    Ok(Some((output, path)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn float_keys() {
        for tag in ["<f4", ">f4", "<f8", ">f8"] {
            let mut bytes = Vec::new();
            for x in [
                f64::NEG_INFINITY,
                -3.,
                -1.,
                -0.,
                0.,
                f64::from_bits(1),
                1.,
                f64::INFINITY,
                -f64::NAN,
                f64::NAN,
            ] {
                let mut word = if tag.ends_with('8') {
                    x.to_le_bytes().to_vec()
                } else {
                    (x as f32).to_le_bytes().to_vec()
                };
                if tag.starts_with('>') {
                    word.reverse();
                }
                bytes.extend(word);
            }
            let k = Field::parse(&bytes, tag).unwrap();
            assert!(k.valid());
            assert_eq!(k.key(3), k.key(4));
            assert_eq!(k.key(8), k.key(9));
            assert!((1..k.len()).all(|i| k.key(i - 1) <= k.key(i)));
        }
    }

    #[test]
    fn repeated_spans_and_ties() {
        let a = Field::parse(&[3, 3, 3, 3, 1, 1, 1, 1, 3, 3, 3, 3], "|i1").unwrap();
        let b = Field::parse(&[1, 2, 3, 4, 1, 2, 3, 4, 4, 5, 6, 7], "|u1").unwrap();
        let mut out = [0; 12];
        assert!(spans(&[a, b], true, &mut out));
        assert_eq!(out, [4, 5, 6, 7, 0, 1, 2, 3, 8, 9, 10, 11]);
        assert!(!spans(&[a, b], false, &mut out));
        assert_eq!(general(&[a, b], Method::Quick, &mut out), "ranked");
        let c = Field::parse(&[1, 2, 3, 4, 1, 2, 3, 4, 2, 5, 6, 7], "|u1").unwrap();
        assert!(!spans(&[a, c], true, &mut out));
        assert_eq!(general(&[a, c], Method::Stable, &mut out), "radix");
        assert_eq!(out, [4, 5, 6, 7, 0, 1, 8, 2, 3, 9, 10, 11]);
    }

    #[test]
    fn all_short_primary_words() {
        for n in 1..=9usize {
            for code in 0..3usize.pow(n as u32) {
                let data: Vec<_> = (0..n)
                    .map(|i| ((code / 3usize.pow(i as u32)) % 3) as u8)
                    .collect();
                let a = Field::parse(&data, "|i1").unwrap();
                let mut out = vec![0; n];
                if !spans(&[a], true, &mut out) {
                    general(&[a], Method::Stable, &mut out);
                }
                let mut oracle: Vec<_> = (0..n as isize).collect();
                oracle.sort_by_key(|&i| data[i as usize]);
                assert_eq!(oracle, out);
            }
        }
    }
}
