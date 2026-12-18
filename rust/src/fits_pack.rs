//! Pack fixed-width table fields directly into a private FITS record array.
//! All inputs are byte views. No alignment or floating-point conversion.
use numpy::{IntoPyArray, PyArray1, PyReadonlyArray1};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const MAX_BYTES: usize = 512 << 20;
const TILE_BYTES: usize = 32 << 10;

struct Field<'a> {
    width: usize,
    swap: bool,
    bytes: &'a [u8],
}

fn copy_words<const N: usize, const SWAP: bool>(src: &[u8], dst: &mut [u8], stride: usize) {
    for (word, cell) in src.chunks_exact(N).zip(dst.chunks_mut(stride)) {
        let mut bytes: [u8; N] = word.try_into().unwrap();
        if SWAP {
            bytes.reverse();
        }
        cell[..N].copy_from_slice(&bytes);
    }
}

fn pack(fields: &[Field<'_>], n: usize) -> Option<Vec<u8>> {
    if !(1..=256).contains(&fields.len()) || !(1..=1 << 26).contains(&n) {
        return None;
    }
    let mut stride = 0;
    for f in fields {
        if !(1..=4096).contains(&f.width)
            || (f.swap && !matches!(f.width, 2 | 4 | 8))
            || n.checked_mul(f.width)? != f.bytes.len()
        {
            return None;
        }
        stride += f.width;
    }
    if n > MAX_BYTES / stride {
        return None;
    }
    let mut output = vec![0; stride * n];
    // Keep the output tile hot while visiting each contiguous source column.
    let rows = (TILE_BYTES / stride).max(1);
    for (i, tile) in output.chunks_mut(rows * stride).enumerate() {
        let first = i * rows;
        let last = first + tile.len() / stride;
        let mut offset = 0;
        for f in fields {
            let w = f.width;
            let src = &f.bytes[first * w..last * w];
            let dst = &mut tile[offset..];
            match (w, f.swap) {
                (8, false) => copy_words::<8, false>(src, dst, stride),
                (8, true) => copy_words::<8, true>(src, dst, stride),
                (4, false) => copy_words::<4, false>(src, dst, stride),
                (4, true) => copy_words::<4, true>(src, dst, stride),
                (2, false) => copy_words::<2, false>(src, dst, stride),
                (2, true) => copy_words::<2, true>(src, dst, stride),
                (1, _) => copy_words::<1, false>(src, dst, stride),
                _ => {
                    for (word, cell) in src.chunks_exact(w).zip(dst.chunks_mut(stride)) {
                        cell[..w].copy_from_slice(word);
                    }
                }
            }
            offset += w;
        }
    }
    Some(output)
}

#[pyfunction]
pub(crate) fn fits_pack<'py>(
    py: Python<'py>,
    columns: Vec<(usize, bool, PyReadonlyArray1<'py, u8>)>,
    n: usize,
) -> PyResult<Bound<'py, PyArray1<u8>>> {
    let invalid = || PyValueError::new_err("invalid fixed-width FITS buffers");
    let mut fields = Vec::with_capacity(columns.len());
    for (width, swap, bytes) in &columns {
        fields.push(Field {
            width: *width,
            swap: *swap,
            bytes: bytes.as_slice().map_err(|_| invalid())?,
        });
    }
    Ok(pack(&fields, n).ok_or_else(invalid)?.into_pyarray(py))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tiled_rows_match_independent_byte_oracle() {
        for widths in [&[1, 2, 3, 4, 8, 17][..], &[8, 4, 2, 1], &[4096; 9], &[7]] {
            let stride: usize = widths.iter().sum();
            for n in [1, 2, TILE_BYTES / stride + 1, 2 * TILE_BYTES / stride + 3] {
                let data = (0..n * stride).map(|i| (i * 37) as u8).collect::<Vec<_>>();
                for swap in [false, true] {
                    let mut cursor = data.as_slice();
                    let mut fields = vec![];
                    for &width in widths {
                        let (bytes, rest) = cursor.split_at(n * width);
                        cursor = rest;
                        fields.push(Field {
                            width,
                            swap: swap && matches!(width, 2 | 4 | 8),
                            bytes,
                        });
                    }
                    let mut expected = vec![];
                    for r in 0..n {
                        for f in &fields {
                            for b in 0..f.width {
                                let pos = if f.swap { f.width - b - 1 } else { b };
                                expected.push(f.bytes[r * f.width + pos]);
                            }
                        }
                    }
                    assert_eq!(pack(&fields, n).unwrap(), expected);
                }
            }
        }
    }

    #[test]
    fn invalid_layouts_decline_before_packing() {
        assert!(pack(&[], 1).is_none());
        for (width, swap, n) in [
            (0, false, 1),
            (3, true, 1),
            (3, false, 0),
            (3, false, usize::MAX),
            (2, false, 1),
            (usize::MAX, true, 1),
        ] {
            assert!(pack(
                &[Field {
                    width,
                    swap,
                    bytes: &[1, 2, 3]
                }],
                n
            )
            .is_none());
        }
    }
}
