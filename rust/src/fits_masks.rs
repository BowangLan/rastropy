//! Missing numeric values in packed, big-endian FITS records.
//! Inspect IEEE bits directly. This neither quiets a NaN nor rounds a value.

use numpy::{IntoPyArray, PyArray1, PyReadonlyArray1};
use pyo3::prelude::*;

const MAX_BYTES: usize = 3 << 30;
const MAX_STRIDE: usize = 256 * 4096;
const TILE: usize = 32 << 10;

// Offset, field width in bytes, bytes per component, and whether components
// are real-imaginary pairs. Non-floating fields may occupy the gaps.
type Field = (usize, usize, u8, bool);
type Packed = Vec<Option<Vec<u8>>>;

#[inline]
fn nan<const W: usize>(bytes: &[u8]) -> bool {
    if W == 4 {
        let bits = u32::from_be_bytes(bytes[..4].try_into().unwrap());
        (bits & 0x7fff_ffff) > 0x7f80_0000
    } else {
        let bits = u64::from_be_bytes(bytes[..8].try_into().unwrap());
        (bits & 0x7fff_ffff_ffff_ffff) > 0x7ff0_0000_0000_0000
    }
}

#[inline(never)]
fn field<const W: usize, const COMPLEX: bool>(
    tile: &[u8],
    stride: usize,
    spec: Field,
    first: usize,
    nrows: usize,
    packed: &mut Option<Vec<u8>>,
) -> Option<()> {
    let (start, width, _, _) = spec;
    let step = if COMPLEX { 2 * W } else { W };
    let repeat = width / step;
    let mut index = first * repeat;
    for row in tile.chunks_exact(stride) {
        for word in row[start..start + width].chunks_exact(step) {
            if nan::<W>(word) || (COMPLEX && nan::<W>(&word[W..])) {
                if packed.is_none() {
                    let size = (nrows * repeat).div_ceil(8);
                    let mut bits = Vec::new();
                    bits.try_reserve_exact(size).ok()?;
                    bits.resize(size, 0);
                    *packed = Some(bits);
                }
                // np.unpackbits uses the most significant bit first.
                packed.as_mut()?[index / 8] |= 0x80 >> (index % 8);
            }
            index += 1;
        }
    }
    Some(())
}

fn scan(bytes: &[u8], stride: usize, fields: &[Field]) -> Option<Packed> {
    if bytes.is_empty()
        || bytes.len() > MAX_BYTES
        || !(1..=MAX_STRIDE).contains(&stride)
        || bytes.len() % stride != 0
        || !(1..=256).contains(&fields.len())
    {
        return None;
    }
    let mut last = 0;
    for &(start, width, component, complex) in fields {
        if start < last
            || !(1..=4096).contains(&width)
            || start.checked_add(width)? > stride
            || !matches!(component, 4 | 8)
            || width % (usize::from(component) * if complex { 2 } else { 1 }) != 0
        {
            return None;
        }
        last = start + width;
    }
    let rows = bytes.len() / stride;
    let mut result = vec![None; fields.len()];
    let block = (TILE / stride).max(1) * stride;
    for (i, tile) in bytes.chunks(block).enumerate() {
        let first = i * (block / stride);
        for (&spec, out) in fields.iter().zip(&mut result) {
            match (spec.2, spec.3) {
                (4, false) => field::<4, false>(tile, stride, spec, first, rows, out),
                (8, false) => field::<8, false>(tile, stride, spec, first, rows, out),
                (4, true) => field::<4, true>(tile, stride, spec, first, rows, out),
                (8, true) => field::<8, true>(tile, stride, spec, first, rows, out),
                _ => return None,
            }?;
        }
    }
    Some(result)
}

type Masks<'py> = Vec<Option<Bound<'py, PyArray1<u8>>>>;

#[pyfunction]
pub(crate) fn fits_numeric_masks<'py>(
    py: Python<'py>,
    bytes: PyReadonlyArray1<'py, u8>,
    stride: usize,
    fields: Vec<Field>,
) -> Option<Masks<'py>> {
    let packed = scan(bytes.as_slice().ok()?, stride, &fields)?;
    Some(
        packed
            .into_iter()
            .map(|mask| mask.map(|bits| bits.into_pyarray(py)))
            .collect(),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn high_bits_and_fraction_agree_with_ieee_classification() {
        for hi in 0..=u16::MAX {
            for low in [0, 1, 0xffff] {
                let x = (u32::from(hi) << 16) | low;
                let y = (u64::from(hi) << 48) | u64::from(low);
                assert_eq!(nan::<4>(&x.to_be_bytes()), f32::from_bits(x).is_nan());
                assert_eq!(nan::<8>(&y.to_be_bytes()), f64::from_bits(y).is_nan());
            }
        }
    }

    #[test]
    fn unaligned_fields_vector_components_and_tile_boundaries() {
        let stride = 59;
        let n = 2 * (TILE / stride) + 5;
        let fields = [
            (1, 8, 4, false),
            (9, 8, 8, false),
            (18, 8, 4, true),
            (26, 32, 8, true),
        ];
        let mut bytes = vec![0; stride * n];
        let mut expected = [
            vec![false; 2 * n],
            vec![false; n],
            vec![false; n],
            vec![false; n * 2],
        ];
        for r in [0, 3, 4, 7, 8, TILE / stride - 1, TILE / stride, n - 1] {
            let row = &mut bytes[r * stride..(r + 1) * stride];
            row[1..5].copy_from_slice(&f32::INFINITY.to_be_bytes());
            row[5..9].copy_from_slice(&0xff80_0001u32.to_be_bytes());
            expected[0][r * 2 + 1] = true;
            row[9..17].copy_from_slice(&f64::NEG_INFINITY.to_be_bytes());
            row[22..26].copy_from_slice(&f32::NAN.to_be_bytes());
            expected[2][r] = true;
            let k = 26 + 8 * (r % 4);
            row[k..k + 8].copy_from_slice(&0x7ff0_0000_0000_0001u64.to_be_bytes());
            expected[3][2 * r + r % 4 / 2] = true;
        }
        let mut masks = scan(&bytes, stride, &fields).unwrap();
        assert!(masks[1].is_none());
        for j in [0, 2, 3] {
            let bits = masks[j].take().unwrap();
            assert_eq!(bits.len(), expected[j].len().div_ceil(8));
            for i in 0..8 * bits.len() {
                assert_eq!(
                    (bits[i / 8] & (0x80 >> (i % 8))) != 0,
                    expected[j].get(i).copied().unwrap_or(false)
                );
            }
        }
    }

    #[test]
    fn reject_incomplete_rows_unsorted_overlap_and_invalid_schemas() {
        let bytes = [0u8; 64];
        let a = (0, 8, 4, true);
        assert!(scan(&[], 8, &[a]).is_none());
        for stride in [0, 1, 7, 15, 65, usize::MAX] {
            assert!(scan(&bytes, stride, &[a]).is_none());
        }
        for spec in [
            (usize::MAX, 8, 4, true),
            (63, 8, 4, false),
            (1, 4, 4, true),
            (2, 8, 8, true),
            (0, 16, 3, true),
            (1, 0, 4, false),
            (0, 2, 0, false),
            (0, 9, 8, false),
            (0, 4097, 4, false),
        ] {
            assert!(scan(&bytes, 64, &[spec]).is_none());
        }
        assert!(scan(&bytes, 64, &[]).is_none());
        assert!(scan(&bytes, 64, &[a; 257]).is_none());
        assert!(scan(&bytes, 64, &[a, (7, 8, 4, false)]).is_none());
        assert!(scan(&bytes, 64, &[(16, 8, 8, false), a]).is_none());
    }
}
