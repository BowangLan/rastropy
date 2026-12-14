//! Typed scalar ECSV extraction for Astropy's default ASCII reader.
//! The header, names, table construction and mixin reconstruction stay upstream.
//! No output escapes before the entire body has been checked.
use numpy::IntoPyArray;
use pyo3::prelude::*;
use pyo3::types::PyList;
use std::borrow::Cow;

const MAX_CELLS: usize = 1 << 26;
const MAX_BYTES: usize = 512 << 20;
const MAX_TEXT_CELLS: usize = 4_000_000;

// Astropy converts a list of strings with NumPy, which goes through
// binary64 even for binary32 destinations. Narrow once, after parsing.
fn number(token: &str) -> Option<f64> {
    let x = token.parse::<f64>().ok()?;
    if x.is_finite() {
        return Some(x);
    }
    match token {
        "inf" | "+inf" => Some(f64::INFINITY),
        "-inf" => Some(f64::NEG_INFINITY),
        "nan" | "+nan" => Some(f64::NAN),
        "-nan" => Some(-f64::NAN),
        _ => None, // including decimal overflow
    }
}

// In canonical numeric bodies consume a short fixed decimal as we scan
// it. For at most 15 digits the integer and power of ten are exact f64
// operands, so the division is the only rounding step before narrowing.
#[inline]
fn digits(bytes: &[u8], at: &mut usize, mut value: i64) -> Option<i64> {
    let start = *at;
    while let Some(&c @ b'0'..=b'9') = bytes.get(*at) {
        value = value.wrapping_mul(10).wrapping_add((c - b'0') as i64);
        *at += 1;
    }
    // No wrapping is possible for a validated 18-digit integer.
    (1..=18).contains(&(*at - start)).then_some(value)
}

#[inline]
fn fixed(bytes: &[u8], at: &mut usize) -> Option<f64> {
    const SCALE: [f64; 16] = [
        1., 1e1, 1e2, 1e3, 1e4, 1e5, 1e6, 1e7, 1e8, 1e9, 1e10, 1e11, 1e12, 1e13, 1e14, 1e15,
    ];
    let neg = bytes.get(*at) == Some(&b'-');
    *at += usize::from(neg);
    let start = *at;
    let mut value = digits(bytes, at, 0)?;
    let mut places = 0;
    if bytes.get(*at) == Some(&b'.') {
        *at += 1;
        let pos = *at;
        value = digits(bytes, at, value)?;
        places = *at - pos;
    }
    if *at - start - usize::from(places != 0) > 15 {
        return None;
    }
    let x = value as f64 / SCALE[places];
    Some(if neg { -x } else { x })
}

// One vector per column, with width selected by the validated ECSV schema.
macro_rules! numeric_columns {
    ($($variant:ident : $dtype:literal => $ty:ty),*) => {
        enum Values<'a> {
            $($variant(Vec<$ty>),)*
            F32(Vec<f32>),
            F64(Vec<f64>),
            Bool(Vec<bool>),
            Text(Vec<Cow<'a,str>>),
        }

        impl<'a> Values<'a> {
            fn create(dtype: &str, reserve: usize) -> Option<Self> {
                Some(match dtype {
                    $($dtype => Self::$variant(Vec::with_capacity(reserve)),)*
                    "float32"=> Self::F32(Vec::with_capacity(reserve)),
                    "float64"=> Self::F64(Vec::with_capacity(reserve)),
                    "bool"=> Self::Bool(Vec::with_capacity(reserve)),
                    "str"=> Self::Text(Vec::with_capacity(reserve.min(32768))),
                    _=>return None,
                })
            }

            #[inline]
            fn plain(&mut self, bytes:&[u8], at:&mut usize)->Option<()>{
                match self {
                    $(Self::$variant(v)=>{
                        let neg=bytes.get(*at)==Some(&b'-');
                        *at+=usize::from(neg);
                        let x=digits(bytes,at,0)?;
                        if neg && <$ty>::MIN==0 {return None;}
                        v.push(<$ty>::try_from(if neg {-x}else{x}).ok()?);
                    },)*
                    Self::F32(v)=>v.push(fixed(bytes,at)? as f32),
                    Self::F64(v)=>v.push(fixed(bytes,at)?),
                    Self::Bool(v)=>{
                        let rest=&bytes[*at..];
                        if rest.starts_with(b"True") {v.push(true);*at+=4;}
                        else if rest.starts_with(b"False"){v.push(false);*at+=5;}
                        else{return None;}
                    }
                    Self::Text(_)=>return None,
                }
                Some(())
            }

            fn push(&mut self, token: &str) -> Option<()> {
                match self {
                    $(Self::$variant(v) => v.push(token.parse::<$ty>().ok()?),)*
                    Self::Bool(v)=> v.push(match token {
                        "True" | "1" => true,
                        "False" | "0" => false,
                        _=>return None,
                    }),
                    Self::F64(v)=>v.push(number(token)?),
                    Self::F32(v)=>{
                        let x=number(token)?;
                        // NumPy can signal when casting out of range. Preserve
                        // the reference warning/error policy by declining.
                        if x.is_finite() && x!=0.0 &&
                            !(f32::MIN_POSITIVE as f64..=f32::MAX as f64).contains(&x.abs()) {
                            return None;
                        }
                        v.push(x as f32);
                    }
                    Self::Text(_)=>return None,
                }
                Some(())
            }

            fn append(self, py: Python<'_>, result: &Bound<'_,PyList>, mask: Option<Vec<bool>>) -> PyResult<()> {
                let mask=mask.map(|m|m.into_pyarray(py));
                match self {
                    $(Self::$variant(v) => result.append((v.into_pyarray(py),mask)),)*
                    Self::F32(v) => result.append((v.into_pyarray(py),mask)),
                    Self::F64(v) => result.append((v.into_pyarray(py),mask)),
                    Self::Bool(v) => result.append((v.into_pyarray(py),mask)),
                    Self::Text(v) => result.append(PyList::new(py,v.iter().map(|val|val.as_ref()))?),
                }
            }
        }
    }
}

numeric_columns!(
    I8:"int8"=>i8, I16:"int16"=>i16, I32:"int32"=>i32, I64:"int64"=>i64,
    U8:"uint8"=>u8, U16:"uint16"=>u16, U32:"uint32"=>u32, U64:"uint64"=>u64
);

struct Column<'a> {
    values: Values<'a>,
    mask: Option<Vec<bool>>,
}

impl<'a> Column<'a> {
    fn add(&mut self, value: Cow<'a, str>, row: usize, fill: bool) -> Option<()> {
        if let Values::Text(items) = &mut self.values {
            // Preserve the reference mask/fill and dtype inference for strings.
            items.push(value);
            return Some(());
        }
        // Do not bypass the interpreter's decimal-integer digit limit.
        if value.len() > 128 {
            return None;
        }
        let missing = value.is_empty();
        if missing && !fill {
            return None;
        }
        if missing && self.mask.is_none() {
            self.mask = Some(vec![false; row]);
        }
        if let Some(m) = &mut self.mask {
            m.push(missing);
        }
        self.values.push(if missing { "0" } else { &value })
    }
}

// Skip initial spaces exactly as csv.reader does. None as the remainder means
// end of row. Some("") means a final empty field after a comma.
fn field(s: &str, sep: u8, limit: usize) -> Option<(Cow<'_, str>, Option<&str>)> {
    let s = s.trim_start_matches(' ');
    let bytes = s.as_bytes();
    let mut end = 0;
    let value = if bytes.first() == Some(&b'"') {
        end = 1;
        let mut escaped = false;
        loop {
            let b = *bytes.get(end)?;
            if b == b'"' {
                if bytes.get(end + 1) != Some(&b'"') {
                    break;
                }
                escaped = true;
                end += 1;
            }
            end += 1;
        }
        if end - 1 > limit {
            return None;
        }
        let inner = s[1..end].trim_matches([' ', '\t']);
        end += 1;
        if escaped {
            Cow::Owned(inner.replace("\"\"", "\""))
        } else {
            Cow::Borrowed(inner)
        }
    } else {
        while end < bytes.len() && bytes[end] != sep {
            end += 1;
        }
        if end > limit {
            return None;
        }
        Cow::Borrowed(s[..end].trim_matches([' ', '\t']))
    };
    match bytes.get(end) {
        None => Some((value, None)),
        Some(&b) if b == sep => Some((value, Some(&s[end + 1..]))),
        _ => None, // noncanonical closing quote
    }
}

// Try a single pass over standard, LF-terminated numeric catalogs. Every
// terminator is consumed and checked. On any other spelling we discard
// all partial columns and let the full field parser handle the same text.
fn compact<'a>(body: &str, types: &[String], sep: u8, fill: bool) -> Option<Vec<Column<'a>>> {
    let bytes = body.as_bytes();
    let width = types.len();
    let max_rows = MAX_CELLS / width;
    let reserve = (bytes.len() / (width * 8)).min(12_000_000 / width);
    let mut cols: Vec<_> = types
        .iter()
        .map(|dtype| {
            Some(Column {
                values: Values::create(dtype, reserve)?,
                mask: None,
            })
        })
        .collect::<Option<_>>()?;
    let (mut at, mut row) = (0, 0);
    while at < bytes.len() {
        if row >= max_rows {
            return None;
        }
        for (i, col) in cols.iter_mut().enumerate() {
            let terminator = if i + 1 == width { b'\n' } else { sep };
            let c = *bytes.get(at)?;
            if c == b'"' || (sep == b',' && width > 1 && c == terminator) {
                if c == b'"' {
                    if bytes.get(at + 1) != Some(&b'"') {
                        return None;
                    }
                    at += 2;
                }
                col.add(Cow::Borrowed(""), row, fill)?;
            } else {
                col.values.plain(bytes, &mut at)?;
                if let Some(mask) = &mut col.mask {
                    mask.push(false);
                }
            }
            if bytes.get(at) != Some(&terminator) {
                return None;
            }
            at += 1;
        }
        row += 1;
    }
    (row >= 4096).then_some(cols)
}

fn decode<'a>(
    body: &'a str,
    types: &[String],
    sep: u8,
    limit: usize,
    fill: bool,
) -> Option<Vec<Column<'a>>> {
    if !(1..=256).contains(&types.len())
        || !matches!(sep, b' ' | b',')
        || body.len() > MAX_BYTES
        || limit == 0
    {
        return None;
    }
    if limit >= 20 && types.iter().all(|t| t != "str") && body.ends_with('\n') {
        if let Some(parsed) = compact(body, types, sep, fill) {
            return Some(parsed);
        }
    }
    // Python splitlines recognizes additional line breaks. Never allow them
    // through as data, even in quoted fields or apparent comments.
    if body.bytes().any(|b| matches!(b, 11 | 12 | 28..=31))
        || (!body.is_ascii() && body.contains(['\u{85}', '\u{2028}', '\u{2029}']))
    {
        return None;
    }
    let strings = types.iter().filter(|s| *s == "str").count();
    let max_rows =
        (MAX_CELLS / types.len()).min(MAX_TEXT_CELLS.checked_div(strings).unwrap_or(MAX_CELLS));
    let reserve = (body.len() / (types.len() * 8))
        .min(4_000_000 / types.len())
        .min(max_rows);
    let mut cols: Vec<_> = types
        .iter()
        .map(|dtype| {
            Some(Column {
                values: Values::create(dtype, reserve)?,
                mask: None,
            })
        })
        .collect::<Option<_>>()?;
    let mut rows = 0;
    for line in body.lines() {
        if line.contains('\r') {
            return None;
        }
        let line = line.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        if rows >= max_rows {
            return None;
        }
        let mut rest = Some(line);
        for col in &mut cols {
            let (value, next) = field(rest?, sep, limit)?;
            col.add(value, rows, fill)?;
            rest = next;
        }
        if rest.is_some() {
            return None;
        }
        rows += 1;
    }
    (rows >= 4096).then_some(cols)
}

#[pyfunction]
pub(crate) fn ecsv_columns<'py>(
    py: Python<'py>,
    text: &str,
    offset: usize,
    types: Vec<String>,
    sep: char,
    limit: usize,
    fill: bool,
) -> PyResult<Option<Bound<'py, PyList>>> {
    let Some(body) = text.get(offset..) else {
        return Ok(None);
    };
    if !sep.is_ascii() {
        return Ok(None);
    }
    let Some(cols) = decode(body, &types, sep as u8, limit, fill) else {
        return Ok(None);
    };
    let result = PyList::empty(py);
    for col in cols {
        col.values.append(py, &result, col.mask)?;
    }
    Ok(Some(result))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn compact_whole_rows_only() {
        let text = "123456789012345678 -0.0 1.00000000000001 True\n".repeat(4096);
        let names = ["int64", "float32", "float64", "bool"].map(str::to_owned);
        let cols = compact(&text, &names, b' ', true).unwrap();
        assert!(matches!(&cols[1].values,Values::F32(v) if v[0].is_sign_negative()));
        assert!(matches!(&cols[2].values,Values::F64(v) if v[0]==1.00000000000001));
        for bad in [
            "",
            "1 2 3 True",
            "1 2 3 4\n",
            "1 2 3 True\n\n",
            "9 1. 1 True\n",
            "1 2 3 True extra\n",
            "1000000000000000000 2 3 True\n",
            "1 0.123456789012345 0 True\n",
        ] {
            assert!(compact(bad, &names, b' ', true).is_none());
        }
        assert!(compact(&(text.clone() + "1 2 3 True\n"), &names, b' ', true).is_some());
        assert!(compact(&(text + "1 2 3 True extra\n"), &names, b' ', true).is_none());
    }

    #[test]
    fn quoted_and_empty() {
        let (x, rest) = field(" \" a,\"\"b \",", b',', 20).unwrap();
        assert_eq!(x, "a,\"b");
        assert_eq!(rest, Some(""));
        assert_eq!(field("", b',', 1).unwrap().1, None);
        assert!(field("\"abc", b' ', 10).is_none());
        assert!(field("\"a\"x", b',', 10).is_none());
        assert!(field("abc", b',', 2).is_none());
    }

    #[test]
    fn fail_closed_and_mask_order() {
        let mut text = "3 \"\"\r\n -1 0.125\n#comment\n".repeat(2048);
        let types = ["int8".to_string(), "float32".to_string()];
        let cols = decode(&text, &types, b' ', 32, true).unwrap();
        assert!(cols[0].mask.is_none());
        assert_eq!(
            cols[1].mask.as_ref().unwrap()[..4],
            [true, false, true, false]
        );
        assert!(decode(&text, &types, b' ', 32, false).is_none());
        text.push_str("128 0.0\n");
        assert!(decode(&text, &types, b' ', 32, true).is_none());
        assert!(decode("1 0.0", &types, b' ', 32, true).is_none());
    }
}
