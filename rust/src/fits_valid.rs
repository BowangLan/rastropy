//! A sufficient condition for omitting Astropy's floating and text masks.
//! Never interpret packed or unaligned FITS data as native floats.
use numpy::PyReadonlyArray1;
use pyo3::prelude::*;

const MAX_BYTES: usize = 512 << 20;
const TILE: usize = 32 << 10;

// Python describes all fields in storage order. A tag of zero means a
// plain integer with no TNULL. Tag one is fixed-width text. Numeric tags
// are the byte width of one real component, including complex pairs.
fn valid(bytes: &[u8], stride: usize, layout: &[(usize, u8)]) -> bool {
    if bytes.is_empty()
        || bytes.len() > MAX_BYTES
        || stride == 0
        || bytes.len() % stride != 0
        || !(1..=256).contains(&layout.len())
    {
        return false;
    }
    let mut offset = 0;
    let mut checks = Vec::with_capacity(layout.len());
    for &(width, tag) in layout {
        if !(1..=4096).contains(&width) || width > stride - offset {
            return false;
        }
        match tag {
            0 => (),
            1 => checks.push((offset, width, tag, 0)),
            4 | 8 if width % usize::from(tag) == 0 => {
                let exponent = if tag == 4 { 0x7f80 } else { 0x7ff0 };
                checks.push((offset, width, tag, exponent));
            }
            _ => return false,
        }
        offset += width;
    }
    if offset != stride || checks.is_empty() {
        return false;
    }
    // Revisit only a cache-sized tile. The high 16 bits of the big-endian
    // word contain every exponent bit. Infinity also declines deliberately.
    let tile = (TILE / stride).max(1) * stride;
    for block in bytes.chunks(tile) {
        for &(pos, width, tag, exponent) in &checks {
            let field = &block[pos..];
            if tag == 1 {
                if field
                    .iter()
                    .step_by(stride)
                    .any(|&x| !(33..=126).contains(&x))
                {
                    return false;
                }
            } else {
                let step = usize::from(tag);
                for row in field.chunks(stride) {
                    for word in row[..width].chunks_exact(step) {
                        if u16::from_be_bytes([word[0], word[1]]) & exponent == exponent {
                            return false;
                        }
                    }
                }
            }
        }
    }
    true
}

#[pyfunction]
pub(crate) fn fits_all_valid(
    bytes: PyReadonlyArray1<'_, u8>,
    stride: usize,
    layout: Vec<(usize, u8)>,
) -> bool {
    bytes
        .as_slice()
        .is_ok_and(|raw| valid(raw, stride, &layout))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exponent_predicate_matches_all_high_words() {
        for tag in [4, 8] {
            let w = tag as usize;
            for high in 0..=u16::MAX {
                let mut word = [0xff; 8];
                word[..2].copy_from_slice(&high.to_be_bytes());
                let expected = if w == 4 {
                    f32::from_be_bytes(word[..4].try_into().unwrap()).is_finite()
                } else {
                    f64::from_be_bytes(word).is_finite()
                };
                assert_eq!(valid(&word[..w], w, &[(w, tag)]), expected);
            }
        }
    }

    #[test]
    fn unaligned_vectors_across_tiles_and_final_short_row() {
        let fields = [(1, 0), (8, 4), (3, 1), (16, 8)];
        let n = 2 * (TILE / 28) + 1;
        let mut bytes = vec![b'X'; n * 28];
        assert!(valid(&bytes, 28, &fields));
        for row in [0, 1, TILE / 28 - 1, TILE / 28, n - 1] {
            for pos in [1, 5, 9, 12, 20] {
                let i = row * 28 + pos;
                bytes[i..i + 2].fill(255);
                assert!(!valid(&bytes, 28, &fields));
                bytes[i..i + 2].fill(b'X');
            }
        }
        for x in 0..=255 {
            bytes[9] = x;
            assert_eq!(valid(&bytes, 28, &fields), (33..=126).contains(&x));
        }
    }

    #[test]
    fn rejects_bad_schema_before_scanning() {
        let raw = [42; 8];
        for size in [0, 3, usize::MAX] {
            assert!(!valid(&raw, size, &[(8, 4)]));
        }
        for field in [(0, 0), (4, 1), (8, 2), (usize::MAX, 8), (8, 0)] {
            assert!(!valid(&raw, 8, &[field]));
        }
        assert!(!valid(&raw, 8, &[(1, 1), (7, 4)]));
        assert!(!valid(&raw, 8, &[(7, 1), (2, 1)]));
        assert!(!valid(&[], 1, &[(1, 1)]));
        assert!(!valid(&[42; 257], 257, &[(1, 1); 257]));
    }
}
