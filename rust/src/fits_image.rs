//! Storage bytes and one's-complement reductions for ordinary FITS images.
//! No typed pointer casts or temporary signed, byte-swapped image arrays.

use numpy::{PyArray1, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const MAX_BYTES: usize = 1 << 30;

fn invalid() -> PyErr {
    PyValueError::new_err(
        "expected disjoint aligned contiguous FITS byte arrays and valid pixel width",
    )
}

fn layout(bytes: usize, width: usize) -> bool {
    matches!(width, 1 | 2 | 4 | 8) && bytes <= MAX_BYTES && bytes % width == 0
}

// Exchanging the signed stored range and the unsigned physical range toggles
// exactly the most significant bit. The read and write use opposite sides of
// the byte reversal, so this also works for the signed 8-bit convention.
#[inline]
fn pixels<const W: usize, const SWAP: bool, const READ: bool>(src: &[u8], dst: &mut [u8]) {
    for (x, y) in src.chunks_exact(W).zip(dst.chunks_exact_mut(W)) {
        for (i, dest) in y.iter_mut().enumerate() {
            let j = if SWAP { W - 1 - i } else { i };
            let flip = if READ { j == 0 } else { i == 0 };
            *dest = x[j] ^ if flip { 128 } else { 0 };
        }
    }
}

fn transcode<const W: usize>(x: &[u8], y: &mut [u8], little: bool, read: bool) {
    match (little, read) {
        (false, _) => pixels::<W, false, false>(x, y),
        (true, false) => pixels::<W, true, false>(x, y),
        (true, true) => pixels::<W, true, true>(x, y),
    }
}

// The non-mapped reader has a private, newly allocated output buffer.
// Reverse each word and move the pseudo-integer convention to host order.
fn decode<const W: usize>(bytes: &mut [u8]) {
    for word in bytes.chunks_exact_mut(W) {
        word[0] ^= 128;
        word.reverse();
    }
}

#[pyfunction]
pub fn fits_decode_owned(array: &Bound<'_, PyArray1<u8>>, width: usize) -> PyResult<()> {
    if !cfg!(target_endian = "little")
        || array.is_empty()
        || !layout(array.len(), width)
        || !array.is_c_contiguous()
    {
        return Err(invalid());
    }
    let mut storage = array.try_readwrite().map_err(|_| invalid())?;
    let buf = storage.as_slice_mut()?;
    match width {
        1 => decode::<1>(buf),
        2 => decode::<2>(buf),
        4 => decode::<4>(buf),
        8 => decode::<8>(buf),
        _ => unreachable!(),
    }
    Ok(())
}

#[pyfunction]
pub fn fits_pixels(
    input: &Bound<'_, PyArray1<u8>>,
    output: &Bound<'_, PyArray1<u8>>,
    width: usize,
    little: bool,
    read: bool,
) -> PyResult<()> {
    let n = input.len();
    if n == 0
        || !layout(n, width)
        || n != output.len()
        || !input.is_c_contiguous()
        || !output.is_c_contiguous()
        || (input.data() as usize).abs_diff(output.data() as usize) < n
    {
        return Err(invalid());
    }
    let x = input.try_readonly().map_err(|_| invalid())?;
    let mut y = output.try_readwrite().map_err(|_| invalid())?;
    let (src, dst) = (x.as_slice()?, y.as_slice_mut()?);
    match width {
        1 => transcode::<1>(src, dst, little, read),
        2 => transcode::<2>(src, dst, little, read),
        4 => transcode::<4>(src, dst, little, read),
        8 => transcode::<8>(src, dst, little, read),
        _ => return Err(invalid()),
    }
    Ok(())
}

#[inline]
fn be(word: &[u8]) -> u32 {
    u32::from_be_bytes(word.try_into().unwrap())
}
#[inline]
fn le(word: &[u8]) -> u32 {
    u32::from_le_bytes(word.try_into().unwrap())
}

fn sum<const W: usize, const LITTLE: bool>(bytes: &[u8], pseudo: bool) -> u64 {
    let high = if pseudo { 0x8000_0000 } else { 0 };
    if W == 8 {
        return bytes
            .chunks_exact(8)
            .map(|p| {
                let (a, b) = if LITTLE {
                    (le(&p[4..]), le(&p[..4]))
                } else {
                    (be(&p[..4]), be(&p[4..]))
                };
                u64::from(a ^ high) + u64::from(b)
            })
            .sum();
    }
    let toggle = match W {
        1 => {
            if pseudo {
                0x8080_8080
            } else {
                0
            }
        }
        2 => high | (high >> 16),
        _ => high,
    };
    let mut pieces = bytes.chunks_exact(4);
    let rest = pieces.remainder();
    let mut acc = 0_u64;
    if !rest.is_empty() {
        // Only 8- and 16-bit pixels can end in a partial word. Transform
        // the actual bytes before adding zero padding.
        let mut tail = [0_u8; 4];
        for i in 0..rest.len() {
            tail[i] = rest[if W == 2 && LITTLE { 1 - i } else { i }];
        }
        let valid = u32::MAX << (8 * (4 - rest.len()));
        acc = u64::from(u32::from_be_bytes(tail) ^ (toggle & valid));
    }
    for p in &mut pieces {
        let x = if !LITTLE || W == 1 {
            be(p)
        } else if W == 2 {
            le(p).rotate_left(16)
        } else {
            le(p)
        };
        acc += u64::from(x ^ toggle);
    }
    acc
}

fn checksum(x: &[u8], width: usize, little: bool, pseudo: bool, initial: u32) -> u32 {
    // At most 2^28 words plus one carry-in. Folding at the end is exact.
    let mut total = u64::from(initial)
        + match (width, little) {
            (1, _) => sum::<1, false>(x, pseudo),
            (2, true) => sum::<2, true>(x, pseudo),
            (2, false) => sum::<2, false>(x, pseudo),
            (4, true) => sum::<4, true>(x, pseudo),
            (4, false) => sum::<4, false>(x, pseudo),
            (8, true) => sum::<8, true>(x, pseudo),
            (8, false) => sum::<8, false>(x, pseudo),
            _ => unreachable!(),
        };
    while total > u64::from(u32::MAX) {
        total = (total & 0xffff_ffff) + (total >> 32);
    }
    total as u32
}

#[pyfunction]
pub fn fits_image_sum(
    data: PyReadonlyArray1<'_, u8>,
    width: usize,
    little: bool,
    pseudo: bool,
    initial: u32,
) -> PyResult<u32> {
    if !data.is_c_contiguous() || !layout(data.len(), width) {
        return Err(invalid());
    }
    Ok(checksum(data.as_slice()?, width, little, pseudo, initial))
}

// The returned tag is present only when standard keyword normalization is
// identity and Astropy's record-valued-keyword predicate must fail. All
// ambiguous cards retain the original parser.
pub(super) fn standard(image: &str) -> Option<&str> {
    let raw = &image[..8];
    let name = raw.trim_end_matches(' ');
    if matches!(name, "" | "COMMENT" | "HISTORY" | "END" | "CONTINUE") {
        return Some(name);
    }
    if !name
        .as_bytes()
        .iter()
        .all(|b| b.is_ascii_uppercase() || b.is_ascii_digit() || matches!(b, b'_' | b'-'))
        || !image[8..].starts_with("= ")
    {
        return None;
    }
    let value = image[10..].trim_start_matches(' ');
    if value.starts_with('\'') && value.contains(": ") {
        return None;
    }
    Some(name)
}

pub(super) type Cards<'a> = Vec<(&'a str, Option<&'a str>)>;

pub(super) fn scan(src: &[u8]) -> Option<Cards<'_>> {
    if src.is_empty()
        || src.len() % 80 != 0
        || src.len() > 80 * 262144
        || !src.iter().all(|b| (32..=126).contains(b))
    {
        return None;
    }
    let data = std::str::from_utf8(src).ok()?;
    let mut cards = Vec::with_capacity((src.len() / 80).min(4096));
    let mut start = 0;
    while start < data.len() {
        let mut end = start + 80;
        if data[start..end].trim_end_matches(' ') == "END" {
            break;
        }
        while end < data.len() && &data[end..end + 8] == "CONTINUE" {
            end += 80;
        }
        let card = &data[start..end];
        cards.push((card, standard(card)));
        start = end;
    }
    Some(cards)
}

#[pyfunction]
pub fn fits_cards(data: &[u8]) -> Option<Cards<'_>> {
    scan(data)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn slow(x: &[u8], width: usize, little: bool, pseudo: bool, initial: u32) -> u32 {
        let mut bytes = x.to_vec();
        for pixel in bytes.chunks_exact_mut(width) {
            if little {
                pixel.reverse();
            }
            if pseudo {
                pixel[0] ^= 128;
            }
        }
        let mut s = initial;
        for word in bytes.chunks(4) {
            let mut tmp = [0; 4];
            tmp[..word.len()].copy_from_slice(word);
            let (next, over) = s.overflowing_add(u32::from_be_bytes(tmp));
            s = next + u32::from(over);
        }
        s
    }

    #[test]
    fn all_pixel_layouts_and_trailing_lengths() {
        let bytes: Vec<u8> = (0..512).map(|x| (x * 131 + 7) as u8).collect();
        for w in [1, 2, 4, 8] {
            for little in [false, true] {
                for pseudo in [false, true] {
                    for initial in [0, 1, 0x1234fedc, u32::MAX] {
                        for n in (0..=512).step_by(w) {
                            let x = &bytes[..n];
                            assert_eq!(
                                checksum(x, w, little, pseudo, initial),
                                slow(x, w, little, pseudo, initial)
                            );
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn every_detector_count_and_zero_representations() {
        let x: Vec<_> = (0..=u16::MAX).flat_map(u16::to_le_bytes).collect();
        let mut encoded = vec![0; x.len()];
        let mut decoded = vec![0; x.len()];
        transcode::<2>(&x, &mut encoded, true, false);
        for (i, p) in encoded.chunks_exact(2).enumerate() {
            assert_eq!(p, ((i as i32 - 32768) as i16).to_be_bytes());
        }
        transcode::<2>(&encoded, &mut decoded, true, true);
        assert_eq!(decoded, x);
        assert_eq!(checksum(&[0; 8], 1, false, false, 0), 0);
        assert_eq!(checksum(&[255; 8], 1, false, false, 0), u32::MAX);
        assert_eq!(checksum(&[255; 8], 1, false, false, 1), 1);
    }

    #[test]
    fn continuation_and_ambiguous_keywords() {
        let src = format!(
            "{:80}{:80}{:80}{:80}{:80}",
            "TARGET  = 'A&'", "CONTINUE  'B'", "DP1     = 'AXIS.1: 1'", "END", "EXTRA"
        );
        let cards = scan(src.as_bytes()).unwrap();
        assert_eq!(cards.len(), 2);
        assert_eq!(cards[0].0.len(), 160);
        assert_eq!(cards[0].1, Some("TARGET"));
        assert_eq!(cards[1].1, None);
        assert_eq!(scan(&[255; 80]), None);
        assert_eq!(scan(b"partial"), None);
    }
}
