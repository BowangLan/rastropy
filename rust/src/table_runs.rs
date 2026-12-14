//! Stable groups without a dense permutation for clustered catalog keys.
//! A span is a maximal consecutive run in the original key column.
//! Starts address input rows, offsets address output rows, and group
//! boundaries index the sorted spans. The inputs stay borrowed under the GIL.
use crate::table::{compact_run_starts, radix_order};
use numpy::{IntoPyArray, PyArray1, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::{exceptions::PyValueError, prelude::*};

const MAX_ROWS: usize = 32_000_000;
const MAX_ROW_BYTES: usize = 4096;
type Plan = (Vec<isize>, Vec<isize>, Vec<isize>);
type Array<'py> = Bound<'py, PyArray1<isize>>;

/// Extend a byte-ordered integer and map unsigned rank to signed radix order.
/// For signed narrow integers the high-bit XOR happens within the source width.
fn decode(key: &[u8], signed: bool, big_endian: bool) -> i64 {
    let mut word = 0_u64;
    if big_endian {
        for &b in key {
            word = (word << 8) | b as u64;
        }
    } else {
        for &b in key.iter().rev() {
            word = (word << 8) | b as u64;
        }
    }
    if signed {
        word ^= 1 << (8 * key.len() - 1);
    }
    (word as i64) ^ i64::MIN
}

fn build<const W: usize>(keys: &[u8], signed: bool, big_endian: bool) -> Option<Plan> {
    let key = |row: usize| &keys[row * W..(row + 1) * W];
    let boundaries = compact_run_starts(keys.len() / W, |a, b| key(a) == key(b))?;
    let spans = boundaries.len() - 1;
    let values: Vec<_> = boundaries[..spans]
        .iter()
        .map(|&p| decode(key(p), signed, big_endian))
        .collect();
    let order = radix_order(&values);
    let mut starts = Vec::with_capacity(spans);
    let mut offsets = Vec::with_capacity(spans + 1);
    let mut groups = vec![0];
    offsets.push(0);
    let mut dest = 0;
    for (i, &p) in order.iter().enumerate() {
        if i != 0 && values[order[i - 1]] != values[p] {
            groups.push(i as isize);
        }
        starts.push(boundaries[p] as isize);
        dest += boundaries[p + 1] - boundaries[p];
        offsets.push(dest as isize);
    }
    groups.push(spans as isize);
    Some((starts, offsets, groups))
}

#[pyfunction]
pub fn table_group_runs<'py>(
    py: Python<'py>,
    keys: PyReadonlyArray1<'py, u8>,
    width: usize,
    signed: bool,
    big_endian: bool,
) -> PyResult<Option<(Array<'py>, Array<'py>, Array<'py>)>> {
    if !matches!(width, 1 | 2 | 4 | 8) || !keys.is_c_contiguous() || keys.len() % width != 0 {
        return Err(PyValueError::new_err(
            "invalid contiguous integer key buffer",
        ));
    }
    if keys.len() / width > MAX_ROWS {
        return Ok(None);
    }
    let bytes = keys.as_slice()?;
    let plan = match width {
        1 => build::<1>(bytes, signed, big_endian),
        2 => build::<2>(bytes, signed, big_endian),
        4 => build::<4>(bytes, signed, big_endian),
        8 => build::<8>(bytes, signed, big_endian),
        _ => unreachable!(),
    };
    Ok(plan.map(|(s, o, g)| (s.into_pyarray(py), o.into_pyarray(py), g.into_pyarray(py))))
}

fn indices<'a>(arg: &'a PyReadonlyArray1<'_, isize>) -> PyResult<&'a [isize]> {
    if !arg.is_c_contiguous() || arg.data().align_offset(std::mem::align_of::<isize>()) != 0 {
        return Err(PyValueError::new_err(
            "span indices must be aligned and C-contiguous",
        ));
    }
    Ok(arg.as_slice()?)
}

fn width(bytes: usize, starts: &[isize], offsets: &[isize]) -> Option<usize> {
    let rows = *offsets.last()?;
    if starts.is_empty()
        || offsets.len() != starts.len() + 1
        || offsets[0] != 0
        || !(1..=MAX_ROWS as isize).contains(&rows)
        || bytes % rows as usize != 0
    {
        return None;
    }
    let width = bytes / rows as usize;
    if !(1..=MAX_ROW_BYTES).contains(&width) {
        return None;
    }
    // Validate the *entire* plan before the first write. Offset zero and
    // strict increase give 0 <= lo < hi <= rows without signed overflow.
    for (&src, edge) in starts.iter().zip(offsets.windows(2)) {
        if edge[0] >= edge[1] || edge[1] > rows || src < 0 || src > rows - (edge[1] - edge[0]) {
            return None;
        }
    }
    Some(width)
}

/// The private gather accepts repeated valid source ranges. Plans emitted
/// by table_group_runs are permutations of all rows. Also check the byte
/// ranges explicitly for buffers with independent NumPy owners.
#[pyfunction]
pub fn table_gather_runs(
    data: PyReadonlyArray1<'_, u8>,
    starts: PyReadonlyArray1<'_, isize>,
    offsets: PyReadonlyArray1<'_, isize>,
    output: &Bound<'_, PyArray1<u8>>,
) -> PyResult<()> {
    let (s, o) = (indices(&starts)?, indices(&offsets)?);
    if !data.is_c_contiguous() || !output.is_c_contiguous() || data.len() != output.len() {
        return Err(PyValueError::new_err(
            "incompatible contiguous span buffers",
        ));
    }
    let src = data.as_slice()?;
    let base = output.data() as usize;
    let end = base.saturating_add(output.len());
    for (address, bytes) in [
        (src.as_ptr() as usize, src.len()),
        (s.as_ptr() as usize, std::mem::size_of_val(s)),
        (o.as_ptr() as usize, std::mem::size_of_val(o)),
    ] {
        if address < end && base < address.saturating_add(bytes) {
            return Err(PyValueError::new_err("span destination overlaps input"));
        }
    }
    let w = width(src.len(), s, o).ok_or_else(|| PyValueError::new_err("invalid row spans"))?;
    let mut write = output
        .try_readwrite()
        .map_err(|_| PyValueError::new_err("span destination must be writable and disjoint"))?;
    let dst = write.as_slice_mut()?;
    for (&p, edge) in s.iter().zip(o.windows(2)) {
        let first = p as usize * w;
        let lo = edge[0] as usize * w;
        let hi = edge[1] as usize * w;
        dst[lo..hi].copy_from_slice(&src[first..first + (hi - lo)]);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn integer_sign_and_endian() {
        for n in i16::MIN..=i16::MAX {
            let a = n.to_be_bytes();
            let b = n.to_le_bytes();
            for signed in [true, false] {
                let rank = if signed {
                    (n as u16) ^ (1 << 15)
                } else {
                    n as u16
                };
                let expected = rank as i64 ^ i64::MIN;
                assert_eq!(decode(&a, signed, true), expected);
                assert_eq!(decode(&b, signed, false), expected);
            }
        }
    }

    #[test]
    fn all_run_words() {
        for code in 0..3_usize.pow(7) {
            let values: Vec<_> = (0..7)
                .map(|i| ((code / 3_usize.pow(i)) % 3) as u8)
                .collect();
            let data: Vec<_> = values
                .iter()
                .flat_map(|&v| std::iter::repeat(v).take(40))
                .collect();
            let (s, o, g) = build::<1>(&data, false, false).unwrap();
            let mut oracle: Vec<_> = (0..data.len()).collect();
            oracle.sort_by_key(|&i| data[i]);
            let mut actual = Vec::new();
            for (i, &p) in s.iter().enumerate() {
                actual.extend((p as usize)..(p as usize + (o[i + 1] - o[i]) as usize));
            }
            assert_eq!(actual, oracle);
            let mut edges = vec![0];
            for i in 1..oracle.len() {
                if data[oracle[i]] != data[oracle[i - 1]] {
                    edges.push(i as isize);
                }
            }
            edges.push(oracle.len() as isize);
            assert_eq!(g.iter().map(|&i| o[i as usize]).collect::<Vec<_>>(), edges);
        }
    }

    #[test]
    fn spans_checked_before_write() {
        assert_eq!(width(72, &[6, 0], &[0, 3, 9]), Some(8));
        for (s, o) in [
            ([6, -1], [0, 3, 9]),
            ([6, 4], [0, 3, 9]),
            ([6, 0], [0, 0, 9]),
            ([6, 0], [0, isize::MIN, 9]),
            ([6, 0], [0, isize::MAX, 9]),
            ([0, 0], [0, 1, 0]),
            ([0, 0], [0, 1, isize::MAX]),
        ] {
            assert_eq!(width(72, &s, &o), None);
        }
        assert_eq!(width(5000, &[0], &[0, 1]), None);
    }
}
