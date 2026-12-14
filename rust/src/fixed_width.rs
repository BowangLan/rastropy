//! Read selected fields from Astropy's already decoded, filtered data lines.
//! A non-ASCII line invalidates byte offsets for that input. Decline it before
//! exposing any columns. Never borrow mutable Python storage without the GIL.
use numpy::IntoPyArray;
use pyo3::prelude::*;
use pyo3::pybacked::PyBackedStr;
use pyo3::types::{PyList, PyString};

const MAX_ROWS: usize = 5_000_000;
const MAX_CELLS: usize = 32_000_000;
const MAX_BYTES: usize = 1 << 30;

type Span = (usize, Option<usize>, bool);

fn field(line: &str, start: usize, stop: Option<usize>) -> &str {
    let end = stop.unwrap_or(line.len()).min(line.len());
    // Python's str.strip() includes the four ASCII information separators.
    line[start.min(end)..end].trim_matches(|c| matches!(c, '\t'..='\r' | '\u{1c}'..=' '))
}

#[derive(Debug, PartialEq)]
enum Numbers {
    Integers(Vec<i64>),
    Floats(Vec<f64>),
}

fn decimal(value: &str) -> Option<f64> {
    if value.len() > 32
        || !value
            .bytes()
            .all(|b| matches!(b, b'0'..=b'9' | b'.' | b'+' | b'-'))
    {
        return None;
    }
    value.parse().ok()
}

/// Only infer integer or plain decimal data. Blanks, overflow, exponents,
/// nonfinite values and all other tokens take the original converter chain.
fn numbers<'a>(fields: impl ExactSizeIterator<Item = &'a str> + Clone) -> Option<Numbers> {
    let mut integers = Vec::with_capacity(fields.len());
    for item in fields.clone() {
        if item.is_empty() || item.len() > 32 {
            return None;
        }
        if item.contains('.') {
            // The reference retries the *whole* column after failing to
            // parse an integer. Re-read e.g. "-0" to keep its sign.
            drop(integers);
            let mut floats = Vec::with_capacity(fields.len());
            for value in fields {
                floats.push(decimal(value)?);
            }
            return Some(Numbers::Floats(floats));
        }
        integers.push(item.parse::<i64>().ok()?);
    }
    Some(Numbers::Integers(integers))
}

/// Numeric projections can use one pass through a much wider source.
/// The first token determines a tentative type. On any change of type,
/// including integer-to-float promotion, retry the original column logic.
fn projected_numbers(rows: &[&str], spans: &[Span]) -> Option<Vec<Numbers>> {
    let first = rows.first()?;
    let mut cols = Vec::with_capacity(spans.len());
    for &(lo, hi, infer) in spans {
        if !infer {
            return None;
        }
        cols.push(numbers(std::iter::once(field(first, lo, hi)))?);
    }
    for col in &mut cols {
        match col {
            Numbers::Integers(v) => v.reserve_exact(rows.len() - 1),
            Numbers::Floats(v) => v.reserve_exact(rows.len() - 1),
        }
    }
    for &row in &rows[1..] {
        for (col, &(lo, hi, _)) in cols.iter_mut().zip(spans) {
            let value = field(row, lo, hi);
            match col {
                Numbers::Integers(v) if value.len() <= 32 => v.push(value.parse().ok()?),
                Numbers::Floats(v) => v.push(decimal(value)?),
                _ => return None,
            }
        }
    }
    Some(cols)
}

#[pyfunction]
pub(crate) fn fixed_width_columns<'py>(
    py: Python<'py>,
    lines: &Bound<'py, PyList>,
    spans: Vec<Span>,
) -> PyResult<Option<Bound<'py, PyList>>> {
    let n = lines.len();
    if !(1..=MAX_ROWS).contains(&n)
        || spans.is_empty()
        || spans.len() > 512
        || spans.len() > MAX_CELLS / n
    {
        return Ok(None);
    }
    // Strong references to immutable strings keep the row storage pinned
    // across detach, even if the owner replaces every element of the list.
    let mut rows = Vec::with_capacity(n);
    let mut remaining = MAX_BYTES;
    for item in lines.iter() {
        let Ok(string) = item.cast_into_exact::<PyString>() else {
            return Ok(None);
        };
        let row = match PyBackedStr::try_from(string) {
            Ok(s) => s,
            Err(err) if err.is_instance_of::<pyo3::exceptions::PyUnicodeEncodeError>(py) => {
                return Ok(None);
            }
            Err(err) => return Err(err),
        };
        if row.len() > remaining || !row.is_ascii() {
            return Ok(None);
        }
        remaining -= row.len();
        rows.push(row);
    }
    let views: Vec<&str> = rows.iter().map(|s| &**s).collect();
    convert(py, &views, spans)
}

fn convert<'py>(
    py: Python<'py>,
    rows: &[&str],
    spans: Vec<Span>,
) -> PyResult<Option<Bound<'py, PyList>>> {
    let result = PyList::empty(py);
    if rows.len() >= 4096 && (2..=16).contains(&spans.len()) {
        if let Some(columns) = py.detach(|| projected_numbers(rows, &spans)) {
            for col in columns {
                match col {
                    Numbers::Integers(v) => result.append(v.into_pyarray(py))?,
                    Numbers::Floats(v) => result.append(v.into_pyarray(py))?,
                }
            }
            return Ok(Some(result));
        }
    }
    for (start, stop, infer) in spans {
        let fields = || rows.iter().map(|row| field(row, start, stop));
        let parsed = if infer {
            py.detach(|| numbers(fields()))
        } else {
            None
        };
        match parsed {
            Some(Numbers::Integers(v)) => result.append(v.into_pyarray(py))?,
            Some(Numbers::Floats(v)) => result.append(v.into_pyarray(py))?,
            None => result.append(PyList::new(py, fields())?)?,
        }
    }
    Ok(Some(result))
}

mod source;
pub(crate) use source::fixed_width_source;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn projection_retries_and_lexical_limits() {
        let spans = [(0, Some(2), true), (2, None, true)];
        let rows = ["01.5", " 3-0", "-12."];
        let result = projected_numbers(&rows, &spans).unwrap();
        for (values, (start, stop, _)) in result.iter().zip(spans) {
            assert_eq!(
                values,
                &numbers(rows.iter().map(|r| field(r, start, stop))).unwrap()
            );
        }
        for last in ["1..4", " 3", "02e10", " 3nan"] {
            assert!(projected_numbers(&[rows[0], last], &spans).is_none());
        }
        let long = "0".repeat(33);
        assert!(projected_numbers(&["2", &long], &[(0, None, true)]).is_none());
    }

    #[test]
    fn python_ascii_slices_and_spaces() {
        for c in 0..=127u8 {
            let s = format!("{0}A{0}", c as char);
            let strip = (9..=13).contains(&c) || (28..=32).contains(&c);
            assert_eq!(field(&s, 0, None), if strip { "A" } else { &s });
        }
        for start in 0..12 {
            for end in 0..12 {
                let expected: String = "012345".chars().take(end).skip(start).collect();
                assert_eq!(field("012345", start, Some(end)), expected);
            }
        }
        assert_eq!(field("  ", usize::MAX, None), "");
    }

    #[test]
    fn integer_boundaries_and_lexical_fallback() {
        assert_eq!(
            numbers(
                [
                    "+10",
                    "-0",
                    "03",
                    "-9223372036854775808",
                    "9223372036854775807"
                ]
                .into_iter()
            ),
            Some(Numbers::Integers(vec![10, 0, 3, i64::MIN, i64::MAX]))
        );
        for value in [
            "",
            " ",
            "1e3",
            "1.0e3",
            "nan",
            "inf",
            "3..1",
            ".",
            "-.",
            "9223372036854775808",
        ] {
            assert_eq!(numbers(["1", value, "4.5"].into_iter()), None);
        }
        let Some(Numbers::Floats(actual)) = numbers(["-0", ".5", "2.", "-2.5", "-.0"].into_iter())
        else {
            panic!("expected decimals")
        };
        for (x, y) in actual.into_iter().zip([-0.0f64, 0.5, 2., -2.5, -0.0]) {
            assert_eq!(x.to_bits(), y.to_bits());
        }
    }
}
