//! Fixed decimal Julian dates. Never combine the day and remainder as one float.
use super::{arrays, checked, split_day, Pair, MJD_ZERO};
use crate::short_stack_mad::short_stack_fp_supported;
use numpy::{
    ndarray::IxDyn, Element, PyArrayDyn, PyArrayMethods, PyFixedString, PyFixedUnicode,
    PyReadonlyArrayDyn, PyUntypedArrayMethods,
};
use pyo3::{exceptions::PyValueError, prelude::*};

const LIMIT: usize = 1 << 24;
const SCALE: u64 = 10_000_000_000_000_000;

// Decimal rounds to the nearest *integer* first, ties to even. Subtracting
// this integer leaves at most 19 digits. Only that remainder becomes binary64.
#[inline]
fn ratio(num: u64, den: u64) -> f64 {
    // All powers of ten through 10^19 have at most 45 significant binary bits.
    if num <= 1 << 53 {
        return num as f64 / den as f64;
    }
    // Retain the exact remainder even when num is not representable. Put
    // the leading bit in position 52 and round the quotient just once.
    let mut shift = num.leading_zeros() - den.leading_zeros() + 53;
    let mut x = (num as u128) << shift;
    let d = den as u128;
    let mut q = (x / d) as u64;
    if q >= 1 << 53 {
        shift -= 1;
        x >>= 1;
        q >>= 1;
    }
    let twice = (x - q as u128 * d) << 1;
    q += u64::from(twice > d || (twice == d && q & 1 != 0));
    f64::from_bits(((1074 - shift as u64) << 52) + q)
}

#[inline]
fn digits(bytes: &[u8]) -> Option<u64> {
    let mut n = 0;
    for &byte in bytes {
        let d = byte.wrapping_sub(b'0');
        if d > 9 {
            return None;
        }
        n = n * 10 + d as u64;
    }
    Some(n)
}

#[inline]
fn eight(bytes: &[u8]) -> Option<u64> {
    let x = u64::from_le_bytes(bytes.try_into().ok()?) ^ 0x3030_3030_3030_3030;
    // A lane with bit 7 set fails directly. Otherwise adding 118 sets that
    // bit exactly for values >= 10, with no carry between lanes.
    if (x | x.wrapping_add(0x7676_7676_7676_7676)) & 0x8080_8080_8080_8080 != 0 {
        return None;
    }
    let pairs = (x * 10 + (x >> 8)) & 0x00ff_00ff_00ff_00ff;
    let quads = (pairs * 100 + (pairs >> 16)) & 0x0000_ffff_0000_ffff;
    Some((quads as u32 as u64) * 10_000 + (quads >> 32))
}

#[inline]
fn parse(row: &[u8], mjd: bool) -> Option<(f64, f64)> {
    let whole = if mjd { 5 } else { 7 };
    if row.len() < whole || row[0] == b'0' {
        return None;
    }
    let mut day = digits(&row[..whole])?;
    if !mjd && !(2_410_001..=2_499_999).contains(&day) {
        return None;
    }
    let mut residual = 0.;
    if row.len() > whole {
        if row[whole] != b'.' || !(whole + 2..=whole + 20).contains(&row.len()) {
            return None;
        }
        let decimals = &row[whole + 1..];
        if decimals.len() == 16 {
            let n = eight(&decimals[..8])? * 100_000_000 + eight(&decimals[8..])?;
            let up = n > SCALE / 2 || (n == SCALE / 2 && day & 1 != 0);
            let signed = n as i64 - (up as i64) * SCALE as i64;
            let f = signed as f64 / SCALE as f64;
            if !mjd {
                return Some(((day + u64::from(up)) as f64, f));
            }
            // At this precision a nonzero distance from midnight is >= 1e-16,
            // large enough to resolve the noon even at a half-day tie.
            if n != 0 {
                let delta = if up { 0.5 } else { -0.5 };
                return Some(((day + 2_400_001) as f64, f + delta));
            }
            return Some(split_day::<0>(day as f64 + MJD_ZERO, 0.));
        }
        let numerator = digits(decimals)?;
        let den = 10u64.pow(decimals.len() as u32);
        let up = numerator > den / 2 || (numerator == den / 2 && day & 1 != 0);
        day += u64::from(up);
        residual = if up {
            -ratio(den - numerator, den)
        } else {
            ratio(numerator, den)
        };
    }
    let (a, b) = split_day::<0>(day as f64, residual);
    Some(if mjd {
        split_day::<0>(a + MJD_ZERO, b)
    } else {
        (a, b)
    })
}

#[inline]
fn read<const WIDE: bool>(row: &[u8], mjd: bool) -> Option<(f64, f64)> {
    let mut ascii = [0; 32];
    let mut text = if WIDE {
        let mut union = 0_u32;
        for (dst, ch) in ascii.iter_mut().zip(row.chunks_exact(4)) {
            let code = u32::from_ne_bytes(ch.try_into().ok()?);
            union |= code;
            *dst = code as u8;
        }
        if union > 127 {
            return None;
        }
        &ascii[..row.len() / 4]
    } else {
        row
    };
    while text.last() == Some(&0) {
        text = &text[..text.len() - 1];
    }
    parse(text, mjd)
}

#[pyfunction]
pub fn julian_parse<'py>(
    py: Python<'py>,
    raw: PyReadonlyArrayDyn<'py, u8>,
    wide: bool,
    mjd: bool,
) -> PyResult<Option<Pair<'py>>> {
    let Some((&width, dims)) = raw.shape().split_last() else {
        return Err(PyValueError::new_err("missing Julian text width"));
    };
    let unit = if wide { 4 } else { 1 };
    if !raw.is_c_contiguous()
        || !(1..=6).contains(&dims.len())
        || width % unit != 0
        || !(1..=32).contains(&(width / unit))
        || !(1..=LIMIT).contains(&(raw.len() / width))
    {
        return Err(PyValueError::new_err("invalid Julian text layout"));
    }
    if !short_stack_fp_supported() {
        return Ok(None);
    }
    let out = arrays(py, dims);
    {
        let (mut x, mut y) = (out.0.readwrite(), out.1.readwrite());
        let (x, y) = (x.as_slice_mut()?, y.as_slice_mut()?);
        for (i, row) in raw.as_slice()?.chunks_exact(width).enumerate() {
            let parts = if wide {
                read::<true>(row, mjd)
            } else {
                read::<false>(row, mjd)
            };
            let Some(pair) = parts else { return Ok(None) };
            (x[i], y[i]) = pair;
        }
    }
    Ok(Some(out))
}

const fn bands() -> [[u64; 2]; 92] {
    let mut b = [[0; 2]; 92];
    let mut i = 37;
    while i <= 91 {
        let mid = 1u128 << (i - 1);
        b[i] = [(mid / 10u128.pow(11)) as u64, (mid / 10u128.pow(13)) as u64];
        i += 1;
    }
    b
}
const BAND: [[u64; 2]; 92] = bands();

// Match the 34-significant-digit decimal sum *before* the .16f formatting
// step. Rounding a value very close to a midpoint can create a fresh tie.
#[inline]
fn scaled(bits: u64, mjd: bool) -> u64 {
    let shift = 1059 - (bits >> 52);
    if shift > 91 {
        return 0;
    }
    let v = (((bits & ((1 << 52) - 1)) | (1 << 52)) as u128) * 5u128.pow(16);
    let q = (v >> shift) as u64;
    let rem = v & ((1u128 << shift) - 1);
    let mid = 1u128 << (shift - 1);
    let band = BAND[shift as usize][mjd as usize] as u128;
    let tie = rem.abs_diff(mid) <= band;
    q + if tie { q & 1 } else { u64::from(rem > mid) }
}

#[inline]
fn four<T: From<u8>>(out: &mut [T], n: u32) {
    let (hi, lo) = (n / 100, n % 100);
    out[0] = (b'0' + (hi / 10) as u8).into();
    out[1] = (b'0' + (hi % 10) as u8).into();
    out[2] = (b'0' + (lo / 10) as u8).into();
    out[3] = (b'0' + (lo % 10) as u8).into();
}

#[inline]
fn write_fraction<T: From<u8>>(out: &mut [T], n: u64) {
    let (hi, lo) = ((n / 100_000_000) as u32, (n % 100_000_000) as u32);
    four(out, hi / 10000);
    four(&mut out[4..], hi % 10000);
    four(&mut out[8..], lo / 10000);
    four(&mut out[12..], lo % 10000);
}

// Allocate the final fixed-string dtype in NumPy, retaining its normal
// ownership and strides. Only all-short columns need narrowing in Python.
fn render<T: Element, U: From<u8> + Copy + PartialEq, const WIDTH: usize>(
    py: Python<'_>,
    dims: &[usize],
    a: &[f64],
    b: &[f64],
    as_row: impl Fn(&mut T) -> &mut [U; WIDTH],
) -> PyResult<Option<(Py<PyAny>, usize)>> {
    let mjd = WIDTH == 22;
    let whole = WIDTH - 17;
    let out = PyArrayDyn::<T>::zeros(py, IxDyn(dims), false);
    let mut used = whole + 2;
    {
        let mut buffer = out.readwrite();
        let rows = buffer.as_slice_mut()?.iter_mut().map(as_row);
        for ((row, &day), &frac) in rows.zip(a).zip(b) {
            let bits = frac.to_bits() & (u64::MAX >> 1);
            if !(2410001_f64.to_bits()..=2499999_f64.to_bits()).contains(&day.to_bits())
                || day != (day as u32) as f64
                || bits > 0.5_f64.to_bits()
            {
                return Ok(None);
            }
            let mut d = day as u64;
            let mag = scaled(bits, mjd);
            let mut f = SCALE
                + if frac.is_sign_negative() {
                    SCALE - mag
                } else {
                    SCALE + mag
                };
            if mjd {
                d -= 2_400_001;
                f += SCALE / 2;
            }
            d = d + f / SCALE - 2;
            f %= SCALE;
            if !mjd {
                row[0] = b'2'.into();
                row[1] = b'4'.into();
            }
            let suffix = d as u32 % 100_000;
            row[whole - 5] = (b'0' + (suffix / 10_000) as u8).into();
            four(&mut row[whole - 4..], suffix % 10_000);
            row[whole] = b'.'.into();
            write_fraction(&mut row[whole + 1..], f);
            let mut end = WIDTH;
            while end > whole + 2 && row[end - 1] == b'0'.into() {
                end -= 1;
                row[end] = 0.into();
            }
            used = used.max(end);
        }
    }
    Ok(Some((out.into_any().unbind(), used)))
}

#[pyfunction]
pub fn julian_render(
    py: Python<'_>,
    a: PyReadonlyArrayDyn<'_, f64>,
    b: PyReadonlyArrayDyn<'_, f64>,
    wide: bool,
    mjd: bool,
) -> PyResult<Option<(Py<PyAny>, usize)>> {
    if !checked(&a)
        || !checked(&b)
        || a.shape() != b.shape()
        || !(1..=6).contains(&a.ndim())
        || !(1..=LIMIT).contains(&a.len())
    {
        return Err(PyValueError::new_err(
            "expected matching aligned contiguous Julian arrays",
        ));
    }
    if !short_stack_fp_supported() {
        return Ok(None);
    }
    let (dims, a, b) = (a.shape(), a.as_slice()?, b.as_slice()?);
    match (wide, mjd) {
        (true, true) => render(py, dims, a, b, |v: &mut PyFixedUnicode<22>| &mut v.0),
        (true, false) => render(py, dims, a, b, |v: &mut PyFixedUnicode<24>| &mut v.0),
        (false, true) => render(py, dims, a, b, |v: &mut PyFixedString<22>| &mut v.0),
        (false, false) => render(py, dims, a, b, |v: &mut PyFixedString<24>| &mut v.0),
    }
}

#[test]
fn decimal_ratio_matches_rust_parser() {
    let mut x = 13291471_u64;
    for width in 1..=19 {
        let den = 10u64.pow(width);
        for _ in 0..2048 {
            x = x.wrapping_mul(6364136223846793005).wrapping_add(1);
            let n = x % (den / 2 + 1);
            let text = format!("0.{:0width$}", n, width = width as usize);
            assert_eq!(ratio(n, den), text.parse::<f64>().unwrap(), "{text}");
        }
    }
}
