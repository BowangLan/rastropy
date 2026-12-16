//! FITS binary table X fields. Each bit is one byte in the public Boolean
//! array and one high-to-low bit in the record. The last byte is zero padded.
use numpy::{PyArray2, PyArrayMethods, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const fn expansions() -> [[u8; 8]; 256] {
    let mut values = [[0; 8]; 256];
    let mut byte = 0;
    while byte < 256 {
        let mut bit = 0;
        while bit < 8 {
            values[byte][bit] = ((byte >> (7 - bit)) & 1) as u8;
            bit += 1;
        }
        byte += 1;
    }
    values
}
static BITS: [[u8; 8]; 256] = expansions();

#[inline]
fn unpack_row(bytes: &[u8], bits: &mut [u8]) {
    let mut dst = bits.chunks_exact_mut(8);
    for (out, &value) in dst.by_ref().zip(bytes) {
        out.copy_from_slice(&BITS[value as usize]);
    }
    let tail = dst.into_remainder();
    if !tail.is_empty() {
        tail.copy_from_slice(&BITS[bytes[bytes.len() - 1] as usize][..tail.len()]);
    }
}

#[inline]
fn pack_row(bits: &[u8], bytes: &mut [u8]) {
    let mut src = bits.chunks_exact(8);
    for (chunk, dest) in src.by_ref().zip(bytes.iter_mut()) {
        // Byte i is 0 or 1. At bit positions 56..63 the eight products
        // contribute disjoint powers 2^(7-i). No lower terms can carry.
        let word = u64::from_le_bytes(chunk.try_into().unwrap());
        *dest = (word.wrapping_mul(0x8040_2010_0804_0201) >> 56) as u8;
    }
    let tail = src.remainder();
    if !tail.is_empty() {
        bytes[bytes.len() - 1] = tail
            .iter()
            .enumerate()
            .fold(0, |acc, (i, b)| acc | (b << (7 - i)));
    }
}

fn invalid() -> PyErr {
    PyValueError::new_err("expected disjoint FITS bit buffers with positive row strides")
}

/// The caller passes a uint8 view of the logical values, never a Rust bool
/// view. Noncanonical logical storage must be handled by Astropy. Validate
/// the entire input before touching an in-place column in an open file.
#[pyfunction]
pub(crate) fn fits_bits(
    input: &Bound<'_, PyArray2<u8>>,
    output: &Bound<'_, PyArray2<u8>>,
    pack: bool,
) -> PyResult<bool> {
    let (bytes, bits) = if pack {
        (output, input)
    } else {
        (input, output)
    };
    let (rows, width) = (bits.shape()[0], bits.shape()[1]);
    let stride = bytes.strides()[0];
    let dtype = numpy::dtype::<u8>(bits.py());
    if !(1..=4096).contains(&width)
        || rows == 0
        || rows > (1 << 24)
        || rows > (1 << 28) / width
        || !bytes.dtype().is(&dtype)
        || !bits.dtype().is(&dtype)
        || bits.strides() != [width as isize, 1]
        || !bits.is_c_contiguous()
        || bytes.shape() != [rows, width.div_ceil(8)]
        || bytes.strides()[1] != 1
        || stride < bytes.shape()[1] as isize
    {
        return Err(invalid());
    }
    let span = (rows - 1)
        .checked_mul(stride as usize)
        .and_then(|n| n.checked_add(bytes.shape()[1]))
        .filter(|n| *n <= isize::MAX as usize)
        .ok_or_else(invalid)?;
    let p = bytes.data() as usize;
    let q = bits.data() as usize;
    if p < q.checked_add(rows * width).ok_or_else(invalid)?
        && q < p.checked_add(span).ok_or_else(invalid)?
    {
        return Err(invalid());
    }

    let src = input.try_readonly()?;
    let mut dst = output.try_readwrite()?;
    if pack {
        let bits = src.as_slice()?;
        if bits.iter().fold(0u8, |a, b| a | b) > 1 {
            return Ok(false);
        }
        let mut bytes = dst.as_array_mut();
        for (values, mut record) in bits.chunks_exact(width).zip(bytes.rows_mut()) {
            pack_row(values, record.as_slice_mut().unwrap());
        }
    } else {
        let bytes = src.as_array();
        let bits = dst.as_slice_mut()?;
        for (record, values) in bytes.rows().into_iter().zip(bits.chunks_exact_mut(width)) {
            unpack_row(record.as_slice().unwrap(), values);
        }
    }
    Ok(true)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_byte_and_final_width() {
        for byte in 0..=255u8 {
            for width in 1..=8 {
                let mut bits = vec![255; width];
                unpack_row(&[byte], &mut bits);
                for (index, bit) in bits.iter().enumerate() {
                    assert_eq!(*bit, u8::from(byte & (128 >> index) != 0));
                }
                let mut packed = [255];
                pack_row(&bits, &mut packed);
                assert_eq!(packed[0], byte & (u8::MAX << (8 - width)));
            }
        }
    }

    #[test]
    fn every_width_round_trips_without_neighbor_writes() {
        let raw: Vec<u8> = (0..512).map(|i| (i * 137 + 93) as u8).collect();
        for width in 1..=4096usize {
            let n = width.div_ceil(8);
            let mut logical = vec![42; width + 2];
            let mut output = vec![123; n + 2];
            unpack_row(&raw[..n], &mut logical[1..=width]);
            pack_row(&logical[1..=width], &mut output[1..=n]);
            assert_eq!((logical[0], logical[width + 1]), (42, 42));
            assert_eq!((output[0], output[n + 1]), (123, 123));
            assert_eq!(output[1..n], raw[..n - 1]);
            assert_eq!(output[n], raw[n - 1] & (u8::MAX << (8 * n - width)));
        }
    }
}
