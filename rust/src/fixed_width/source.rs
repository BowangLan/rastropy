//! Index an immutable ASCII source once. Astropy still parses the real header
//! and collects the original comments. Rows remain recoverable on a decline.
use super::{convert, Span, MAX_CELLS, MAX_ROWS};
use libdeflate_sys as gzip;
use pyo3::prelude::*;
use pyo3::pybacked::PyBackedStr;
use pyo3::types::{PyBytes, PyList, PyString};

const LIMIT: usize = 256 << 20;
const MAX_PREFIX: usize = 4096;
const MAX_COMMENTS: usize = 65536;
const MAX_PREVIEW: usize = 8 << 20;

fn unpack(bytes: &[u8]) -> Option<Vec<u8>> {
    if bytes.len() < 18 || bytes.len() > LIMIT || !bytes.starts_with(&[31, 139, 8]) {
        return None;
    }
    // Accept only FTEXT, FNAME and FCOMMENT. In particular, we do not
    // rely on libdeflate for the optional header CRC. ISIZE is untrusted.
    if bytes[3] & !0x19 != 0 {
        return None;
    }
    let size = u32::from_le_bytes(bytes[bytes.len() - 4..].try_into().ok()?) as usize;
    if size == 0 || size > LIMIT || size > bytes.len().saturating_mul(256) {
        return None;
    }
    let mut out = vec![0u8; size];
    let (mut used, mut written) = (0, 0);
    // SAFETY: this call owns a fresh decoder and frees it exactly once.
    // The immutable input, distinct output and two size_t results stay
    // live for the synchronous call. Both buffer lengths are actual sizes.
    let rc = unsafe {
        let decoder = gzip::libdeflate_alloc_decompressor();
        if decoder.is_null() {
            return None;
        }
        let status = gzip::libdeflate_gzip_decompress_ex(
            decoder,
            bytes.as_ptr().cast(),
            bytes.len(),
            out.as_mut_ptr().cast(),
            out.len(),
            &mut used,
            &mut written,
        );
        gzip::libdeflate_free_decompressor(decoder);
        status
    };
    // The decoder verifies CRC32 and ISIZE. Never ignore a second member,
    // trailing padding, or junk. Python's gzip reader decides those cases.
    (rc == gzip::libdeflate_result_LIBDEFLATE_SUCCESS && used == bytes.len() && written == size)
        .then_some(out)
}

enum Text {
    Python(PyBackedStr),
    Owned(String),
}

impl Text {
    fn view(&self) -> &str {
        match self {
            Self::Python(s) => s,
            Self::Owned(s) => s,
        }
    }
}

type Range = (u32, u32);

#[pyclass(frozen, name = "_FixedWidthSource", module = "rastropy._native")]
pub(crate) struct Source {
    text: Text,
    data: Vec<Range>,
    preview: Vec<Range>,
    #[pyo3(get)]
    compressed: bool,
}

impl Source {
    fn index(text: Text, compressed: bool, start: usize, stop: Option<usize>) -> Option<Self> {
        let s = text.view();
        if s.len() > LIMIT || !s.is_ascii() || start > MAX_PREFIX {
            return None;
        }
        let end = stop.unwrap_or(usize::MAX);
        let mut data = vec![];
        let mut preview = vec![];
        let mut seen = 0;
        let mut preview_bytes = 0;
        for line in s.lines() {
            let row = line.as_bytes();
            // lines() removes LF and CRLF. Reject any other possible ASCII
            // splitlines boundary so that Astropy decides its meaning.
            if row.iter().min().is_some_and(|&c| c < 32)
                && row.iter().any(|&c| matches!(c, 11..=13 | 28..=30))
            {
                return None;
            }
            let Some(first) = row.iter().find(|&&c| !matches!(c, 9 | 31 | 32)) else {
                continue;
            };
            let offset = line.as_ptr() as usize - s.as_ptr() as usize;
            let range = (offset as u32, (offset + row.len()) as u32);
            let comment = *first == b'#';
            // Preserve both possible header rows, everything up to and
            // including the first selected row and all comments, in order.
            if comment || seen <= start.max(1) {
                preview_bytes += row.len();
                if preview_bytes > MAX_PREVIEW || preview.len() >= MAX_PREFIX + MAX_COMMENTS {
                    return None;
                }
                preview.push(range);
            }
            if !comment {
                if (start..end).contains(&seen) {
                    if data.len() >= MAX_ROWS {
                        return None;
                    }
                    data.push(range);
                }
                seen += 1;
            }
        }
        if data.len() < 32 {
            return None;
        }
        Some(Self {
            text,
            data,
            preview,
            compressed,
        })
    }

    fn lines<'a>(&'a self, ranges: &'a [Range]) -> impl ExactSizeIterator<Item = &'a str> {
        let text = self.text.view();
        ranges
            .iter()
            .map(move |&(lo, hi)| &text[lo as usize..hi as usize])
    }
}

#[pymethods]
impl Source {
    fn __len__(&self) -> usize {
        self.data.len()
    }

    fn header<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyList>> {
        PyList::new(py, self.lines(&self.preview))
    }

    fn materialize<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyList>> {
        PyList::new(py, self.lines(&self.data))
    }

    fn columns<'py>(
        &self,
        py: Python<'py>,
        spans: Vec<Span>,
    ) -> PyResult<Option<Bound<'py, PyList>>> {
        if spans.is_empty() || spans.len() > 512 || spans.len() > MAX_CELLS / self.data.len() {
            return Ok(None);
        }
        let rows: Vec<_> = self.lines(&self.data).collect();
        convert(py, &rows, spans)
    }
}

#[pyfunction]
#[pyo3(signature = (source, start, stop))]
pub(crate) fn fixed_width_source(
    py: Python<'_>,
    source: &Bound<'_, PyAny>,
    start: usize,
    stop: Option<usize>,
) -> PyResult<Option<Source>> {
    if start > MAX_PREFIX {
        return Ok(None);
    }
    if let Ok(bytes) = source.cast_exact::<PyBytes>() {
        let raw = bytes.as_bytes();
        return Ok(py.detach(|| {
            if raw.len() > LIMIT {
                return None;
            }
            let compressed = raw.starts_with(&[31, 139, 8]);
            let content = if compressed {
                unpack(raw)?
            } else {
                raw.to_vec()
            };
            Source::index(
                Text::Owned(String::from_utf8(content).ok()?),
                compressed,
                start,
                stop,
            )
        }));
    }
    if let Ok(string) = source.cast_exact::<PyString>() {
        let text = match PyBackedStr::try_from(string.clone()) {
            Ok(v) => v,
            Err(err) if err.is_instance_of::<pyo3::exceptions::PyUnicodeEncodeError>(py) => {
                return Ok(None)
            }
            Err(err) => return Err(err),
        };
        return Ok(py.detach(move || Source::index(Text::Python(text), false, start, stop)));
    }
    Ok(None)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bounds_comments_and_slices() {
        let text = format!("  # a\r\n\t\n {}\n\x1f# end", "abc\r\n".repeat(42));
        let source = Source::index(Text::Owned(text), false, 4, Some(40)).unwrap();
        assert_eq!(source.data.len(), 36);
        assert_eq!(source.preview.len(), 7);
        assert_eq!(source.lines(&source.preview).last(), Some("\x1f# end"));
        assert!(source.lines(&source.data).all(|line| line.trim() == "abc"));
        for sep in [11u8, 12, 13, 28, 29, 30, 128] {
            let text = format!("a{}b\n", sep as char).repeat(32);
            assert!(Source::index(Text::Owned(text), false, 0, None).is_none());
        }
    }

    #[test]
    fn reject_forged_sizes_before_allocation() {
        for n in [0u32, 1, 12345, LIMIT as u32 + 1, u32::MAX] {
            let mut bytes = vec![0; 24];
            bytes[..3].copy_from_slice(&[31, 139, 8]);
            bytes[20..].copy_from_slice(&n.to_le_bytes());
            assert!(unpack(&bytes).is_none());
        }
    }
}
