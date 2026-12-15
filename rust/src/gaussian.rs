//! Unnormalized Gaussian exponents and ordered placement on an image.
//! Python chooses the footprint and invokes NumPy's exp. Keep Astropy's
//! evaluation tree, including the two multiplications in the mixed term.
use numpy::{
    IntoPyArray, PyArray1, PyArray2, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2,
    PyUntypedArrayMethods,
};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const FIELDS: usize = 11;
const MAX_SOURCES: usize = 1_000_000;
const MAX_PIXELS: usize = 16_777_216;
const MAX_IMAGE: usize = 67_108_864;

fn plane<'a>(array: &'a PyReadonlyArray2<'_, f64>) -> PyResult<&'a [f64]> {
    if !array.is_c_contiguous() || array.data().align_offset(std::mem::align_of::<f64>()) != 0 {
        return Err(PyValueError::new_err(
            "expected aligned C-contiguous doubles",
        ));
    }
    Ok(array.as_slice()?)
}

#[inline]
fn exponent(x: f64, y: f64, [xc, yc, a, b, c]: [f64; 5]) -> f64 {
    let dx = x - xc;
    let dy = y - yc;
    -((a * (dx * dx) + (b * dx) * dy) + c * (dy * dy))
}

#[pyfunction]
pub fn gaussian_xy<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f64>,
    y: PyReadonlyArray2<'py, f64>,
    coefficients: [f64; 5],
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    if x.shape() != y.shape() || x.len() > MAX_PIXELS {
        return Err(PyValueError::new_err("invalid Gaussian grid shape"));
    }
    let out: Vec<_> = plane(&x)?
        .iter()
        .zip(plane(&y)?)
        .map(|(&x, &y)| exponent(x, y, coefficients))
        .collect();
    Ok(out.into_pyarray(py))
}

struct Stamp {
    x: usize,
    y: usize,
    width: usize,
    height: usize,
    coefficients: [f64; 5],
    amplitude: f64,
    background: f64,
}

fn layout(rows: &[f64], height: usize, width: usize) -> PyResult<(Vec<Stamp>, usize)> {
    if height == 0
        || width == 0
        || height.saturating_mul(width) > MAX_IMAGE
        || rows.len() > FIELDS * MAX_SOURCES
        || rows.len() % FIELDS != 0
    {
        return Err(PyValueError::new_err("invalid Gaussian layout"));
    }
    let mut stamps = Vec::with_capacity(rows.len() / FIELDS);
    let mut pixels = 0;
    for row in rows.chunks_exact(FIELDS) {
        let [x0, x1, y0, y1, xc, yc, a, b, c, amplitude, background]: [f64; FIELDS] =
            row.try_into().unwrap();
        if row.iter().any(|v| !v.is_finite())
            || row[..4].iter().any(|v| *v < 0. || v.fract() != 0.)
            || x1 > width as f64
            || y1 > height as f64
            || x1 <= x0
            || y1 <= y0
        {
            return Err(PyValueError::new_err("invalid Gaussian footprint"));
        }
        let stamp = Stamp {
            x: x0 as usize,
            y: y0 as usize,
            width: (x1 - x0) as usize,
            height: (y1 - y0) as usize,
            coefficients: [xc, yc, a, b, c],
            amplitude,
            background,
        };
        // The box lies within the checked image. At most MAX_PIXELS
        // other pixels have been counted so both arithmetic steps fit.
        pixels += stamp.width * stamp.height;
        if pixels > MAX_PIXELS {
            return Err(PyValueError::new_err("Gaussian footprint budget exceeded"));
        }
        stamps.push(stamp);
    }
    Ok((stamps, pixels))
}

fn parse(
    plan: &PyReadonlyArray2<'_, f64>,
    height: usize,
    width: usize,
) -> PyResult<(Vec<Stamp>, usize)> {
    if plan.shape()[1] != FIELDS {
        return Err(PyValueError::new_err("expected eleven Gaussian fields"));
    }
    layout(plane(plan)?, height, width)
}

#[pyfunction]
pub fn gaussian_stamps<'py>(
    py: Python<'py>,
    plan: PyReadonlyArray2<'py, f64>,
    height: usize,
    width: usize,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let (stamps, count) = parse(&plan, height, width)?;
    let mut output = Vec::with_capacity(count);
    for stamp in stamps {
        for y in stamp.y..stamp.y + stamp.height {
            for x in stamp.x..stamp.x + stamp.width {
                output.push(exponent(x as f64, y as f64, stamp.coefficients));
            }
        }
    }
    Ok(output.into_pyarray(py))
}

fn accumulate(image: &mut [f64], width: usize, stamps: &[Stamp], weights: &[f64]) {
    let mut next = 0;
    for stamp in stamps {
        for y in stamp.y..stamp.y + stamp.height {
            let offset = y * width + stamp.x;
            let target = &mut image[offset..offset + stamp.width];
            for (pixel, w) in target.iter_mut().zip(&weights[next..next + stamp.width]) {
                *pixel += stamp.amplitude * *w + stamp.background;
            }
            next += stamp.width;
        }
    }
}

#[pyfunction]
pub fn gaussian_image<'py>(
    py: Python<'py>,
    plan: PyReadonlyArray2<'py, f64>,
    weights: PyReadonlyArray1<'py, f64>,
    height: usize,
    width: usize,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    let (stamps, count) = parse(&plan, height, width)?;
    if !weights.is_c_contiguous() || weights.data().align_offset(std::mem::align_of::<f64>()) != 0 {
        return Err(PyValueError::new_err(
            "expected aligned C-contiguous doubles",
        ));
    }
    if weights.len() != count {
        return Err(PyValueError::new_err(
            "inconsistent Gaussian payload length",
        ));
    }
    let image = PyArray2::<f64>::zeros(py, [height, width], false);
    accumulate(
        image.readwrite().as_slice_mut()?,
        width,
        &stamps,
        weights.as_slice()?,
    );
    Ok(image)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ordered_overlap() {
        let mut rows = vec![];
        for amplitude in [1e20, -1e20, 3.] {
            rows.extend([1., 3., 0., 1., 0., 0., 1., 0., 1., amplitude, 0.]);
        }
        let (stamps, n) = layout(&rows, 1, 4).unwrap();
        assert_eq!(n, 6);
        let mut image = [0.; 4];
        accumulate(&mut image, 4, &stamps, &[1.; 6]);
        assert_eq!(image, [0., 3., 3., 0.]);
    }

    #[test]
    fn mixed_term_and_signed_zero() {
        let p = [1., 2., 3., -1., 4.];
        assert_eq!(exponent(1., 2., p).to_bits(), (-0.0_f64).to_bits());
        assert_eq!(exponent(3., 5., p), -42.);
    }
}
