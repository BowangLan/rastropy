//! Gaussian1D: prepare the exponential argument, then finish both shape derivatives.
//! NumPy supplies exp and Python computes scalar powers with the original types.
use numpy::{PyArray1, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const BLOCK: usize = 256;
const LIMIT: usize = 1 << 24;
const BOUND: f64 = 1e12;

fn vector<'a>(x: &'a PyReadonlyArray1<'_, f64>) -> PyResult<&'a [f64]> {
    if !x.is_c_contiguous() || x.data().align_offset(std::mem::align_of::<f64>()) != 0 {
        return Err(PyValueError::new_err(
            "expected aligned C-contiguous doubles",
        ));
    }
    Ok(x.as_slice()?)
}

// Enclose every potentially nonzero value, including for unordered coordinates.
// Validate the entire vector, even when the middle block already contains a peak.
fn active(x: &[f64], mean: f64, width: f64) -> Option<(usize, usize)> {
    let mut start = x.len();
    let mut end = 0;
    let radius = 40.0 * width;
    for (block, points) in x.chunks(BLOCK).enumerate() {
        let mut valid = true;
        let mut near = false;
        for &point in points {
            valid &= point.abs() <= BOUND;
            near |= (point - mean).abs() < radius;
        }
        if !valid {
            return None;
        }
        if near {
            start = start.min(block * BLOCK);
            end = block * BLOCK + points.len();
        }
    }
    Some((start.min(end), end))
}

type Prepared<'py> = (Bound<'py, PyArray1<f64>>, usize, usize);
type Derivatives<'py> = (Bound<'py, PyArray1<f64>>, Bound<'py, PyArray1<f64>>);

#[pyfunction]
pub fn gaussian_line<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    mean: f64,
    width: f64,
    coefficient: f64,
    derivative: bool,
) -> PyResult<Option<Prepared<'py>>> {
    let points = vector(&x)?;
    if !(4096..=LIMIT).contains(&points.len())
        || !(1e-9..=1e9).contains(&width)
        || !(-BOUND..=BOUND).contains(&mean)
        || !coefficient.is_finite()
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    let Some((start, end)) = active(points, mean, width) else {
        return Ok(None);
    };
    let out = PyArray1::zeros(py, points.len(), false);
    {
        let mut result = out.try_readwrite()?;
        let slice = &mut result.as_slice_mut()?[start..end];
        let points = &points[start..end];
        // The reference uses different expression trees for the two methods.
        if derivative {
            for (v, &p) in slice.iter_mut().zip(points) {
                let dx = p - mean;
                *v = coefficient * (dx * dx);
            }
        } else {
            for (v, &p) in slice.iter_mut().zip(points) {
                let dx = p - mean;
                *v = (-0.5 * (dx * dx)) / coefficient;
            }
        }
    }
    Ok(Some((out, start, end)))
}

#[pyfunction]
pub fn gaussian_line_derivatives<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    profile: PyReadonlyArray1<'py, f64>,
    span: (usize, usize),
    params: [f64; 4],
) -> PyResult<Derivatives<'py>> {
    let x = vector(&x)?;
    let profile = vector(&profile)?;
    let (lo, hi) = span;
    if x.len() > LIMIT || x.len() != profile.len() || lo > hi || hi > x.len() {
        return Err(PyValueError::new_err("invalid Gaussian derivative layout"));
    }
    let [amp, mean, square, cube] = params;
    let centers = PyArray1::zeros(py, x.len(), false);
    let widths = PyArray1::zeros(py, x.len(), false);
    {
        let mut c = centers.try_readwrite()?;
        let mut w = widths.try_readwrite()?;
        let c = c.as_slice_mut()?;
        let w = w.as_slice_mut()?;
        // In the tails the amplitude derivative is positive zero. Reproduce
        // the two product signs, including negative zero input amplitudes.
        let zero = 0.0_f64.copysign(amp);
        for range in [0..lo, hi..x.len()] {
            for (out, &p) in c[range.clone()].iter_mut().zip(&x[range.clone()]) {
                *out = zero * (p - mean);
            }
            if amp.is_sign_negative() {
                w[range].fill(zero);
            }
        }
        for i in lo..hi {
            let dx = x[i] - mean;
            let value = amp * profile[i];
            c[i] = (value * dx) / square;
            w[i] = (value * (dx * dx)) / cube;
        }
    }
    Ok((centers, widths))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn edges_and_disjoint_blocks() {
        for n in [4096, 4097, 4255, 5120] {
            let mut x = vec![40.0; n];
            assert_eq!(active(&x, 0., 1.), Some((0, 0)));
            for i in 0..n {
                x[i] = -39.9;
                let lo = i / BLOCK * BLOCK;
                assert_eq!(active(&x, 0., 1.), Some((lo, n.min(lo + BLOCK))));
                x[i] = -40.;
            }
            x[BLOCK + 1] = 1.;
            x[n - 1] = -1.;
            assert_eq!(active(&x, 0., 1.), Some((BLOCK, n)));
            for invalid in [f64::INFINITY, f64::NAN, -BOUND - 1.] {
                x[n / 2] = invalid;
                assert_eq!(active(&x, 0., 1.), None);
            }
        }
    }
}
