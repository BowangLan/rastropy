//! Conservative parsing of canonical sexagesimal and decimal Unicode rows.
//!
//! The adapter retains sexagesimal arithmetic, unit construction and fallback.
use numpy::{
    IntoPyArray, PyArray1, PyArray2, PyArrayDescrMethods, PyArrayMethods, PyUntypedArrayMethods,
};
use pyo3::{
    exceptions::{PyMemoryError, PyValueError},
    prelude::*,
    types::{PyBool, PyList, PyString, PyTuple},
};
use std::collections::TryReserveError;

// One snapshot is at most 128,000,000 bytes (< 128 MiB). Larger public inputs
// may be chunked by their Python owner; the kernel never silently trims rows.
const MAX_ROWS: usize = 1_000_000;
const MAX_WIDTH: usize = 32;
const MAX_SNAPSHOT_BYTES: usize = 128 * 1024 * 1024;

type ComponentArrays<'py> = (
    Bound<'py, PyArray1<u8>>,
    Bound<'py, PyArray1<u16>>,
    Bound<'py, PyArray1<u8>>,
    Bound<'py, PyArray1<u32>>,
    Bound<'py, PyArray1<u32>>,
);

#[derive(Debug, PartialEq, Eq)]
struct Row {
    negative: u8,
    major: u16,
    minute: u8,
    second_numerator: u32,
    second_scale: u32,
}

#[derive(Debug, PartialEq, Eq)]
struct Components {
    negative: Vec<u8>,
    major: Vec<u16>,
    minute: Vec<u8>,
    second_numerator: Vec<u32>,
    second_scale: Vec<u32>,
}

impl Components {
    fn with_capacity(n: usize) -> Result<Self, TryReserveError> {
        let mut result = Self {
            negative: Vec::new(),
            major: Vec::new(),
            minute: Vec::new(),
            second_numerator: Vec::new(),
            second_scale: Vec::new(),
        };
        result.negative.try_reserve_exact(n)?;
        result.major.try_reserve_exact(n)?;
        result.minute.try_reserve_exact(n)?;
        result.second_numerator.try_reserve_exact(n)?;
        result.second_scale.try_reserve_exact(n)?;
        Ok(result)
    }

    fn push(&mut self, row: Row) {
        self.negative.push(row.negative);
        self.major.push(row.major);
        self.minute.push(row.minute);
        self.second_numerator.push(row.second_numerator);
        self.second_scale.push(row.second_scale);
    }
}

fn supported_shape(n: usize, width: usize) -> bool {
    n <= MAX_ROWS
        && (1..=MAX_WIDTH).contains(&width)
        && n.checked_mul(width)
            .and_then(|words| words.checked_mul(std::mem::size_of::<u32>()))
            .is_some_and(|bytes| bytes <= MAX_SNAPSHOT_BYTES && bytes <= isize::MAX as usize)
}

fn uint(row: &[u32], at: &mut usize, maximum: u32) -> Option<u32> {
    let start = *at;
    let mut value = 0_u32;
    while let Some(&word) = row.get(*at) {
        if !(u32::from(b'0')..=u32::from(b'9')).contains(&word) {
            break;
        }
        value = value.checked_mul(10)?.checked_add(word - u32::from(b'0'))?;
        if value > maximum {
            return None;
        }
        *at += 1;
    }
    (*at > start).then_some(value)
}

fn parse_row(padded: &[u32], hour: bool) -> Option<Row> {
    // NumPy U strings are fixed-width UCS-4. Zero is padding only when every
    // following word is also zero; an interior NUL is never silently removed.
    let end = padded
        .iter()
        .position(|&word| word == 0)
        .unwrap_or(padded.len());
    if padded[end..].iter().any(|&word| word != 0) {
        return None;
    }
    let row = &padded[..end];
    if row.is_empty() || row.iter().any(|&word| word > 0x7f) {
        return None;
    }
    let mut at = 0;
    let negative = match row[0] {
        0x2d => {
            at = 1;
            1
        }
        0x2b => {
            at = 1;
            0
        }
        _ => 0,
    };
    let major = uint(row, &mut at, if hour { 23 } else { 359 })?;
    let separator = *row.get(at)?;
    if !matches!(separator, 0x3a | 0x20) {
        return None;
    }
    at += 1;
    let minute = uint(row, &mut at, 59)?;
    if row.get(at) != Some(&separator) {
        return None;
    }
    at += 1;
    let mut second_numerator = uint(row, &mut at, 59)?;
    let mut second_scale = 1_u32;
    if row.get(at) == Some(&u32::from(b'.')) {
        at += 1;
        let start = at;
        while let Some(&word) = row.get(at) {
            if !(u32::from(b'0')..=u32::from(b'9')).contains(&word) || at - start == 6 {
                return None;
            }
            second_numerator = second_numerator * 10 + word - u32::from(b'0');
            second_scale *= 10;
            at += 1;
        }
        if at == start {
            return None;
        }
    }
    if at != row.len() {
        return None;
    }
    Some(Row {
        negative,
        major: major as u16,
        minute: minute as u8,
        second_numerator,
        second_scale,
    })
}

fn parse_rows(
    words: &[u32],
    n: usize,
    width: usize,
    hour: bool,
) -> Result<Option<Components>, TryReserveError> {
    if !supported_shape(n, width) || n.checked_mul(width) != Some(words.len()) {
        return Ok(None);
    }
    let mut output = Components::with_capacity(n)?;
    for row in words.chunks_exact(width) {
        let Some(parsed) = parse_row(row, hour) else {
            return Ok(None);
        };
        output.push(parsed);
    }
    Ok(Some(output))
}

/// Accept an existing native-endian aligned C-contiguous uint32[n, width]
/// array. No __array__, __bool__, string conversion, or user iterator is called.
/// Unsupported content or resource bounds return None for the whole batch.
/// Malformed private buffer arguments raise ValueError. No float arithmetic is
/// performed; all returned component arrays have their own storage.
#[pyfunction]
pub fn angle_sexagesimal_components<'py>(
    py: Python<'py>,
    words: &Bound<'py, PyAny>,
    hour: &Bound<'py, PyAny>,
) -> PyResult<Option<ComponentArrays<'py>>> {
    let hour = mode(hour)?;
    let Some((owned, n, width)) = snapshot(words)? else {
        return Ok(None);
    };
    // All Python buffer reads finish before releasing the GIL. Only owned
    // integer data is inspected by the parser while detached.
    let parsed = py.detach(move || parse_rows(&owned, n, width, hour));
    let parsed = parsed
        .map_err(|_| PyMemoryError::new_err("could not allocate native angle component arrays"))?;
    Ok(parsed.map(|result| arrays(py, result)))
}

fn arrays(py: Python<'_>, result: Components) -> ComponentArrays<'_> {
    (
        result.negative.into_pyarray(py),
        result.major.into_pyarray(py),
        result.minute.into_pyarray(py),
        result.second_numerator.into_pyarray(py),
        result.second_scale.into_pyarray(py),
    )
}

type Snapshot = (Vec<u32>, usize, usize);

fn mode(hour: &Bound<'_, PyAny>) -> PyResult<bool> {
    Ok(hour
        .cast::<PyBool>()
        .map_err(|_| PyValueError::new_err("native angle mode must be a Python bool"))?
        .is_true())
}

fn snapshot(words: &Bound<'_, PyAny>) -> PyResult<Option<Snapshot>> {
    let array = words.cast::<PyArray2<u32>>().map_err(|_| {
        PyValueError::new_err("native angle words must be a two-dimensional uint32 array")
    })?;
    if array.dtype().is_native_byteorder() != Some(true)
        || !array.is_c_contiguous()
        || array.data().align_offset(std::mem::align_of::<u32>()) != 0
    {
        return Err(PyValueError::new_err(
            "native angle words must be native-endian, aligned and C-contiguous",
        ));
    }
    let n = array.shape()[0];
    let width = array.shape()[1];
    // Reject unsupported dimensions before borrowing, scanning, or allocating
    // the owned snapshot. An empty n is allowed when 1 <= width <= 32.
    if !supported_shape(n, width) {
        return Ok(None);
    }
    let owned = {
        let borrowed = array
            .try_readonly()
            .map_err(|_| PyValueError::new_err("native angle words cannot be mutably borrowed"))?;
        let source = borrowed
            .as_slice()
            .map_err(|_| PyValueError::new_err("native angle words must be C-contiguous"))?;
        let mut owned = Vec::new();
        owned.try_reserve_exact(source.len()).map_err(|_| {
            PyMemoryError::new_err("could not allocate native angle input snapshot")
        })?;
        owned.extend_from_slice(source);
        owned
    };
    Ok(Some((owned, n, width)))
}

/// Convert the compact J prefix notation into the same space-separated
/// components used by SkyCoord. Reject ambiguous digits without a period.
fn compact(part: &[u32], signed: bool, hour: bool) -> Option<Row> {
    let offset = usize::from(signed);
    let integral = part.iter().position(|&c| c == 46).unwrap_or(part.len());
    let digits = integral.checked_sub(offset)?;
    if !(digits == 6 || (!signed && digits == 7))
        || part.len() > integral + 3
        || !part[offset..integral].iter().all(|v| (48..=57).contains(v))
    {
        return None;
    }
    let mut buf = [0; 12];
    let split = integral - 4;
    buf[..split].copy_from_slice(&part[..split]);
    buf[split] = 32;
    buf[split + 1..split + 3].copy_from_slice(&part[split..split + 2]);
    buf[split + 3] = 32;
    buf[split + 4..part.len() + 2].copy_from_slice(&part[split + 2..]);
    parse_row(&buf, hour)
}

fn parse_pair(padded: &[u32], hour: bool) -> Option<(Row, Row)> {
    let end = padded.iter().position(|&x| x == 0).unwrap_or(padded.len());
    let text = &padded[..end];
    if text.is_empty() || padded[end..].iter().any(|&x| x != 0) {
        return None;
    }
    let (ra, dec) = if text[0] == u32::from(b'J') {
        let split = text.iter().position(|&x| matches!(x, 43 | 45))?;
        (
            compact(&text[1..split], false, hour)?,
            compact(&text[split..], true, false)?,
        )
    } else {
        // Exactly two colon fields or six space-separated fields. Other
        // splitting rules, including overloaded +/- notation, stay upstream.
        let mut spaces = text
            .iter()
            .enumerate()
            .filter_map(|(i, &x)| (x == 32).then_some(i));
        let first = spaces.next()?;
        let split = if spaces.next().is_some() {
            let third = spaces.next()?;
            if spaces.count() != 2 {
                return None;
            }
            third
        } else {
            first
        };
        (
            parse_row(&text[..split], hour)?,
            parse_row(&text[split + 1..], false)?,
        )
    };
    if ra.negative != 0
        || dec.major > 90
        || (dec.major == 90 && (dec.minute != 0 || dec.second_numerator != 0))
    {
        return None;
    }
    Some((ra, dec))
}

fn pairs(
    words: &[u32],
    n: usize,
    width: usize,
    hour: bool,
) -> Result<Option<(Components, Components)>, TryReserveError> {
    if !supported_shape(n, width) || n.checked_mul(width) != Some(words.len()) {
        return Ok(None);
    }
    let mut lon = Components::with_capacity(n)?;
    let mut lat = Components::with_capacity(n)?;
    for text in words.chunks_exact(width) {
        let Some((a, b)) = parse_pair(text, hour) else {
            return Ok(None);
        };
        lon.push(a);
        lat.push(b);
    }
    Ok(Some((lon, lat)))
}

#[pyfunction]
pub fn skycoord_sexagesimal_components<'py>(
    py: Python<'py>,
    words: &Bound<'py, PyAny>,
    hour: &Bound<'py, PyAny>,
) -> PyResult<Option<(ComponentArrays<'py>, ComponentArrays<'py>)>> {
    let hour = mode(hour)?;
    let Some((owned, n, width)) = snapshot(words)? else {
        return Ok(None);
    };
    let parsed = py
        .detach(move || pairs(&owned, n, width, hour))
        .map_err(|_| PyMemoryError::new_err("could not allocate native coordinate components"))?;
    Ok(parsed.map(|(lon, lat)| (arrays(py, lon), arrays(py, lat))))
}

#[cfg(test)]
mod pair_tests {
    use super::*;
    fn check(s: &str, hour: bool) -> Option<(Row, Row)> {
        parse_pair(&s.chars().map(u32::from).collect::<Vec<_>>(), hour)
    }
    #[test]
    fn compact_angles_and_boundaries() {
        let a = check("J235959.99-000000.0", true).unwrap();
        assert_eq!(a.0.second_numerator, 5999);
        assert_eq!(a.1.negative, 1);
        assert_eq!(Some(a), check("23 59 59.99 -00 00 00.0", true));
        assert_eq!(
            check("J3595959+900000", false),
            check("359:59:59 +90:00:00", false)
        );
        assert!(check("J3595959+900000", false).is_some());
        for bad in [
            "J+",
            "J1-1",
            "J.0-0",
            "J240000+900000",
            "J235959+900000.01",
            "J120000-900001",
            "J123456.123-001212",
            "J000000-001234.000",
            "J000000.00+121212.",
            "J120000+123456\0X",
            "01:01:01 02:01:60",
            "1:2:3  4:5:6",
            "-1 2 3 -4 5 6",
        ] {
            assert!(check(bad, true).is_none(), "{bad}");
        }
    }
    #[test]
    fn failed_pair_is_atomic() {
        let text: Vec<_> = "J120000+900000J120000+900001"
            .chars()
            .map(u32::from)
            .collect();
        assert!(pairs(&text, 2, 14, true).unwrap().is_none());
        assert!(pairs(&text, 1, 14, true).unwrap().is_none());
        assert!(pairs(&[], 0, 0, true).unwrap().is_none());
        assert!(pairs(&[], MAX_ROWS + 1, 1, true).unwrap().is_none());
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn words(text: &str) -> Vec<u32> {
        text.chars().map(u32::from).collect()
    }

    fn row(text: &str, hour: bool) -> Option<Row> {
        parse_row(&words(text), hour)
    }

    fn expected(negative: u8, major: u16, minute: u8, num: u32, scale: u32) -> Row {
        Row {
            negative,
            major,
            minute,
            second_numerator: num,
            second_scale: scale,
        }
    }

    #[test]
    fn zero_sign_is_independent_of_magnitude() {
        for suffix in ["0:0:0", "00:00:00.0", "0 0 0.000000"] {
            for hour in [false, true] {
                let positive = row(suffix, hour).unwrap();
                let explicit_positive = row(&format!("+{suffix}"), hour).unwrap();
                let negative = row(&format!("-{suffix}"), hour).unwrap();
                assert_eq!(positive.negative, 0);
                assert_eq!(explicit_positive, positive);
                assert_eq!(negative.negative, 1);
                assert_eq!(negative.major, 0);
                assert_eq!(negative.minute, 0);
                assert_eq!(negative.second_numerator, 0);
                assert_eq!(negative.second_scale, positive.second_scale);
            }
        }
        assert_eq!(row("-0:1:2.3", false), Some(expected(1, 0, 1, 23, 10)));
        assert_eq!(
            row("-0:0:0.000001", true),
            Some(expected(1, 0, 0, 1, 1_000_000))
        );
    }

    #[test]
    fn both_separators_and_both_major_domains() {
        assert_eq!(
            row("359:59:59.999999", false),
            Some(expected(0, 359, 59, 59_999_999, 1_000_000))
        );
        assert_eq!(row("-359 59 59", false), Some(expected(1, 359, 59, 59, 1)));
        assert_eq!(
            row("+23:59:59.999999", true),
            Some(expected(0, 23, 59, 59_999_999, 1_000_000))
        );
        assert_eq!(row("23 59 59", true), Some(expected(0, 23, 59, 59, 1)));
        assert_eq!(row("24:00:00", true), None);
        assert_eq!(row("24:00:00", false), Some(expected(0, 24, 0, 0, 1)));
        assert_eq!(row("360:00:00", false), None);
    }

    #[test]
    fn fractions_are_exact_integer_numerator_and_power_of_ten() {
        for (text, numerator, scale) in [
            ("1:2:3", 3, 1),
            ("1:2:3.0", 30, 10),
            ("1:2:3.01", 301, 100),
            ("1:2:3.007", 3007, 1000),
            ("1:2:3.0001", 30001, 10000),
            ("1:2:3.00001", 300001, 100000),
            ("1:2:3.000001", 3000001, 1000000),
        ] {
            assert_eq!(row(text, false), Some(expected(0, 1, 2, numerator, scale)));
        }
    }

    #[test]
    fn leading_zeros_and_exact_width_without_terminator_are_supported() {
        assert_eq!(
            row("0001:0002:0003.000004", false),
            Some(expected(0, 1, 2, 3_000_004, 1_000_000))
        );
        let mut padded = words("-1:2:3.4");
        padded.resize(MAX_WIDTH, 0);
        assert_eq!(parse_row(&padded, false), Some(expected(1, 1, 2, 34, 10)));
        let exactly_32 = format!("{}1:2:3", "0".repeat(27));
        assert_eq!(exactly_32.len(), 32);
        assert_eq!(row(&exactly_32, false), Some(expected(0, 1, 2, 3, 1)));
        assert!(parse_rows(&words(&exactly_32), 1, MAX_WIDTH, false)
            .unwrap()
            .is_some());
        padded.resize(MAX_WIDTH + 1, 0);
        assert!(parse_rows(&padded, 1, MAX_WIDTH + 1, false)
            .unwrap()
            .is_none());
    }

    #[test]
    fn unsupported_ascii_syntax_is_not_partially_parsed() {
        for text in [
            "",
            "+",
            "-",
            "1",
            "1:2",
            "1:2:",
            ":2:3",
            "1::3",
            "1:2:3:4",
            " 1:2:3",
            "1:2:3 ",
            "1 :2:3",
            "1: 2:3",
            "1:2 :3",
            "1:2: 3",
            "1  2 3",
            "1 2  3",
            "1:2 3",
            "1 2:3",
            "1\t2\t3",
            "1\n2\n3",
            "++1:2:3",
            "+-1:2:3",
            "--1:2:3",
            "1:+2:3",
            "1:-2:3",
            "1:2:-3",
            "1:2:+3",
            "1:2:.3",
            "1:2:3.",
            "1:2:3..0",
            "1:2:3.0000000",
            "1:2:3.1e0",
            "1:2:3e0",
            "1:2:nan",
            "1:2:inf",
            "1d2m3s",
            "1:2:3h",
            "1:60:0",
            "1:2:60",
            "1:2:60.0",
            "999999999999999999999999999999:0:0",
        ] {
            assert_eq!(row(text, false), None, "unexpectedly accepted {text:?}");
        }
    }

    #[test]
    fn nul_and_unicode_are_conservative_fallbacks() {
        assert_eq!(parse_row(&[0, 0], false), None);
        assert_eq!(row("1:2:3\0\0", false), Some(expected(0, 1, 2, 3, 1)));
        for text in [
            "1:2\0:3",
            "1:2:3\0x",
            "−1:2:3",
            "１:2:3",
            "1\u{a0}2 3",
            "1:2:٣",
        ] {
            assert_eq!(row(text, false), None, "unexpectedly accepted {text:?}");
        }
        for invalid in [0xd800, 0x110000, u32::MAX] {
            let mut invalid_row = words("1:2:3");
            invalid_row[2] = invalid;
            assert_eq!(parse_row(&invalid_row, false), None);
        }
    }

    #[test]
    fn batch_failure_discards_preceding_valid_rows() {
        let mut input = words("1:2:3");
        input.extend(words("4:5:6"));
        let parsed = parse_rows(&input, 2, 5, false).unwrap().unwrap();
        assert_eq!(parsed.negative, [0, 0]);
        assert_eq!(parsed.major, [1, 4]);
        assert_eq!(parsed.minute, [2, 5]);
        assert_eq!(parsed.second_numerator, [3, 6]);
        assert_eq!(parsed.second_scale, [1, 1]);
        input[8] = u32::from(b'-');
        assert!(parse_rows(&input, 2, 5, false).unwrap().is_none());
    }

    #[test]
    fn empty_batch_and_resource_preflight_do_not_require_large_allocation() {
        let empty = parse_rows(&[], 0, 1, false).unwrap().unwrap();
        assert!(empty.major.is_empty());
        assert!(supported_shape(MAX_ROWS, MAX_WIDTH));
        assert!(!supported_shape(MAX_ROWS + 1, MAX_WIDTH));
        assert!(!supported_shape(1, MAX_WIDTH + 1));
        assert!(!supported_shape(0, 0));
        assert!(!supported_shape(usize::MAX, 1));
        assert!(!supported_shape(1, usize::MAX));
        assert!(parse_rows(&[], 1, 1, false).unwrap().is_none());
        assert!(parse_rows(&[], 0, 0, false).unwrap().is_none());
        assert!(parse_rows(&[], MAX_ROWS + 1, MAX_WIDTH, false)
            .unwrap()
            .is_none());
    }
}

// Bound both operands before a single binary64 division. With at most 15
// digits the integer numerator and power of ten are exactly representable.
// The scalar Angle lexer converts the positive literal and applies its sign.
fn decimal(text: &[u32], latitude: bool) -> Option<f64> {
    let (negative, digits) = match text.split_first()? {
        (45, rest) if latitude => (true, rest),
        (43, rest) => (false, rest),
        _ => (false, text),
    };
    let dot = digits.iter().position(|&word| word == 46)?;
    let places = digits.len() - dot - 1;
    if !(1..=3).contains(&dot) || !(1..=12).contains(&places) {
        return None;
    }
    let mut number = 0_u64;
    for &word in digits[..dot].iter().chain(&digits[dot + 1..]) {
        let digit = word.wrapping_sub(48);
        if digit > 9 {
            return None;
        }
        number = number * 10 + u64::from(digit);
    }
    let scale = 10_u64.pow(places as u32);
    if (latitude && number > 90 * scale) || (!latitude && number >= 360 * scale) {
        return None;
    }
    let value = (number as f64) / (scale as f64);
    Some(if negative { -value } else { value })
}

fn decimal_pair(padded: &[u32]) -> Option<(f64, f64)> {
    let end = padded.iter().position(|&c| c == 0).unwrap_or(padded.len());
    let text = &padded[..end];
    if padded[end..].iter().any(|&c| c != 0) {
        return None;
    }
    let split = text.iter().position(|&c| c == 32)?;
    Some((
        decimal(&text[..split], false)?,
        decimal(&text[split + 1..], true)?,
    ))
}

type DegreeColumns<'py> = (Bound<'py, PyArray1<f64>>, Bound<'py, PyArray1<f64>>);

fn degree_buffers(n: usize) -> PyResult<(Vec<f64>, Vec<f64>)> {
    let mut ra = Vec::new();
    let mut dec = Vec::new();
    for axis in [&mut ra, &mut dec] {
        axis.try_reserve_exact(n)
            .map_err(|_| PyMemoryError::new_err("could not allocate degree columns"))?;
    }
    Ok((ra, dec))
}

/// Parse ordinary Python target lists without first materializing a NumPy
/// Unicode array. No Python string or borrowed pointer escapes the iteration.
#[pyfunction]
pub fn skycoord_text_rows<'py>(
    py: Python<'py>,
    data: &Bound<'py, PyAny>,
    decimal: &Bound<'py, PyAny>,
    hour: &Bound<'py, PyAny>,
) -> PyResult<Option<Bound<'py, PyTuple>>> {
    let decimal = mode(decimal)?;
    let hour = mode(hour)?;
    let list = data.cast_exact::<PyList>().ok();
    let tuple = data.cast_exact::<PyTuple>().ok();
    let n = match (list, tuple) {
        (Some(rows), _) => rows.len(),
        (_, Some(rows)) => rows.len(),
        _ => return Ok(None),
    };
    if (decimal && hour) || !(256..=MAX_ROWS).contains(&n) {
        return Ok(None);
    }
    let ascii = pyo3::intern!(py, "isascii");
    let scan = |accept: &mut dyn FnMut(&[u32]) -> bool| -> PyResult<bool> {
        let mut scratch = [0_u32; MAX_WIDTH];
        for i in 0..n {
            let value = match (list, tuple) {
                (Some(rows), _) => rows.get_item(i)?,
                (_, Some(rows)) => rows.get_item(i)?,
                _ => unreachable!(),
            };
            let Ok(text) = value.cast_exact::<PyString>() else {
                return Ok(false);
            };
            // Reject before UTF-8 conversion. Non-ASCII strings can otherwise
            // acquire a cached byte representation even on a declined call.
            if !text.call_method0(ascii)?.is_truthy()? {
                return Ok(false);
            }
            let bytes = text.to_str()?.as_bytes();
            let Some(row) = scratch.get_mut(..bytes.len()) else {
                return Ok(false);
            };
            // A NUL in str is content, never NumPy fixed-width padding.
            for (slot, &byte) in row.iter_mut().zip(bytes) {
                if byte == 0 {
                    return Ok(false);
                }
                *slot = u32::from(byte);
            }
            if !accept(row) {
                return Ok(false);
            }
        }
        Ok(true)
    };
    if decimal {
        let (mut ra, mut dec) = degree_buffers(n)?;
        if !scan(&mut |row| {
            let Some((x, y)) = decimal_pair(row) else {
                return false;
            };
            ra.push(x);
            dec.push(y);
            true
        })? {
            return Ok(None);
        }
        return Ok(Some(
            (ra.into_pyarray(py), dec.into_pyarray(py)).into_pyobject(py)?,
        ));
    }

    let allocate = || {
        Components::with_capacity(n)
            .map_err(|_| PyMemoryError::new_err("could not allocate native coordinate components"))
    };
    let (mut lon, mut lat) = (allocate()?, allocate()?);
    if !scan(&mut |row| {
        let Some((a, b)) = parse_pair(row, hour) else {
            return false;
        };
        lon.push(a);
        lat.push(b);
        true
    })? {
        return Ok(None);
    }
    Ok(Some((arrays(py, lon), arrays(py, lat)).into_pyobject(py)?))
}

/// Parse only whole batches of two fixed-point ICRS degree fields.
#[pyfunction]
pub fn skycoord_decimal_degrees<'py>(
    py: Python<'py>,
    words: &Bound<'py, PyAny>,
) -> PyResult<Option<DegreeColumns<'py>>> {
    let Some((owned, n, width)) = snapshot(words)? else {
        return Ok(None);
    };
    let (mut ra, mut dec) = degree_buffers(n)?;
    let columns = py.detach(move || {
        for row in owned.chunks_exact(width) {
            let (lon, lat) = decimal_pair(row)?;
            ra.push(lon);
            dec.push(lat);
        }
        Some((ra, dec))
    });
    Ok(columns.map(|(x, y)| (x.into_pyarray(py), y.into_pyarray(py))))
}

#[cfg(test)]
mod decimal_tests {
    use super::*;
    fn parse(s: &str) -> Option<(f64, f64)> {
        decimal_pair(&s.chars().map(u32::from).collect::<Vec<_>>())
    }
    #[test]
    fn signed_zero_padding_and_extremes() {
        let (x, y) = parse("+359.999999999999 -00.0\0\0").unwrap();
        assert_eq!(x, 359.999999999999);
        assert_eq!(y.to_bits(), (-0.0_f64).to_bits());
        assert_eq!(parse("0.0 -90.00"), Some((0., -90.)));
        assert_eq!(parse("001.000000000001 +90.0"), Some((1.000000000001, 90.)));
    }
    #[test]
    fn reject_noncanonical_or_invalid_decimal() {
        for bad in [
            "",
            "1.2",
            "1 2",
            "0.0  1.0",
            "1.0 -90.000000000001",
            "-0.0 0.0",
            "360.0 0.0",
            "1.0 1.0\0x",
            "1e0 2.0",
            "1.2 3.4.5",
            "0000.1 +0.2",
            "3.1 0.1234567890123",
            "1.0 −1.0",
            "2.0 1.０",
        ] {
            assert_eq!(parse(bad), None, "{bad:?}");
        }
    }
}
