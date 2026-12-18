//! Prepare a new complex image only if the old interpolation weights still apply.
//! Borrow byte slices, including for FITS-endian and unaligned images. Do not
//! convert a signaling NaN to float64 or read a raw NumPy mask as a Rust bool.
use numpy::{Complex64, PyArray2, PyArrayMethods, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::prelude::*;
use pyo3::types::PyBytes;

const LIMIT: usize = 1 << 22;

#[inline]
fn sample<const SINGLE: bool, const BIG: bool>(src: &[u8]) -> Option<(f64, bool)> {
    if SINGLE {
        let bytes = src.try_into().ok()?;
        let bits = if BIG {
            u32::from_be_bytes(bytes)
        } else {
            u32::from_le_bytes(bytes)
        };
        let mag = bits & 0x7fff_ffff;
        if mag >= 0x7f80_0000 {
            return (mag == 0x7f80_0000 || mag >= 0x7fc0_0000).then_some((0., true));
        }
        Some((f32::from_bits(bits) as f64, false))
    } else {
        let bytes = src.try_into().ok()?;
        let bits = if BIG {
            u64::from_be_bytes(bytes)
        } else {
            u64::from_le_bytes(bytes)
        };
        let mag = bits & 0x7fff_ffff_ffff_ffff;
        if mag >= 0x7ff0_0000_0000_0000 {
            return (mag == 0x7ff0_0000_0000_0000 || mag >= 0x7ff8_0000_0000_0000)
                .then_some((0., true));
        }
        // Keep large inputs on Astropy's warning and overflow paths.
        (mag < (1023_u64 + 128) << 52).then_some((f64::from_bits(bits), false))
    }
}

fn pack<const SINGLE: bool, const BIG: bool>(
    raw: &[u8],
    mask: Option<&[u8]>,
    missing: &[u8],
    shape: [usize; 2],
    padded: [usize; 2],
    dst: &mut [Complex64],
) -> Option<()> {
    let [h, w] = shape;
    let [rows, cols] = padded;
    let offset = (rows / 2 - h / 2) * cols + cols / 2 - w / 2;
    // The ordered integer scans are independent of conversion and can be
    // vectorized. Reject the entire plane before converting a signaling NaN.
    if mask.is_none() && missing.iter().fold(0, |bits, x| bits | x) == 0 {
        if SINGLE {
            let word = |src: &[u8]| {
                let bytes = src.try_into().unwrap();
                if BIG {
                    u32::from_be_bytes(bytes)
                } else {
                    u32::from_le_bytes(bytes)
                }
            };
            if raw
                .chunks_exact(4)
                .map(|src| word(src) & 0x7fff_ffff)
                .max()?
                >= 0x7f80_0000
            {
                return None;
            }
            for (r, line) in raw.chunks_exact(w * 4).enumerate() {
                let start = offset + r * cols;
                for (x, to) in line.chunks_exact(4).zip(&mut dst[start..start + w]) {
                    to.re = f32::from_bits(word(x)) as f64;
                }
            }
        } else {
            let word = |src: &[u8]| {
                let bytes = src.try_into().unwrap();
                if BIG {
                    u64::from_be_bytes(bytes)
                } else {
                    u64::from_le_bytes(bytes)
                }
            };
            if raw
                .chunks_exact(8)
                .map(|src| word(src) & 0x7fff_ffff_ffff_ffff)
                .max()?
                >= (1023_u64 + 128) << 52
            {
                return None;
            }
            for (r, line) in raw.chunks_exact(w * 8).enumerate() {
                let start = offset + r * cols;
                for (x, to) in line.chunks_exact(8).zip(&mut dst[start..start + w]) {
                    to.re = f64::from_bits(word(x));
                }
            }
        }
        return Some(());
    }
    let item = if SINGLE { 4 } else { 8 };
    for (r, row) in raw.chunks_exact(w * item).enumerate() {
        let start = offset + r * cols;
        for (c, src) in row.chunks_exact(item).enumerate() {
            let (value, invalid) = sample::<SINGLE, BIG>(src)?;
            let i = r * w + c;
            let bad = invalid || mask.is_some_and(|m| m[i] != 0);
            if missing[i] != u8::from(bad) {
                return None;
            }
            if !bad {
                dst[start + c].re = value;
            }
        }
    }
    Some(())
}

#[pyfunction]
#[pyo3(signature=(image, shape, padded, big_endian, missing, mask=None))]
pub fn fft_plane<'py>(
    py: Python<'py>,
    image: PyReadonlyArray2<'py, u8>,
    shape: [usize; 2],
    padded: [usize; 2],
    big_endian: bool,
    missing: &Bound<'py, PyBytes>,
    mask: Option<PyReadonlyArray2<'py, u8>>,
) -> PyResult<Option<Bound<'py, PyArray2<Complex64>>>> {
    let [h, w] = shape;
    let [rows, cols] = padded;
    if h == 0
        || w == 0
        || h > rows
        || w > cols
        || rows > LIMIT / cols
        || image.shape()[0] != h
        || !image.is_c_contiguous()
        || missing.as_bytes().len() != h * w
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    let flags = match mask.as_ref() {
        Some(m) if m.shape() == shape && m.is_c_contiguous() => Some(m.as_slice()?),
        Some(_) => return Ok(None),
        None => None,
    };
    let bytes = image.shape()[1];
    if bytes != 4 * w && bytes != 8 * w {
        return Ok(None);
    }
    let out = PyArray2::<Complex64>::zeros(py, padded, false);
    let ok = {
        let mut handle = out.try_readwrite()?;
        let dst = handle.as_slice_mut()?;
        let raw = image.as_slice()?;
        let bad = missing.as_bytes();
        match (bytes == 4 * w, big_endian) {
            (true, true) => pack::<true, true>(raw, flags, bad, shape, padded, dst),
            (true, false) => pack::<true, false>(raw, flags, bad, shape, padded, dst),
            (false, true) => pack::<false, true>(raw, flags, bad, shape, padded, dst),
            (false, false) => pack::<false, false>(raw, flags, bad, shape, padded, dst),
        }
    };
    Ok(ok.map(|_| out))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn nonfinite_and_bounds() {
        assert_eq!(
            sample::<true, true>(&f32::INFINITY.to_be_bytes()),
            Some((0., true))
        );
        assert_eq!(
            sample::<false, false>(&f64::NAN.to_le_bytes()),
            Some((0., true))
        );
        assert!(sample::<true, false>(&0x7f80_0001u32.to_le_bytes()).is_none());
        assert!(sample::<false, true>(&0xfff0_0000_0000_0001u64.to_be_bytes()).is_none());
        assert!(sample::<false, false>(&f64::MAX.to_le_bytes()).is_none());
    }

    #[test]
    fn all_clear_keeps_negative_zero_and_checks_last_element() {
        let mut out = [Complex64::default(); 12];
        for (values, ok) in [
            ([-0_f32, 1.5, -2.0, 3.0], true),
            ([-0_f32, 1.5, -2.0, f32::NAN], false),
        ] {
            let raw: Vec<_> = values.into_iter().flat_map(f32::to_le_bytes).collect();
            assert_eq!(
                pack::<true, false>(&raw, None, &[0; 4], [2, 2], [3, 4], &mut out).is_some(),
                ok
            );
        }
        assert_eq!(out[1].re.to_bits(), (-0_f64).to_bits());
        assert_eq!(out[6].re, 3.);
    }

    #[test]
    fn centered_even_odd_mask_and_last_difference() {
        let raw: Vec<_> = [-0_f32, 1., 2., 3., 4., -5.]
            .into_iter()
            .flat_map(f32::to_be_bytes)
            .collect();
        let flags = [0, 1, 0, 0, 0, 0];
        let mut out = [Complex64::default(); 20];
        let valid = pack::<true, true>(&raw, Some(&flags), &flags, [2, 3], [5, 4], &mut out);
        assert!(valid.is_some());
        assert_eq!(out[5].re.to_bits(), (-0_f64).to_bits());
        assert_eq!(out[6].re, 0.);
        assert_eq!(out[11].re, -5.);
        let mut changed = flags;
        changed[5] = 1;
        assert!(
            pack::<true, true>(&raw, Some(&changed), &flags, [2, 3], [5, 4], &mut out).is_none()
        );
    }
}
