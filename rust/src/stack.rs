//! Row-ordered column stacking. The caller describes byte order and passes
//! contiguous views of plain numeric buffers. No typed loads from FITS bytes.
use numpy::{IntoPyArray, PyArray1, PyArrayMethods};
use pyo3::exceptions::{PyMemoryError, PyValueError};
use pyo3::prelude::*;

const MAX_BYTES: usize = 512 * 1024 * 1024;
const MAX_CHUNKS: usize = 65536;

fn size(lengths: impl Iterator<Item = usize>, swap: usize) -> Option<usize> {
    if !matches!(swap, 1 | 2 | 4 | 8) {
        return None;
    }
    let mut total = 0usize;
    for n in lengths {
        if n % swap != 0 {
            return None;
        }
        total = total.checked_add(n)?;
        if total > MAX_BYTES {
            return None;
        }
    }
    Some(total)
}

fn reverse<const N: usize>(out: &mut Vec<u8>, bytes: &[u8]) {
    for word in bytes.chunks_exact(N) {
        let mut part = [0; N];
        part.copy_from_slice(word);
        part.reverse();
        out.extend_from_slice(&part);
    }
}

fn append(out: &mut Vec<u8>, bytes: &[u8], swap: usize) {
    match swap {
        1 => out.extend_from_slice(bytes),
        2 => reverse::<2>(out, bytes),
        4 => reverse::<4>(out, bytes),
        8 => reverse::<8>(out, bytes),
        _ => unreachable!("swap size checked"),
    }
}

/// swap=1 copies bytes. Larger widths reverse each component, including
/// each half of a complex value, independently. Empty chunks are permitted.
#[pyfunction]
pub fn stack_bytes<'py>(
    py: Python<'py>,
    chunks: Vec<Bound<'py, PyArray1<u8>>>,
    swap: usize,
) -> PyResult<Bound<'py, PyArray1<u8>>> {
    if !(2..=MAX_CHUNKS).contains(&chunks.len()) {
        return Err(PyValueError::new_err("invalid number of stack chunks"));
    }
    // No callbacks or detached work between borrowing and copying. Repeated
    // input arrays are legal, the output is always independent storage.
    let refs = chunks
        .iter()
        .map(|x| x.try_readonly())
        .collect::<Result<Vec<_>, _>>()?;
    let views = refs
        .iter()
        .map(|x| x.as_slice())
        .collect::<Result<Vec<_>, _>>()?;
    let n = size(views.iter().map(|v| v.len()), swap)
        .ok_or_else(|| PyValueError::new_err("invalid stack width or length"))?;
    let mut out = Vec::new();
    out.try_reserve_exact(n)
        .map_err(|_| PyMemoryError::new_err("stack allocation"))?;
    for view in views {
        append(&mut out, view, swap);
    }
    Ok(out.into_pyarray(py))
}

fn copy_words<const N: usize>(dst: &mut [u8], src: &[u8]) {
    for (to, from) in dst.chunks_exact_mut(N).zip(src.chunks_exact(N)) {
        let mut word = [0; N];
        word.copy_from_slice(from);
        word.reverse();
        to.copy_from_slice(&word);
    }
}

fn copy_into(dst: &mut [u8], src: &[u8], width: usize) {
    match width {
        1 => dst.copy_from_slice(src),
        2 => copy_words::<2>(dst, src),
        4 => copy_words::<4>(dst, src),
        8 => copy_words::<8>(dst, src),
        _ => unreachable!("checked component width"),
    }
}

/// Allocate the final NumPy owner, then fill it through a temporary byte
/// view. Never accept a caller-supplied destination or an object dtype.
/// The native type character retains the distinction between long and
/// long long even on LP64. Caller provides the byte order of each chunk.
#[pyfunction]
pub fn stack_array<'py>(
    py: Python<'py>,
    chunks: Vec<Bound<'py, PyArray1<u8>>>,
    swapped: Vec<bool>,
    code: &str,
    shape: Vec<usize>,
) -> PyResult<Bound<'py, PyAny>> {
    use numpy::PyUntypedArrayMethods;
    use pyo3::types::PyTuple;

    let (item, width) = match code {
        "?" | "b" | "B" => (1, 1),
        "h" | "H" | "e" => (2, 2),
        "i" | "I" | "f" => (4, 4),
        "l" | "L" => {
            let n = std::mem::size_of::<std::os::raw::c_long>();
            (n, n)
        }
        "q" | "Q" | "d" => (8, 8),
        "F" => (8, 4),
        "D" => (16, 8),
        _ => return Err(PyValueError::new_err("unsupported stack dtype")),
    };
    let invalid = || PyValueError::new_err("invalid stack shape or chunks");
    if !(2..=MAX_CHUNKS).contains(&chunks.len())
        || swapped.len() != chunks.len()
        || !(1..=64).contains(&shape.len())
    {
        return Err(invalid());
    }
    let n = shape.iter().try_fold(item, |n: usize, &d| n.checked_mul(d));
    if n.is_none()
        || n != size(chunks.iter().map(|x| x.len()), 1)
        || chunks
            .iter()
            .any(|x| x.len() % item != 0 || !x.is_c_contiguous())
    {
        return Err(invalid());
    }
    // Use NumPy's allocator for the exact dtype and shape. A byte array
    // followed by a typed view would expose an extra base to Python.
    let out = py
        .import("numpy")?
        .call_method1("zeros", (PyTuple::new(py, shape)?, code))?;
    let bytes = out
        .call_method1("reshape", (-1,))?
        .call_method1("view", ("B",))?
        .cast_into::<PyArray1<u8>>()?;

    // All Python calls precede borrowing. Validate the live lengths again
    // so re-entrancy during allocation cannot invalidate the size check.
    let refs = chunks
        .iter()
        .map(|x| x.try_readonly())
        .collect::<Result<Vec<_>, _>>()?;
    let mut guard = bytes.try_readwrite()?;
    let dst = guard.as_slice_mut()?;
    if Some(dst.len()) != n {
        return Err(invalid());
    }
    let mut offset = 0;
    for (chunk, swap) in refs.iter().zip(swapped) {
        let src = chunk.as_slice()?;
        if src.len() % item != 0 || src.len() > dst.len() - offset {
            return Err(invalid());
        }
        let end = offset + src.len();
        copy_into(&mut dst[offset..end], src, if swap { width } else { 1 });
        offset = end;
    }
    if offset != dst.len() {
        return Err(invalid());
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn direct_writes_preserve_component_boundaries_and_canaries() {
        let input: Vec<u8> = (0..=255).collect();
        for width in [1, 2, 4, 8] {
            for cut in (0..=256).step_by(width) {
                let mut out = [77u8; 258];
                copy_into(&mut out[1..1 + cut], &input[..cut], width);
                copy_into(&mut out[1 + cut..257], &input[cut..], 1);
                assert_eq!((out[0], out[257]), (77, 77));
                for i in 0..256 {
                    let j = if i < cut { i ^ (width - 1) } else { i };
                    assert_eq!(out[i + 1], input[j]);
                }
            }
        }
    }

    #[test]
    fn validates_chunks_before_allocating() {
        for width in [1, 2, 4, 8] {
            assert_eq!(
                size([MAX_BYTES - 8, 0, 8].into_iter(), width),
                Some(MAX_BYTES)
            );
            assert_eq!(size([MAX_BYTES, width].into_iter(), width), None);
        }
        assert_eq!(size([1, 1].into_iter(), 2), None);
        assert_eq!(size([8, 8].into_iter(), 0), None);
        assert_eq!(size([8, 8].into_iter(), 3), None);
        assert_eq!(size([8, usize::MAX].into_iter(), 1), None);
    }

    #[test]
    fn maps_each_input_offset_including_repeated_chunks() {
        let data: Vec<u8> = (0..=255).collect();
        for swap in [1, 2, 4, 8] {
            for cut in (0..=256).step_by(swap) {
                let mut out = Vec::new();
                for chunk in [&data[..cut], &data[cut..], &data[..]] {
                    append(&mut out, chunk, swap);
                }
                assert_eq!(out.len(), 512);
                for (offset, &byte) in out.iter().enumerate() {
                    assert_eq!(byte, (offset ^ (swap - 1)) as u8);
                }
            }
        }
    }
}
