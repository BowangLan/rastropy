//! Encode scalar ECSV rows while the reference owns the header and output stream.
//! The Python caller provides contiguous, little-endian byte views. No typed
//! pointers are constructed from potentially unaligned FITS columns.
use numpy::PyReadonlyArray1;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

type Bytes<'py> = PyReadonlyArray1<'py, u8>;
type Input<'py> = (String, usize, Bytes<'py>, Option<Bytes<'py>>);

const MAX_BYTES: usize = 512 << 20;
const SENTINEL: &str = "2b=48Av%0-V3p>bX";

struct Field<'a> {
    kind: u8,
    width: usize,
    bytes: &'a [u8],
    missing: Option<&'a [u8]>,
}

fn invalid() -> PyErr {
    PyValueError::new_err("invalid ECSV column buffer")
}

fn max_width(kind: u8, width: usize) -> Option<usize> {
    match (kind, width) {
        (b'b', 1) => Some(5),
        (b'i' | b'u', 1 | 2 | 4 | 8) => Some(20),
        (b'f', 4 | 8) => Some(25),
        (b'S', 1..=4096) => Some(2 * width + 2),
        (b'U', 4..=16384) if width % 4 == 0 => Some(width + 2),
        _ => None,
    }
}

// Ryu provides the shortest significand. NumPy chooses notation using the
// *binary value*, before rounding its printed digits. For example, 1e-4f32
// is just below the long-double threshold and has to print as 1e-04.
#[inline]
fn decimal(out: &mut String, raw: &str, x: f64, max: f64) {
    if x == 0.0 || (1e-4..max).contains(&x.abs()) {
        out.push_str(raw);
        return;
    }
    let exp = if let Some((digits, power)) = raw.split_once('e') {
        out.push_str(digits);
        power.parse::<i32>().expect("Ryu decimal exponent")
    } else {
        // In this range Ryu may have chosen fixed notation instead.
        let positive = raw.strip_prefix('-').unwrap_or(raw);
        if x.is_sign_negative() {
            out.push('-');
        }
        let dot = positive.find('.').unwrap_or(positive.len());
        let mut digits = [0; 32];
        let mut count = 0;
        for b in positive.bytes().filter(|&b| b != b'.') {
            digits[count] = b;
            count += 1;
        }
        let first = digits[..count].iter().position(|&b| b != b'0').unwrap();
        let end = digits[..count].iter().rposition(|&b| b != b'0').unwrap() + 1;
        out.push(digits[first] as char);
        if first + 1 < end {
            out.push('.');
            out.push_str(std::str::from_utf8(&digits[first + 1..end]).unwrap());
        }
        dot as i32 - first as i32 - 1
    };
    out.push('e');
    out.push(if exp < 0 { '-' } else { '+' });
    if exp.abs() < 10 {
        out.push('0');
    }
    out.push_str(itoa::Buffer::new().format(exp.unsigned_abs()));
}

#[inline]
fn float(out: &mut String, bytes: &[u8]) -> Option<()> {
    let mut buf = ryu::Buffer::new();
    let (x, max, signaling) = if bytes.len() == 4 {
        let bits = u32::from_le_bytes(bytes.try_into().ok()?);
        let abs = bits & 0x7fff_ffff;
        if abs > 0x7f80_0000 {
            if abs < 0x7fc0_0000 {
                return None;
            }
            out.push_str("nan");
            return Some(());
        }
        (f32::from_bits(bits) as f64, 1e6, false)
    } else {
        let bits = u64::from_le_bytes(bytes.try_into().ok()?);
        let abs = bits & 0x7fff_ffff_ffff_ffff;
        (
            f64::from_bits(bits),
            1e16,
            abs > 0x7ff0_0000_0000_0000 && abs < 0x7ff8_0000_0000_0000,
        )
    };
    if signaling {
        return None;
    }
    if x.is_nan() {
        out.push_str("nan");
    } else if x.is_infinite() {
        out.push_str(if x.is_sign_negative() { "-inf" } else { "inf" });
    } else {
        let shortest = if bytes.len() == 4 {
            buf.format_finite(x as f32)
        } else {
            buf.format_finite(x)
        };
        decimal(out, shortest, x, max);
    }
    Some(())
}

#[inline]
fn empty(out: &mut String, quote: bool) {
    if quote {
        out.push_str("\"\"");
    }
}

fn text(out: &mut String, value: &str, sep: char, quote_empty: bool) -> Option<()> {
    let value = value.trim_end_matches('\0').trim_matches([' ', '\t']);
    if value.contains(SENTINEL) {
        // Astropy's space dialect does a row-wide sentinel substitution.
        return None;
    }
    if value.is_empty() {
        empty(out, quote_empty);
    } else if value.contains([sep, '"', '\r', '\n']) {
        out.push('"');
        for c in value.chars() {
            if c == '"' {
                out.push('"');
            }
            out.push(c);
        }
        out.push('"');
    } else {
        out.push_str(value);
    }
    Some(())
}

fn encode(fields: &[Field<'_>], n: usize, sep: char, capacity: usize) -> Option<String> {
    let mut out = String::with_capacity(capacity);
    let mut scratch = String::new();
    let mut num = itoa::Buffer::new();
    let quote_empty = sep == ' ' || fields.len() == 1;
    for i in 0..n {
        if i != 0 {
            out.push('\n');
        }
        for (j, col) in fields.iter().enumerate() {
            if j != 0 {
                out.push(sep);
            }
            if col.missing.is_some_and(|m| m[i] != 0) {
                empty(&mut out, quote_empty);
                continue;
            }
            let offset = i * col.width;
            let b = &col.bytes[offset..offset + col.width];
            macro_rules! integer {
                ($t:ty) => {
                    out.push_str(num.format(<$t>::from_le_bytes(b.try_into().ok()?)))
                };
            }
            match (col.kind, col.width) {
                (b'i', 1) => integer!(i8),
                (b'i', 2) => integer!(i16),
                (b'i', 4) => integer!(i32),
                (b'i', 8) => integer!(i64),
                (b'u', 1) => integer!(u8),
                (b'u', 2) => integer!(u16),
                (b'u', 4) => integer!(u32),
                (b'u', 8) => integer!(u64),
                (b'b', 1) => out.push_str(if b[0] == 0 { "False" } else { "True" }),
                (b'f', _) => float(&mut out, b)?,
                (b'S', _) => {
                    if !b.is_ascii() {
                        return None;
                    }
                    text(&mut out, std::str::from_utf8(b).ok()?, sep, quote_empty)?;
                }
                (b'U', _) => {
                    scratch.clear();
                    for word in b.chunks_exact(4) {
                        scratch.push(char::from_u32(u32::from_le_bytes(word.try_into().ok()?))?);
                    }
                    text(&mut out, &scratch, sep, quote_empty)?;
                }
                _ => return None,
            }
        }
    }
    Some(out)
}

/// Return a single complete body, without its final newline. No output is
/// visible until every row has succeeded. A declined body is discarded.
#[pyfunction]
pub(crate) fn ecsv_rows(columns: Vec<Input<'_>>, n: usize, sep: char) -> PyResult<Option<String>> {
    if !(1..=1 << 26).contains(&n)
        || !(1..=256).contains(&columns.len())
        || !matches!(sep, ' ' | ',')
    {
        return Err(invalid());
    }
    let mut fields = Vec::with_capacity(columns.len());
    let mut row_limit = 0_usize;
    for (label, width, values, mask) in &columns {
        if label.len() != 1 {
            return Err(invalid());
        }
        let kind = label.as_bytes()[0];
        let limit = max_width(kind, *width).ok_or_else(invalid)?;
        let bytes = values.as_slice().map_err(|_| invalid())?;
        let missing = mask
            .as_ref()
            .map(|a| a.as_slice().map_err(|_| invalid()))
            .transpose()?;
        if n.checked_mul(*width) != Some(bytes.len()) || missing.is_some_and(|m| m.len() != n) {
            return Err(invalid());
        }
        row_limit += limit + 1;
        fields.push(Field {
            kind,
            width: *width,
            bytes,
            missing,
        });
    }
    if n > MAX_BYTES / row_limit {
        return Ok(None);
    }
    let capacity = n * row_limit.min(12 * fields.len());
    Ok(encode(&fields, n, sep, capacity))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn notation_boundaries() {
        for (value, expected) in [
            (0.0_f32, "0.0"),
            (-0.0, "-0.0"),
            (1e-4, "1e-04"),
            (1e6, "1e+06"),
            (1001000.0, "1.001e+06"),
            (f32::from_bits(1), "1e-45"),
            (f32::MAX, "3.4028235e+38"),
        ] {
            let mut out = String::new();
            float(&mut out, &value.to_le_bytes()).unwrap();
            assert_eq!(out, expected);
        }
        for (value, expected) in [
            (1e-4_f64, "0.0001"),
            (1e16, "1e+16"),
            (f64::from_bits(1), "5e-324"),
            (-f64::NAN, "nan"),
        ] {
            let mut out = String::new();
            float(&mut out, &value.to_le_bytes()).unwrap();
            assert_eq!(out, expected);
        }
    }

    #[test]
    fn csv_and_decline() {
        let mut out = String::new();
        text(&mut out, " a,\"b\0", ',', false).unwrap();
        assert_eq!(out, "\"a,\"\"b\"");
        assert!(text(&mut out, SENTINEL, ' ', true).is_none());
        assert!(float(&mut out, &0x7ff0000000000001_u64.to_le_bytes()).is_none());
    }
}
