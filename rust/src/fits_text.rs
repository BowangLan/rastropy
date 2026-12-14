//! FITS BINTABLE fixed-width ASCII columns. Preserve all bytes, including NUL
//! and trailing whitespace. Astropy owns scaling, the field cache and padding.
use numpy::{IntoPyArray, PyArray1, PyArray2, PyArrayMethods, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const LIMIT: usize = 1 << 26;
const WIDTH: usize = 4096;

fn invalid() -> PyErr {
    PyValueError::new_err("expected aligned, native, disjoint FITS buffers")
}

// The output belongs to the adapter until all code points are validated.
// An invalid row leaves only unobservable scratch data in the adapter.
#[inline]
fn expand(input: &[u8], output: &mut [u32]) -> bool {
    let mut high = 0;
    for (&b, dest) in input.iter().zip(output) {
        high |= b;
        *dest = u32::from(b);
    }
    high < 128
}

/// True if the reference can keep the full dtype without an owning cast.
/// None means a non-ASCII byte, so Astropy must perform its original decode.
#[pyfunction]
pub(crate) fn fits_decode(
    input: &Bound<'_, PyAny>,
    output: &Bound<'_, PyAny>,
) -> PyResult<Option<bool>> {
    let a = input.cast::<PyArray2<u8>>()?;
    let b = output.cast::<PyArray1<u32>>()?;
    let (rows, width) = (a.shape()[0], a.shape()[1]);
    let stride = a.strides()[0];
    if !(1..=WIDTH).contains(&width)
        || rows == 0
        || rows > LIMIT / width
        || stride < width as isize
        || a.strides()[1] != 1
        || b.len() != rows * width
        || !b.is_c_contiguous()
        || !a.dtype().is(numpy::dtype::<u8>(a.py()))
        || !b.dtype().is(numpy::dtype::<u32>(b.py()))
        || b.data() as usize % std::mem::align_of::<u32>() != 0
    {
        return Err(invalid());
    }
    let span = (rows - 1)
        .checked_mul(stride as usize)
        .and_then(|n| n.checked_add(width))
        .filter(|n| *n <= isize::MAX as usize)
        .ok_or_else(invalid)?;
    let p = a.data() as usize;
    let q = b.data() as usize;
    if p < q.saturating_add(4 * b.len()) && q < p.saturating_add(span) {
        return Err(invalid());
    }
    let a = a.try_readonly()?;
    let mut b = b.try_readwrite()?;
    let target = b.as_slice_mut()?;
    let mut full = width == 1;
    if stride as usize == width {
        let data = a.as_slice()?;
        if !expand(data, target) {
            return Ok(None);
        }
        full |= data.chunks_exact(width).any(|r| r[width - 1] != 0);
    } else {
        let source = a.as_array();
        for (row, out) in source
            .rows()
            .into_iter()
            .zip(target.chunks_exact_mut(width))
        {
            let data = row.as_slice().ok_or_else(invalid)?;
            full |= data[width - 1] != 0;
            if !expand(data, out) {
                return Ok(None);
            }
        }
    }
    Ok(Some(full))
}

fn narrow(words: &[u32]) -> Option<Vec<u8>> {
    let mut bytes = vec![0; words.len()];
    let mut high = 0;
    for (&value, slot) in words.iter().zip(&mut bytes) {
        high |= value;
        *slot = value as u8;
    }
    (high < 128).then_some(bytes)
}

// Always stage narrowing in owned memory. On non-ASCII input the original
// nditer must make its partial writes and raise at the original index.
#[pyfunction]
pub(crate) fn fits_encode<'py>(
    py: Python<'py>,
    input: &Bound<'py, PyAny>,
) -> PyResult<Option<Bound<'py, PyArray1<u8>>>> {
    let a = input.cast::<PyArray1<u32>>()?;
    if a.data() as usize % std::mem::align_of::<u32>() != 0
        || !a.dtype().is(numpy::dtype::<u32>(py))
        || !a.is_c_contiguous()
        || !(1..=LIMIT).contains(&a.len())
    {
        return Err(invalid());
    }
    Ok(narrow(a.try_readonly()?.as_slice()?).map(|v| v.into_pyarray(py)))
}

// In an ASCII table the numeric fields are themselves fixed-width bytes.
// Match the upstream order: replace D in the input, strip for comparison,
// substitute zero for empty and TNULL cells, then perform scalar conversion.
fn token<'a>(row: &[u8], null: &[u8], scratch: &'a mut [u8; 128]) -> Option<&'a str> {
    let mut start = 0;
    let mut end = row.len();
    while start < end && row[start] == b' ' {
        start += 1;
    }
    while end > start && row[end - 1] == b' ' {
        end -= 1;
    }
    let field = &row[start..end];
    let dst = scratch.get_mut(..field.len())?;
    for (&c, t) in field.iter().zip(dst.iter_mut()) {
        *t = match c {
            b'D' => b'E',
            32..=126 => c,
            _ => return None,
        };
    }
    if dst.is_empty() || dst == null {
        Some("0")
    } else {
        std::str::from_utf8(dst).ok()
    }
}

fn read_numbers<'py, T: numpy::Element + Copy>(
    py: Python<'py>,
    data: numpy::ndarray::ArrayView2<'_, u8>,
    null: &[u8],
    parse: impl Fn(&str) -> Option<T>,
) -> Option<Py<PyAny>> {
    let mut scratch = [0; 128];
    let mut out = Vec::with_capacity(data.nrows());
    for row in data.rows() {
        out.push(parse(token(row.as_slice()?, null, &mut scratch)?)?);
    }
    // np.array(..., dtype=recformat) owns its storage. Preserve that flag
    // and the null base, including when the next step mutates scaled values.
    Some(PyArray1::from_slice(py, &out).into_any().unbind())
}

#[pyfunction]
pub(crate) fn fits_numbers(
    py: Python<'_>,
    input: &Bound<'_, PyAny>,
    kind: &str,
    null: &[u8],
) -> PyResult<Option<Py<PyAny>>> {
    let a = input.cast::<PyArray2<u8>>()?;
    let (n, w) = (a.shape()[0], a.shape()[1]);
    if !(1..=128).contains(&w)
        || n == 0
        || n > (LIMIT / w).min(1 << 24)
        || a.strides()[0] < w as isize
        || a.strides()[1] != 1
        || !a.dtype().is(numpy::dtype::<u8>(py))
        || null.len() > w
        || (n - 1) > (isize::MAX as usize - w) / a.strides()[0] as usize
    {
        return Err(invalid());
    }
    let data = a.try_readonly()?;
    let x = data.as_array();
    Ok(match kind {
        "i2" => read_numbers(py, x, null, |t| t.parse::<i16>().ok()),
        "i4" => read_numbers(py, x, null, |t| t.parse::<i32>().ok()),
        "i8" => read_numbers(py, x, null, |t| t.parse::<i64>().ok()),
        "f8" => read_numbers(py, x, null, |t| {
            let v = t.parse::<f64>().ok()?;
            v.is_finite().then_some(v)
        }),
        _ => None,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn null_before_conversion() {
        let mut buf = [0; 128];
        for (raw, null, expected) in [
            ("    ", "NA", Some("0")),
            (" -1 ", "-1", Some("0")),
            (" D ", "D", Some("E")),
            (" D ", "E", Some("0")),
            (" -3D+2 ", "", Some("-3E+2")),
            (" 1\0", "1", None),
            (" 1\t", "1", None),
        ] {
            assert_eq!(token(raw.as_bytes(), null.as_bytes(), &mut buf), expected);
        }
    }
    #[test]
    fn every_byte() {
        for k in 0..=255u8 {
            let input = [0, b' ', k, b'\t', 0];
            let mut words = [0; 5];
            assert_eq!(expand(&input, &mut words), k < 128);
            assert_eq!(words, input.map(u32::from));
            assert_eq!(narrow(&words), (k < 128).then(|| input.to_vec()));
        }
    }

    #[test]
    fn never_truncate_unicode_into_ascii() {
        for k in [
            128,
            256,
            0x1000,
            0xffff,
            0x10000,
            0x10ffff,
            0x80000000,
            u32::MAX,
        ] {
            assert!(narrow(&[0, 65, k, 0]).is_none());
        }
    }
}
