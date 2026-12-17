//! CCDProc noise planes and binary mask growth. The median comes from
//! spatial_median, which retains the exact pixel ranks on ties.
use crate::{short_stack_mad::short_stack_fp_supported, uncertainty::admissible};
use numpy::{
    PyArray2, PyArrayDescrMethods, PyArrayMethods, PyReadonlyArray2, PyUntypedArrayMethods,
};
use pyo3::{exceptions::PyValueError, prelude::*};

fn layout(a: &PyReadonlyArray2<'_, f64>) -> bool {
    (1..=16_777_216).contains(&a.len())
        && a.is_c_contiguous()
        && a.data().align_offset(std::mem::align_of::<f64>()) == 0
        && a.dtype().is_native_byteorder() == Some(true)
}

#[inline]
fn noise(x: f64, gain: f64, variance: f64, discard: bool) -> f64 {
    let signal = gain * x;
    let clipped = if signal < 0.0 {
        if discard {
            0.0
        } else {
            f64::NAN
        }
    } else {
        signal
    };
    (clipped + variance).sqrt() / gain
}

/// The caller squares the read noise with Python's float power operator.
#[pyfunction]
pub fn ccd_deviation<'py>(
    py: Python<'py>,
    pixels: PyReadonlyArray2<'py, f64>,
    gain: f64,
    variance: f64,
    discard: bool,
) -> PyResult<Option<Bound<'py, PyArray2<f64>>>> {
    if !layout(&pixels) {
        return Err(PyValueError::new_err(
            "expected aligned native contiguous pixels",
        ));
    }
    let src = pixels.as_slice()?;
    if !short_stack_fp_supported()
        || gain.is_sign_negative()
        || variance.is_sign_negative()
        || !admissible::<true>(&[gain], 32)
        || !admissible::<false>(&[variance], 66)
        || !admissible::<false>(src, 128)
    {
        return Ok(None);
    }
    let dst = PyArray2::<f64>::zeros(py, [pixels.shape()[0], pixels.shape()[1]], false);
    {
        let mut output = dst.readwrite();
        for (y, &x) in output.as_slice_mut()?.iter_mut().zip(src) {
            *y = noise(x, gain, variance, discard);
        }
    }
    Ok(Some(dst))
}

// For an output position p, SciPy observes [p-left, p+right]. Reflection
// adds no new positions for a centered maximum. Scan up to p+right before
// writing p, remembering the exclusive end of the last hit's influence.
fn grow(mask: &mut [bool], width: usize, n: usize) {
    if n <= 1 {
        return;
    }
    let left = n / 2;
    let right = n - 1 - left;
    for row in mask.chunks_exact_mut(width) {
        let mut end = 0;
        for (x, &hit) in row.iter().take(right).enumerate() {
            if hit {
                end = x + left + 1;
            }
        }
        let overlap = width.saturating_sub(right);
        for x in 0..overlap {
            if row[x + right] {
                end = x + n;
            }
            row[x] = x < end;
        }
        for (x, hit) in row.iter_mut().enumerate().skip(overlap) {
            *hit = x < end;
        }
    }
    let height = mask.len() / width;
    // For very short images a row-wise OR suffices once all rows fit.
    if left >= height - 1 && right >= height - 1 {
        let (top, rest) = mask.split_at_mut(width);
        for row in rest.chunks_exact(width) {
            for (v, &x) in top.iter_mut().zip(row) {
                *v |= x;
            }
        }
        for row in rest.chunks_exact_mut(width) {
            row.copy_from_slice(top);
        }
        return;
    }
    // One counter per column. Its largest value is bounded by n <= 127.
    // A countdown across rows needs no height-dependent integer type.
    let mut remaining = vec![0u8; width];
    for p in 0..height + right {
        let start = p * width;
        if p < height {
            for (counter, &hit) in remaining.iter_mut().zip(&mask[start..start + width]) {
                *counter = if hit {
                    n as u8
                } else {
                    counter.saturating_sub(1)
                };
            }
        } else {
            for x in &mut remaining {
                *x = x.saturating_sub(1);
            }
        }
        if p >= right {
            let pos = (p - right) * width;
            for (hit, &count) in mask[pos..pos + width].iter_mut().zip(&remaining) {
                *hit = count != 0;
            }
        }
    }
}

type Clean<'py> = (Bound<'py, PyArray2<f64>>, Bound<'py, PyArray2<bool>>);

#[pyfunction]
pub fn ccd_clean<'py>(
    py: Python<'py>,
    image: PyReadonlyArray2<'py, f64>,
    median: PyReadonlyArray2<'py, f64>,
    error: PyReadonlyArray2<'py, f64>,
    threshold: f64,
    growth: usize,
    replace: bool,
) -> PyResult<Option<Clean<'py>>> {
    if !layout(&image)
        || !layout(&median)
        || !layout(&error)
        || image.shape() != median.shape()
        || image.shape() != error.shape()
        || growth > 127
    {
        return Err(PyValueError::new_err(
            "expected matching aligned CCD planes and growth <= 127",
        ));
    }
    let (a, m, e) = (image.as_slice()?, median.as_slice()?, error.as_slice()?);
    if !short_stack_fp_supported()
        || !admissible::<false>(&[threshold], 128)
        || !admissible::<false>(a, 128)
        || !admissible::<false>(m, 128)
        || !admissible::<true>(e, 128)
    {
        return Ok(None);
    }
    let dims = [image.shape()[0], image.shape()[1]];
    let mask = PyArray2::<bool>::zeros(py, dims, false);
    let result = PyArray2::<f64>::zeros(py, dims, false);
    {
        let mut rw = mask.readwrite();
        let flags = rw.as_slice_mut()?;
        for (((hit, &x), &v), &sigma) in flags.iter_mut().zip(a).zip(m).zip(e) {
            *hit = (x - v) / sigma > threshold;
        }
        grow(flags, dims[1], growth);
        let mut output = result.readwrite();
        let dst = output.as_slice_mut()?;
        if replace {
            for (((y, &x), &v), &hit) in dst.iter_mut().zip(a).zip(m).zip(flags.iter()) {
                *y = if hit { v } else { x };
            }
        } else {
            dst.copy_from_slice(a);
        }
    }
    Ok(Some((result, mask)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exhaustive_short_masks_against_reflection() {
        for (h, w) in [(1, 1), (1, 8), (9, 1), (2, 5), (3, 3), (4, 3)] {
            for bits in 0..1 << (w * h) {
                let data: Vec<_> = (0..w * h).map(|k| bits & (1 << k) != 0).collect();
                for n in 1..=10 {
                    let mut got = data.clone();
                    grow(&mut got, w, n);
                    for (i, &actual) in got.iter().enumerate() {
                        let reflect = |pos: usize, offset: usize, size: usize| {
                            let idx = ((pos + offset) as isize - (n / 2) as isize)
                                .rem_euclid(2 * size as isize)
                                as usize;
                            idx.min(2 * size - 1 - idx)
                        };
                        let expected = (0..n).any(|y| {
                            (0..n).any(|x| data[reflect(i / w, y, h) * w + reflect(i % w, x, w)])
                        });
                        assert_eq!(actual, expected, "{h} {w} {bits} {i} {n}");
                    }
                }
            }
        }
    }
}
