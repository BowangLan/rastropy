//! Lossless row dictionaries and numeric calendar text. ERFA keeps ownership
//! of the time scale, leap seconds and the two-part Julian date arithmetic.

use numpy::{
    ndarray::Array2, IntoPyArray, PyArray1, PyArray2, PyArrayDescrMethods, PyArrayMethods,
    PyReadonlyArray2, PyUntypedArrayMethods,
};
use pyo3::{exceptions::PyValueError, prelude::*};

const ROW_LIMIT: usize = 4_000_000;
const MAX_WIDTH: usize = 96;
const MAX_CELLS: usize = 128_000_000;
type Groups<'py> = (Bound<'py, PyArray1<i64>>, Bound<'py, PyArray1<i64>>);

fn bytes<'a>(x: &'a PyReadonlyArray2<'_, u8>) -> PyResult<&'a [u8]> {
    if !x.is_c_contiguous()
        || !(1..=4 * MAX_WIDTH).contains(&x.shape()[1])
        || !(1..=ROW_LIMIT).contains(&x.shape()[0])
    {
        return Err(PyValueError::new_err("expected bounded contiguous rows"));
    }
    Ok(x.as_slice()?)
}

// Open addressing for a small dictionary only. Both halves of a date are
// compared bit-for-bit. A collision can increase work or decline the batch,
// but cannot merge different instants. Limit probes even for hostile inputs.
fn dictionary(data: &[u8], width: usize, other: Option<&[u8]>) -> Option<(Vec<i64>, Vec<i64>)> {
    let n = data.len() / width;
    let limit = (n / 8).min(65536);
    if limit == 0 {
        return None;
    }
    let mut slots = vec![0u32; (2 * limit).next_power_of_two()];
    let mut rows: Vec<i64> = Vec::with_capacity(limit.min(256));
    let mut codes = Vec::with_capacity(n);
    let hash = |mut h: u64, buf: &[u8]| {
        let mut chunks = buf.chunks_exact(8);
        for chunk in chunks.by_ref() {
            h ^= u64::from_le_bytes(chunk.try_into().unwrap());
            h = h.rotate_left(19).wrapping_mul(0x9e3779b97f4a7c15);
        }
        for &b in chunks.remainder() {
            h = h.wrapping_mul(257) ^ u64::from(b);
        }
        h
    };
    for (i, row) in data.chunks_exact(width).enumerate() {
        let mut h = hash(0, row);
        if let Some(b) = other {
            h = hash(h, &b[8 * i..8 * i + 8]);
        }
        h ^= h >> 33;
        h = h.wrapping_mul(0xff51afd7ed558ccd);
        h ^= h >> 33;
        for probe in 0..=32 {
            if probe == 32 {
                return None;
            }
            let slot = (h as usize).wrapping_add(probe) & (slots.len() - 1);
            let id = slots[slot] as usize;
            if id == 0 {
                if rows.len() == limit {
                    return None;
                }
                codes.push(rows.len() as i64);
                rows.push(i as i64);
                slots[slot] = rows.len() as u32;
                break;
            }
            let j = rows[id - 1] as usize;
            if row == &data[j * width..(j + 1) * width]
                && other.map_or(true, |b| b[i * 8..i * 8 + 8] == b[j * 8..j * 8 + 8])
            {
                codes.push((id - 1) as i64);
                break;
            }
        }
    }
    Some((rows, codes))
}

#[pyfunction]
#[pyo3(signature = (data, second=None))]
pub fn time_text_groups<'py>(
    py: Python<'py>,
    data: PyReadonlyArray2<'py, u8>,
    second: Option<PyReadonlyArray2<'py, u8>>,
) -> PyResult<Option<Groups<'py>>> {
    let raw = bytes(&data)?;
    let width = data.shape()[1];
    let other = if let Some(ref b) = second {
        if width != 8 || b.shape() != data.shape() {
            return Err(PyValueError::new_err("expected matching two-part dates"));
        }
        Some(bytes(b)?)
    } else {
        None
    };
    Ok(dictionary(raw, width, other).map(|(a, b)| (a.into_pyarray(py), b.into_pyarray(py))))
}

#[derive(Clone, Copy)]
enum Token {
    Literal(u8),
    Number(u8, usize),
}

fn compile(fmt: &str, precision: usize, input: bool) -> Option<(Vec<Token>, usize)> {
    if !(1..=MAX_WIDTH).contains(&fmt.len()) || precision > 9 {
        return None;
    }
    let mut it = fmt.bytes();
    let mut width = 0;
    let mut mask = 0u16;
    let mut tokens = Vec::new();
    while let Some(c) = it.next() {
        if !(32..=126).contains(&c) {
            return None;
        }
        if c != b'%' {
            tokens.push(Token::Literal(c));
            width += 1;
            continue;
        }
        let spec = it.next()?;
        if spec == b'%' {
            // Astropy replaces all occurrences of %f before calling libc,
            // even when the preceding '%' is itself escaped.
            if fmt.contains("%%f") {
                return None;
            }
            tokens.push(Token::Literal(b'%'));
            width += 1;
            continue;
        }
        let (pos, size) = match spec {
            b'Y' => (0, 4),
            b'y' => (1, 2),
            b'm' => (2, 2),
            b'd' => (3, 2),
            b'j' => (4, 3),
            b'H' => (5, 2),
            b'M' => (6, 2),
            b'S' => (7, 2),
            b'f' => (8, precision.max(1)),
            _ => return None,
        };
        if input && (mask & (1 << pos) != 0 || mask & (1 << 8) != 0) {
            return None;
        }
        mask |= 1 << pos;
        tokens.push(Token::Number(spec, size));
        width += size;
    }
    if input {
        // Exactly one year, either ordinal or month/day, then optional clock.
        if !matches!(mask & 3, 1 | 2)
            || !matches!(mask & 28, 12 | 16)
            || !matches!(mask >> 5, 0 | 1 | 3 | 7 | 15)
        {
            return None;
        }
    }
    if width > MAX_WIDTH {
        return None;
    }
    Some((tokens, width))
}

fn lengths(y: u32) -> [u32; 12] {
    let leap = y % 4 == 0 && (y % 100 != 0 || y % 400 == 0);
    [
        31,
        28 + u32::from(leap),
        31,
        30,
        31,
        30,
        31,
        31,
        30,
        31,
        30,
        31,
    ]
}

fn number(out: &mut [u32], mut value: u32) {
    for p in out.iter_mut().rev() {
        *p = 48 + value % 10;
        value /= 10;
    }
}

fn parse(text: &[u8], tokens: &[Token], width: usize) -> Option<[u32; 7]> {
    let mut date = [0u32; 7];
    let mut at = 0;
    let mut ordinal = 0;
    for &t in tokens {
        match t {
            Token::Literal(c) => {
                if text.get(at) != Some(&c) {
                    return None;
                }
                at += 1;
            }
            Token::Number(spec, size) => {
                let len = if spec == b'f' {
                    let len = text.len().checked_sub(width - size)?;
                    if !(1..=size).contains(&len) {
                        return None;
                    }
                    len
                } else {
                    size
                };
                let mut v = 0u32;
                for &b in text.get(at..at + len)? {
                    if !b.is_ascii_digit() {
                        return None;
                    }
                    v = v * 10 + u32::from(b - b'0');
                }
                at += len;
                match spec {
                    b'Y' => date[0] = v,
                    b'y' => date[0] = if v <= 68 { 2000 + v } else { 1900 + v },
                    b'm' => date[1] = v,
                    b'd' => date[2] = v,
                    b'j' => ordinal = v,
                    b'H' => date[3] = v,
                    b'M' => date[4] = v,
                    b'S' => date[5] = v,
                    b'f' => date[6] = v * 10u32.pow((size - len) as u32),
                    _ => return None,
                }
            }
        }
    }
    if at != text.len() || date[0] == 0 || date[3] > 23 || date[4] > 59 || date[5] > 61 {
        return None;
    }
    let month_days = lengths(date[0]);
    if ordinal > 0 {
        for (i, days) in month_days.iter().enumerate() {
            if ordinal <= *days {
                date[1] = i as u32 + 1;
                date[2] = ordinal;
                break;
            }
            ordinal -= days;
        }
    }
    if !(1..=12).contains(&date[1]) || !(1..=month_days[date[1] as usize - 1]).contains(&date[2]) {
        return None;
    }
    Some(date)
}

fn iso(out: &mut [u32], fields: [u32; 7]) {
    for (pos, byte) in [
        (4, b'-'),
        (7, b'-'),
        (10, b'T'),
        (13, b':'),
        (16, b':'),
        (19, b'.'),
    ] {
        out[pos] = u32::from(byte);
    }
    for ((i, j), value) in [
        (0, 4),
        (5, 7),
        (8, 10),
        (11, 13),
        (14, 16),
        (17, 19),
        (20, 26),
    ]
    .into_iter()
    .zip(fields)
    {
        number(&mut out[i..j], value);
    }
}

#[pyfunction]
#[pyo3(signature = (raw, unit, pattern, *, nanosecond_fields=false))]
pub fn time_text_parse<'py>(
    py: Python<'py>,
    raw: PyReadonlyArray2<'py, u8>,
    unit: usize,
    pattern: &str,
    nanosecond_fields: bool,
) -> PyResult<Option<Bound<'py, PyArray2<u32>>>> {
    let data = bytes(&raw)?;
    let stride = raw.shape()[1];
    if !matches!(unit, 1 | 4) || stride % unit != 0 || stride / unit > MAX_WIDTH {
        return Ok(None);
    }
    let precision = if nanosecond_fields { 9 } else { 6 };
    let Some((tokens, width)) = compile(pattern, precision, true) else {
        return Ok(None);
    };
    let columns = if nanosecond_fields { 7 } else { 30 };
    let mut output = Array2::<u32>::zeros((raw.shape()[0], columns));
    let mut ascii = [0u8; MAX_WIDTH];
    for (encoded, out) in data
        .chunks_exact(stride)
        .zip(output.as_slice_mut().unwrap().chunks_exact_mut(columns))
    {
        let text = if unit == 4 {
            for (c, w) in ascii.iter_mut().zip(encoded.chunks_exact(4)) {
                let code = u32::from_ne_bytes(w.try_into().unwrap());
                if code > 127 {
                    return Ok(None);
                }
                *c = code as u8;
            }
            &ascii[..stride / 4]
        } else {
            encoded
        };
        let len = text.iter().rposition(|&b| b != 0).map_or(0, |i| i + 1);
        let Some(fields) = parse(&text[..len], &tokens, width) else {
            return Ok(None);
        };
        if nanosecond_fields {
            out.copy_from_slice(&fields);
        } else {
            iso(out, fields);
        }
    }
    Ok(Some(output.into_pyarray(py)))
}

#[pyfunction]
pub fn time_text_format<'py>(
    py: Python<'py>,
    fields: PyReadonlyArray2<'py, i32>,
    precision: usize,
    pattern: &str,
) -> PyResult<Option<Bound<'py, PyArray2<u32>>>> {
    if !fields.is_c_contiguous()
        || fields.data().align_offset(std::mem::align_of::<i32>()) != 0
        || fields.dtype().is_native_byteorder() != Some(true)
    {
        return Err(PyValueError::new_err(
            "expected aligned native contiguous fields",
        ));
    }
    let n = fields.shape()[1];
    let Some((tokens, width)) = compile(pattern, precision, false) else {
        return Ok(None);
    };
    if fields.shape()[0] != 7 || !(1..=ROW_LIMIT).contains(&n) || n * width > MAX_CELLS {
        return Ok(None);
    }
    let f = fields.as_slice()?;
    let mut output = Array2::<u32>::zeros((n, width));
    for (i, row) in output
        .as_slice_mut()
        .unwrap()
        .chunks_exact_mut(width)
        .enumerate()
    {
        let y = f[i];
        let m = f[n + i];
        let d = f[2 * n + i];
        if !(1000..=9999).contains(&y)
            || !(1..=12).contains(&m)
            || !(1..=31).contains(&d)
            || !(0..24).contains(&f[3 * n + i])
            || !(0..60).contains(&f[4 * n + i])
            || !(0..=61).contains(&f[5 * n + i])
            || !(0..10_i32.pow(precision as u32)).contains(&f[6 * n + i])
        {
            return Ok(None);
        }
        let mut at = 0;
        for &t in &tokens {
            match t {
                Token::Literal(b) => {
                    row[at] = u32::from(b);
                    at += 1;
                }
                Token::Number(spec, len) => {
                    let v = match spec {
                        b'Y' => y,
                        b'y' => y % 100,
                        b'm' => m,
                        b'd' => d,
                        b'j' => lengths(y as u32)[..m as usize - 1].iter().sum::<u32>() as i32 + d,
                        b'H' => f[3 * n + i],
                        b'M' => f[4 * n + i],
                        b'S' => f[5 * n + i],
                        b'f' => f[6 * n + i],
                        _ => return Ok(None),
                    };
                    number(&mut row[at..at + len], v as u32);
                    at += len;
                }
            }
        }
    }
    Ok(Some(output.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dictionary_preserves_order_and_pair_bits() {
        let a = vec![0u8; 2048];
        let mut b = a.clone();
        for i in 0..256 {
            b[8 * i + 7] = [128, 0, 128, 60][i % 4];
        }
        let (first, codes) = dictionary(&a, 8, Some(&b)).unwrap();
        assert_eq!(first, [0, 1, 3]);
        assert_eq!(codes, [0, 1, 0, 2].repeat(64));
        let mut many = a.clone();
        for i in 0..256 {
            many[i * 8] = i as u8;
        }
        assert!(dictionary(&many, 8, None).is_none());
        assert!(dictionary(&a, 8, Some(&many)).is_none());
    }

    #[test]
    fn gregorian_cycle_and_month_ends() {
        let (fmt, width) = compile("%Y%j", 6, true).unwrap();
        let mut count = 0;
        for y in 1800..2200 {
            let mut n = 0;
            for (mi, len) in lengths(y).iter().enumerate() {
                for d in 1..=*len {
                    n += 1;
                    let row = format!("{y:04}{n:03}");
                    let result = parse(row.as_bytes(), &fmt, width).unwrap();
                    assert_eq!(result, [y, mi as u32 + 1, d, 0, 0, 0, 0]);
                    count += 1;
                }
            }
        }
        assert_eq!(count, 146097);
        assert!(parse(b"1900366", &fmt, width).is_none());
        assert!(parse(b"2000000", &fmt, width).is_none());
    }

    #[test]
    fn fractional_left_alignment_and_refusals() {
        let (fmt, w) = compile("%Y-%m-%dT%H:%M:%S.%fZ", 6, true).unwrap();
        for i in 1..=6 {
            let v = format!("2016-12-31T23:59:60.{}Z", &"123456"[..i]);
            let result = parse(v.as_bytes(), &fmt, w).unwrap();
            assert_eq!(
                result,
                [
                    2016,
                    12,
                    31,
                    23,
                    59,
                    60,
                    123456 / 10u32.pow(6 - i as u32) * 10u32.pow(6 - i as u32)
                ]
            );
        }
        for s in [
            "2016-12-31T23:59:60.Z",
            "2016-12-31T23:59:60.1234567Z",
            "2019-02-29T23:59:59.123Z",
            "2019-12-31T23:59:62.123Z",
            "2019-12-31T24:00:00.123Z",
            "2019-12-31T23:59:59.123Z ",
        ] {
            assert!(parse(s.as_bytes(), &fmt, w).is_none());
        }
        for f in [
            "", "%Y", "%Y%Y%m%d", "%Y%j%d", "%Y%m%d%S", "%Y%m%d%z", "%Y%m%d%",
        ] {
            assert!(compile(f, 6, true).is_none());
        }
    }
}
