//! Resolve a horizontal table layout, then gather strided numeric fields.
//! Allocation, metadata transfer and publication remain in Astropy.
use numpy::{PyArray1, PyArray2, PyArrayMethods, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use std::collections::{HashMap, HashSet};

const MAX_TABLES: usize = 512;
const MAX_FIELDS: usize = 4096;
const MAX_BYTES: usize = 2 << 30;
const MAX_ROWS: usize = 1 << 24;
const MAX_WIDTH: usize = 256;
const MAX_STRIDE: usize = 65536;
const MAX_RECORD_WIDTH: usize = 512;
const MAX_RECORD_BYTES: usize = 3 << 30;

/// Astropy's default "{col_name}_{table_name}" naming rule. None in a
/// successful plan means re-use the caller's exact original string object.
/// A collision after renaming must take the original exception path.
#[pyfunction]
pub fn hstack_names(groups: Vec<Vec<String>>, labels: Vec<String>) -> Option<Vec<Option<String>>> {
    if !(2..=MAX_TABLES).contains(&groups.len()) || groups.len() != labels.len() {
        return None;
    }
    let count = groups
        .iter()
        .try_fold(0usize, |n, g| n.checked_add(g.len()))?;
    if !(2..=MAX_FIELDS).contains(&count)
        || groups.iter().any(Vec::is_empty)
        || labels.iter().any(|s| s.len() > 256)
    {
        return None;
    }
    let mut owners = HashMap::<&str, (usize, bool)>::with_capacity(count);
    for (index, group) in groups.iter().enumerate() {
        for key in group {
            if key.is_empty() || key.len() > 256 {
                return None;
            }
            let (last, shared) = owners.entry(key).or_insert((usize::MAX, false));
            if *last == index {
                return None;
            }
            *shared |= *last != usize::MAX;
            *last = index;
        }
    }
    let mut result = Vec::with_capacity(count);
    for (group, label) in groups.iter().zip(&labels) {
        for key in group {
            result.push(owners[key.as_str()].1.then(|| format!("{key}_{label}")));
        }
    }
    let mut unique = HashSet::with_capacity(count);
    for (key, replacement) in groups.iter().flatten().zip(&result) {
        if !unique.insert(replacement.as_deref().unwrap_or(key)) {
            return None;
        }
    }
    Some(result)
}

#[derive(Clone, Copy)]
struct Field {
    src: *const u8,
    dst: *mut u8,
    width: usize,
    stride: usize,
}

fn span(rows: usize, width: usize, stride: usize) -> Option<usize> {
    if !(2..=MAX_ROWS).contains(&rows)
        || !(1..=MAX_RECORD_WIDTH).contains(&width)
        || !(width..=MAX_STRIDE).contains(&stride)
    {
        return None;
    }
    (rows - 1).checked_mul(stride)?.checked_add(width)
}

// Address intervals are half open. Read-only intervals can overlap or
// repeat, but each destination must be disjoint from every other interval.
fn disjoint(intervals: &mut [(usize, usize, bool)]) -> bool {
    intervals.sort_unstable();
    let (mut end, mut write_end) = (0, 0);
    for &(start, stop, write) in intervals.iter() {
        if start >= stop || start < write_end || (write && start < end) {
            return false;
        }
        end = end.max(stop);
        if write {
            write_end = stop;
        }
    }
    true
}

// SAFETY: the caller validates the full source/destination ranges, their
// disjointness and the two element sizes. Tiling changes only the traversal.
unsafe fn copy_tile<const W: usize>(field: Field, lo: usize, hi: usize) {
    let width = if W == 0 { field.width } else { W };
    for i in lo..hi {
        // SAFETY: i is in [0,rows), width <= stride. Every source byte
        // belongs to this field, including for unaligned rows in a FITS file.
        unsafe {
            std::ptr::copy_nonoverlapping(
                field.src.add(i * field.stride),
                field.dst.add(i * width),
                width,
            );
        }
    }
}

/// Copy [row, byte] views into independent, preallocated flat buffers.
/// Retain the GIL and all NumPy borrow guards through the last write.
#[pyfunction]
pub fn hstack_fields<'py>(
    sources: Vec<Bound<'py, PyArray2<u8>>>,
    targets: Vec<Bound<'py, PyArray1<u8>>>,
) -> PyResult<()> {
    gather(sources, targets, false)
}

/// A record can contain large vector fields (e.g. 74 SDSS plate numbers).
/// Bound record extraction separately from the horizontal stack API.
#[pyfunction]
pub fn record_fields<'py>(
    sources: Vec<Bound<'py, PyArray2<u8>>>,
    targets: Vec<Bound<'py, PyArray1<u8>>>,
) -> PyResult<()> {
    gather(sources, targets, true)
}

fn gather<'py>(
    sources: Vec<Bound<'py, PyArray2<u8>>>,
    targets: Vec<Bound<'py, PyArray1<u8>>>,
    records: bool,
) -> PyResult<()> {
    let (limit, max_cell) = if records {
        (MAX_RECORD_BYTES, MAX_RECORD_WIDTH)
    } else {
        (MAX_BYTES, MAX_WIDTH)
    };
    let invalid = || PyValueError::new_err("invalid horizontal field layout");
    if sources.len() != targets.len() || !(2..=MAX_FIELDS).contains(&sources.len()) {
        return Err(invalid());
    }
    let reads = sources
        .iter()
        .map(|a| a.try_readonly())
        .collect::<Result<Vec<_>, _>>()?;
    let writes = targets
        .iter()
        .map(|a| a.try_readwrite())
        .collect::<Result<Vec<_>, _>>()?;
    let n = reads[0].shape()[0];
    let mut total = 0usize;
    let mut intervals = Vec::with_capacity(2 * reads.len());
    let mut plan = Vec::with_capacity(reads.len());
    for (input, output) in reads.iter().zip(&writes) {
        let width = input.shape()[1];
        let stride = usize::try_from(input.strides()[0]).map_err(|_| invalid())?;
        let extent = span(n, width, stride).ok_or_else(invalid)?;
        let bytes = n.checked_mul(width).ok_or_else(invalid)?;
        total = total.checked_add(bytes).ok_or_else(invalid)?;
        if input.shape()[0] != n
            || width > max_cell
            || (width != 1 && input.strides()[1] != 1)
            || extent > isize::MAX as usize
            || output.shape()[0] != bytes
            || output.strides()[0] != 1
            || !output.is_c_contiguous()
            || total > limit
        {
            return Err(invalid());
        }
        // Take pointers from the pinned owners. Do not construct references
        // into either buffer before all potential aliases have been checked.
        let src = input.data().cast_const();
        let dst = output.data();
        if src.is_null() || dst.is_null() {
            return Err(invalid());
        }
        let a = src as usize;
        let b = dst as usize;
        intervals.push((a, a.checked_add(extent).ok_or_else(invalid)?, false));
        intervals.push((b, b.checked_add(bytes).ok_or_else(invalid)?, true));
        plan.push(Field {
            src,
            dst,
            width,
            stride,
        });
    }
    if !disjoint(&mut intervals) {
        return Err(invalid());
    }
    // A FITS weak set supplies fields in arbitrary order. Sort the private
    // plan by source address for locality, keeping each destination paired.
    // Packed fields use a single copy. Larger tiles amortize switching
    // between dozens of output streams for wide, interleaved records.
    let tile = if records {
        plan.sort_unstable_by_key(|f| f.src as usize);
        let stride = plan.iter().map(|f| f.stride).max().unwrap();
        (524_288 / stride).clamp(64, 256)
    } else {
        64
    };
    // No user code, allocation or buffer lookup between validation and
    // publication. Copy packed fields in one pass, strided fields in tiles.
    plan.retain(|f| {
        if f.width != f.stride {
            return true;
        }
        // SAFETY: span == n*width and the destination is disjoint.
        unsafe { std::ptr::copy_nonoverlapping(f.src, f.dst, n * f.width) };
        false
    });
    if !plan.is_empty() {
        for lo in (0..n).step_by(tile) {
            let hi = (lo + tile).min(n);
            for &f in &plan {
                // SAFETY: the checked plan pins exactly n field values and
                // n writable slots. The match fixes the copy width per field.
                unsafe {
                    match f.width {
                        1 => copy_tile::<1>(f, lo, hi),
                        2 => copy_tile::<2>(f, lo, hi),
                        4 => copy_tile::<4>(f, lo, hi),
                        8 => copy_tile::<8>(f, lo, hi),
                        16 => copy_tile::<16>(f, lo, hi),
                        _ => copy_tile::<0>(f, lo, hi),
                    }
                }
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn pair(fields: [&[&str]; 2]) -> Option<Vec<Option<String>>> {
        hstack_names(
            fields
                .into_iter()
                .map(|names| names.iter().map(|x| x.to_string()).collect())
                .collect(),
            vec!["x".into(), "y".into()],
        )
    }

    #[test]
    fn names_in_order_and_conflicts() {
        assert_eq!(
            pair([&["id", "ra", "flag"], &["dec", "flag", "id"]]),
            Some(vec![
                Some("id_x".into()),
                None,
                Some("flag_x".into()),
                None,
                Some("flag_y".into()),
                Some("id_y".into())
            ])
        );
        assert_eq!(pair([&["a", "a_x"], &["a"]]), None);
        assert_eq!(pair([&["a", "a"], &["b"]]), None);
        assert_eq!(pair([&[], &["a", "b"]]), None);
        assert_eq!(
            pair([&["α"], &["α"]]),
            Some(vec![Some("α_x".into()), Some("α_y".into())])
        );
        assert!(hstack_names(vec![vec!["a".into()]; 2], vec!["x".into(); 2]).is_none());
    }

    #[test]
    fn bounds_and_overlap() {
        assert_eq!(span(5, 4, 449), Some(1800));
        assert_eq!(span(1_440_615, 296, 1723), Some(2_482_178_218));
        assert_eq!(span(2, MAX_RECORD_WIDTH, 65536), Some(66048));
        assert!(span(2, MAX_RECORD_WIDTH + 1, 65536).is_none());
        for args in [
            (0, 4, 8),
            (9, 8, 4),
            (MAX_ROWS + 1, 1, 1),
            (20, 1, MAX_STRIDE + 1),
        ] {
            assert!(span(args.0, args.1, args.2).is_none());
        }
        assert!(disjoint(&mut [
            (10, 20, true),
            (0, 10, false),
            (7, 10, false),
            (20, 21, true)
        ]));
        assert!(!disjoint(&mut [(5, 8, false), (1, 6, true)]));
        assert!(!disjoint(&mut [
            (0, 20, false),
            (1, 2, false),
            (18, 21, true)
        ]));
        assert!(!disjoint(&mut [(9, 16, true), (12, 18, true)]));
    }

    #[test]
    fn tiles_leave_stride_padding_untouched() {
        for (width, stride) in [(2, 55), (4, 449), (8, 15), (3, 9), (296, 1723), (512, 2290)] {
            let n = 513;
            let src: Vec<_> = (0..n * stride).map(|v| (v % 251) as u8).collect();
            let mut dst = vec![255u8; n * width + 4];
            let f = Field {
                src: src.as_ptr(),
                dst: dst.as_mut_ptr(),
                width,
                stride,
            };
            for lo in (0..n).step_by(64) {
                // SAFETY: the vectors above are independent with n full rows.
                unsafe { copy_tile::<0>(f, lo, (lo + 64).min(n)) };
            }
            for i in 0..n {
                assert_eq!(
                    &dst[i * width..(i + 1) * width],
                    &src[i * stride..i * stride + width]
                );
            }
            assert_eq!(&dst[n * width..], &[255; 4]);
        }
    }
}
