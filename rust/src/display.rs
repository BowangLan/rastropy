//! Map one two-dimensional plane at a time. The byte views permit unaligned
//! FITS data, including big-endian samples. No input is borrowed mutably.
use crate::short_stack_mad::short_stack_fp_supported;
use numpy::{PyArray2, PyArray3, PyArrayMethods, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::{exceptions::PyValueError, prelude::*};

const LIMIT: usize = 1 << 26;

fn shape(bytes: &PyReadonlyArray2<'_, u8>, size: usize) -> PyResult<[usize; 2]> {
    let dims = bytes.shape();
    if !bytes.is_c_contiguous() || dims[1] % size != 0 || !(1..=LIMIT * size).contains(&bytes.len())
    {
        return Err(PyValueError::new_err("invalid display plane"));
    }
    Ok([dims[0], dims[1] / size])
}

#[derive(Clone, Copy)]
struct Scale {
    low: f64,
    span: f64,
    invalid: f64,
    clip: bool,
    sqrt: bool,
}

impl Scale {
    #[inline]
    fn value<const CLIP: bool, const SQRT: bool>(self, x: f64) -> f64 {
        let mut t = (x - self.low) / self.span;
        if CLIP {
            t = t.clamp(0.0, 1.0);
        }
        if SQRT {
            if t < 0.0 {
                self.invalid
            } else {
                t.sqrt()
            }
        } else {
            t
        }
    }
}

fn map(out: &mut [f64], op: Scale, read: impl Iterator<Item = f64>) {
    fn write<const C: bool, const S: bool>(
        out: &mut [f64],
        op: Scale,
        read: impl Iterator<Item = f64>,
    ) {
        for (p, x) in out.iter_mut().zip(read) {
            *p = op.value::<C, S>(x);
        }
    }
    match (op.clip, op.sqrt) {
        (false, false) => write::<false, false>(out, op, read),
        (true, false) => write::<true, false>(out, op, read),
        (false, true) => write::<false, true>(out, op, read),
        (true, true) => write::<true, true>(out, op, read),
    }
}

#[pyfunction]
pub(crate) fn display_normalize<'py>(
    py: Python<'py>,
    data: PyReadonlyArray2<'py, u8>,
    kind: &str,
    little: bool,
    bounds: [f64; 3],
    clip: bool,
    sqrt: bool,
) -> PyResult<Option<Bound<'py, PyArray2<f64>>>> {
    let size = match kind {
        "u1" => 1,
        "u2" | "i2" => 2,
        "f4" => 4,
        "f8" => 8,
        _ => return Ok(None),
    };
    let dims = shape(&data, size)?;
    let [low, span, invalid] = bounds;
    if !short_stack_fp_supported()
        || !(1e-100..=1e100).contains(&span)
        || !low.is_finite()
        || low.abs() > 1e100
        || !invalid.is_finite()
    {
        return Ok(None);
    }
    let src = data.as_slice()?;
    let op = Scale {
        low,
        span,
        invalid,
        clip,
        sqrt,
    };
    let dst = PyArray2::<f64>::zeros(py, dims, false);
    {
        let mut output = dst.try_readwrite()?;
        let out = output.as_slice_mut()?;
        macro_rules! convert {
            ($n:literal,$t:ty,$decode:ident) => {{
                let rows = src.chunks_exact($n);
                if rows.len() != out.len() {
                    return Ok(None);
                }
                map(
                    out,
                    op,
                    rows.map(|b| <$t>::$decode(b.try_into().unwrap()) as f64),
                )
            }};
        }
        // Reject signaling NaNs and large inputs by encoding before converting them.
        macro_rules! floating {
            ($n:literal,$u:ty,$t:ty,$decode:ident,$max:expr) => {{
                let rows = src.chunks_exact($n);
                let limit = ($max).to_bits();
                let mut bad = false;
                for bits in rows {
                    bad |= (<$u>::$decode(bits.try_into().unwrap()) << 1) > (limit << 1);
                }
                if bad {
                    return Ok(None);
                }
                convert!($n, $t, $decode)
            }};
        }
        match (kind, little) {
            ("u1", _) => map(out, op, src.iter().map(|&x| x as f64)),
            ("u2", true) => convert!(2, u16, from_le_bytes),
            ("u2", false) => convert!(2, u16, from_be_bytes),
            ("i2", true) => convert!(2, i16, from_le_bytes),
            ("i2", false) => convert!(2, i16, from_be_bytes),
            ("f4", true) => floating!(4, u32, f32, from_le_bytes, f32::MAX),
            ("f4", false) => floating!(4, u32, f32, from_be_bytes, f32::MAX),
            ("f8", true) => floating!(8, u64, f64, from_le_bytes, 1e150_f64),
            ("f8", false) => floating!(8, u64, f64, from_be_bytes, 1e150_f64),
            _ => return Ok(None),
        }
    }
    Ok(Some(dst))
}

#[inline]
fn index(x: f64, n: usize) -> usize {
    let y = x * n as f64;
    // Rust's unsigned cast saturates. Clamp before adding the two
    // exceptional codes, and keep y == N in the last regular bin.
    if y < 0.0 {
        n
    } else if y > n as f64 {
        n + 1
    } else {
        (y as usize).min(n - 1)
    }
}

#[pyfunction]
#[pyo3(signature = (values, lut, byte_output, bounds=None))]
pub(crate) fn display_colors<'py>(
    py: Python<'py>,
    values: PyReadonlyArray2<'py, f64>,
    lut: PyReadonlyArray2<'py, u8>,
    byte_output: bool,
    bounds: Option<[f64; 2]>,
) -> PyResult<Option<Py<PyAny>>> {
    use numpy::PyArrayDescrMethods;
    if !values.is_c_contiguous()
        || values.data().align_offset(std::mem::align_of::<f64>()) != 0
        || values.dtype().is_native_byteorder() != Some(true)
        || !(1..=LIMIT).contains(&values.len())
    {
        return Err(PyValueError::new_err(
            "expected aligned native display data",
        ));
    }
    let size = if byte_output { 4 } else { 32 };
    let [rows, width] = shape(&lut, size)?;
    if width != 1 || !(4..=65539).contains(&rows) {
        return Err(PyValueError::new_err("invalid colormap"));
    }
    if !short_stack_fp_supported() {
        return Ok(None);
    }
    if let Some([low, span]) = bounds {
        if !low.is_finite() || low.abs() > 1e100 || !(1e-100..=1e100).contains(&span) {
            return Ok(None);
        }
    }
    let n = rows - 3;
    let src = values.as_slice()?;
    let mut bad = false;
    for v in src {
        bad |= (v.to_bits() << 1) > (1e150_f64.to_bits() << 1);
    }
    if bad {
        return Ok(None);
    }
    let dims = [values.shape()[0], values.shape()[1], 4];
    macro_rules! paint {
        ($t:ty,$width:literal,$read:expr) => {{
            let table: Vec<[$t; 4]> = lut.as_slice()?.chunks_exact($width).map($read).collect();
            let dst = PyArray3::<$t>::zeros(py, dims, false);
            {
                let mut output = dst.try_readwrite()?;
                let pixels = output.as_slice_mut()?.chunks_exact_mut(4);
                if let Some([low, span]) = bounds {
                    // Match Normalize's two separate in-place ufuncs. Multiplying by
                    // the reciprocal can move a sample to the next palette entry.
                    for (color, &value) in pixels.zip(src) {
                        color.copy_from_slice(&table[index((value - low) / span, n)]);
                    }
                } else {
                    for (color, &value) in pixels.zip(src) {
                        color.copy_from_slice(&table[index(value, n)]);
                    }
                }
            }
            Ok(Some(dst.into_any().unbind()))
        }};
    }
    if byte_output {
        paint!(u8, 4, |row| row.try_into().unwrap())
    } else {
        paint!(f64, 32, |row| std::array::from_fn(|i| f64::from_ne_bytes(
            row[i * 8..i * 8 + 8].try_into().unwrap()
        )))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn indices_and_edges() {
        for n in [1, 2, 3, 255, 256, 257, 65536] {
            for i in 0..=n {
                let t = i as f64 / n as f64;
                let below = if t == 0.0 {
                    -f64::from_bits(1)
                } else {
                    f64::from_bits(t.to_bits() - 1)
                };
                for v in [below, t, f64::from_bits(t.to_bits() + 1)] {
                    let y = v * n as f64;
                    let wanted = if y < 0.0 {
                        n
                    } else if y == n as f64 {
                        n - 1
                    } else if y >= n as f64 {
                        n + 1
                    } else {
                        y.trunc() as usize
                    };
                    assert_eq!(index(v, n), wanted);
                }
            }
        }
    }
}
