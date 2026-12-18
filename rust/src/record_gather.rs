//! Gather complete packed records once, then split a cache-sized tile into
//! separate C-contiguous fields. Byte copies preserve the original byte order.
use numpy::{
    PyArray1, PyArrayDescrMethods, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods,
};
use pyo3::{exceptions::PyValueError, prelude::*};

const TILE: usize = 32 * 1024;
const MAX_STRIDE: usize = 4096;
const MAX_OUTPUT: usize = 512 << 20;

fn split<const W: usize>(source: &[u8], stride: usize, target: &mut [u8]) {
    for (row, dest) in source.chunks(stride).zip(target.chunks_exact_mut(W)) {
        dest.copy_from_slice(&row[..W]);
    }
}

fn gather(source: &[u8], positions: &[isize], outputs: &mut [&mut [u8]]) -> bool {
    let count = positions.len();
    if !(1..=4_000_000).contains(&count) || !(1..=256).contains(&outputs.len()) {
        return false;
    }
    let mut stride = 0;
    for column in outputs.iter() {
        if column.len() % count != 0 || !(1..=MAX_STRIDE).contains(&(column.len() / count)) {
            return false;
        }
        stride += column.len() / count;
    }
    if stride > MAX_STRIDE
        || count > MAX_OUTPUT / stride
        || source.len() % stride != 0
        || source.len() / stride > 10_000_000
        || positions
            .iter()
            .any(|&i| i < 0 || i as usize >= source.len() / stride)
    {
        return false;
    }

    // Copy only requested records. Adjacent bands or exposures belonging
    // to the same object share a single contiguous source copy.
    let mut tile = [0; TILE];
    let batch = TILE / stride;
    for (i, indices) in positions.chunks(batch).enumerate() {
        let records = &mut tile[..indices.len() * stride];
        let mut first = 0;
        while first < indices.len() {
            let start = indices[first] as usize * stride;
            let mut end = first + 1;
            while end < indices.len() && indices[end] == indices[end - 1] + 1 {
                end += 1;
            }
            let span = &mut records[first * stride..end * stride];
            span.copy_from_slice(&source[start..start + span.len()]);
            first = end;
        }
        let mut offset = 0;
        for column in outputs.iter_mut() {
            let width = column.len() / count;
            let a = i * batch * width;
            let target = &mut column[a..a + indices.len() * width];
            let cells = &records[offset..];
            match width {
                1 => split::<1>(cells, stride, target),
                2 => split::<2>(cells, stride, target),
                4 => split::<4>(cells, stride, target),
                8 => split::<8>(cells, stride, target),
                16 => split::<16>(cells, stride, target),
                _ => {
                    for (row, dest) in cells.chunks(stride).zip(target.chunks_exact_mut(width)) {
                        dest.copy_from_slice(&row[..width]);
                    }
                }
            }
            offset += width;
        }
    }
    true
}

#[pyfunction]
pub(crate) fn table_gather_records(
    source: PyReadonlyArray1<'_, u8>,
    positions: PyReadonlyArray1<'_, isize>,
    outputs: Vec<Bound<'_, PyArray1<u8>>>,
) -> PyResult<()> {
    let invalid = || PyValueError::new_err("invalid or overlapping record gather buffers");
    if !source.is_c_contiguous()
        || !positions.is_c_contiguous()
        || positions.dtype().is_native_byteorder() != Some(true)
        || positions.data().align_offset(std::mem::align_of::<isize>()) != 0
        || !(1..=256).contains(&outputs.len())
    {
        return Err(invalid());
    }
    let src = source.as_slice()?;
    let rows = positions.as_slice()?;
    // Separate NumPy owners can still refer to overlapping buffer memory.
    let mut ranges = vec![
        (src.as_ptr() as usize, src.len()),
        (rows.as_ptr() as usize, std::mem::size_of_val(rows)),
    ];
    for output in &outputs {
        let addr = output.data() as usize;
        if !output.is_c_contiguous()
            || ranges.iter().any(|&(start, bytes)| {
                start < addr.saturating_add(output.len()) && addr < start.saturating_add(bytes)
            })
        {
            return Err(invalid());
        }
        ranges.push((addr, output.len()));
    }
    let mut guards = outputs
        .iter()
        .map(|a| a.try_readwrite().map_err(|_| invalid()))
        .collect::<PyResult<Vec<_>>>()?;
    let mut fields = guards
        .iter_mut()
        .map(|a| a.as_slice_mut().map_err(|_| invalid()))
        .collect::<PyResult<Vec<_>>>()?;
    if !gather(src, rows, &mut fields) {
        return Err(invalid());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_four_position_request_including_duplicates_and_inversions() {
        let source = (0..4 * 13).collect::<Vec<u8>>();
        for mut code in 0..256 {
            let positions = [(); 4].map(|_| {
                let row = code % 4;
                code /= 4;
                row
            });
            let mut a = [0; 4];
            let mut b = [0; 32];
            let mut c = [0; 16];
            assert!(gather(&source, &positions, &mut [&mut a, &mut b, &mut c]));
            for (index, pos) in positions.iter().enumerate() {
                let start = *pos as usize * 13;
                assert_eq!(a[index], source[start]);
                assert_eq!(b[index * 8..index * 8 + 8], source[start + 1..start + 9]);
                assert_eq!(c[index * 4..index * 4 + 4], source[start + 9..start + 13]);
            }
        }
    }

    #[test]
    fn tiles_split_runs_and_preserve_odd_width_fields() {
        for width in [1, 2, 3, 4, 5, 8, 15, 16, 23, 257, 4094] {
            let stride = width + 2;
            let count = 2 * (TILE / stride) + 1;
            let source = (0..count * stride)
                .map(|i| (i * 53) as u8)
                .collect::<Vec<_>>();
            let mut indices = (0..count as isize).collect::<Vec<_>>();
            indices.rotate_left(count / 3);
            let mut a = vec![0; count * 2];
            let mut b = vec![0; count * width];
            assert!(gather(&source, &indices, &mut [&mut a, &mut b]));
            for (i, &row) in indices.iter().enumerate() {
                let at = row as usize * stride;
                assert_eq!(a[2 * i..2 * i + 2], source[at..at + 2]);
                assert_eq!(b[i * width..i * width + width], source[at + 2..at + stride]);
            }
        }
    }

    #[test]
    fn no_mutation_on_shape_or_position_errors() {
        for bad in [-1, 2, isize::MAX, isize::MIN] {
            let mut out = [19; 4];
            assert!(!gather(&[0; 4], &[0, bad], &mut [&mut out]));
            assert_eq!(out, [19; 4]);
        }
        let mut out = [19; 5];
        assert!(!gather(&[0; 4], &[1, 0], &mut [&mut out]));
        assert!(!gather(&[0; 4], &[], &mut [&mut out]));
        assert_eq!(out, [19; 5]);
    }
}
