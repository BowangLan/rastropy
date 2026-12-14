//! Finite n-dimensional linear convolution using deterministic f64 FFTs.
//!
//! Shape and range dispatch is performed by Python. These checks also protect
//! the public extension entry point against malformed shapes and indices.

use rustfft::{num_complex::Complex, FftPlanner};

fn checked_size(shape: &[usize]) -> Result<usize, String> {
    shape.iter().try_fold(1usize, |product, &length| {
        if length == 0 {
            return Err("convolution axes must be nonempty".into());
        }
        product
            .checked_mul(length)
            .ok_or_else(|| "convolution shape overflows address space".into())
    })
}

fn smooth_size(mut length: usize) -> Result<usize, String> {
    loop {
        let mut remaining = length;
        for factor in [2, 3, 5] {
            while remaining % factor == 0 {
                remaining /= factor;
            }
        }
        if remaining == 1 {
            return Ok(length);
        }
        length = length
            .checked_add(1)
            .ok_or("FFT shape overflows address space")?;
    }
}

fn strides(shape: &[usize]) -> Vec<usize> {
    let mut result = vec![1; shape.len()];
    for axis in (0..shape.len().saturating_sub(1)).rev() {
        result[axis] = result[axis + 1] * shape[axis + 1];
    }
    result
}

fn offset(index: usize, shape: &[usize], target_strides: &[usize]) -> usize {
    let mut remaining = index;
    let mut target = 0;
    for axis in (0..shape.len()).rev() {
        target += (remaining % shape[axis]) * target_strides[axis];
        remaining /= shape[axis];
    }
    target
}

fn transform(values: &mut [Complex<f64>], shape: &[usize], inverse: bool) {
    let mut planner = FftPlanner::new();
    let shape_strides = strides(shape);
    // The last axis is contiguous; process other axes through a reusable line.
    for axis in (0..shape.len()).rev() {
        let length = shape[axis];
        let stride = shape_strides[axis];
        let fft = if inverse {
            planner.plan_fft_inverse(length)
        } else {
            planner.plan_fft_forward(length)
        };
        let mut scratch = vec![Complex::default(); fft.get_inplace_scratch_len()];
        if stride == 1 {
            for row in values.chunks_exact_mut(length) {
                fft.process_with_scratch(row, &mut scratch);
            }
        } else {
            let mut line = vec![Complex::default(); length];
            let block_size = length * stride;
            for block in values.chunks_exact_mut(block_size) {
                for inner in 0..stride {
                    for (position, entry) in line.iter_mut().enumerate() {
                        *entry = block[inner + position * stride];
                    }
                    fft.process_with_scratch(&mut line, &mut scratch);
                    for (position, &entry) in line.iter().enumerate() {
                        block[inner + position * stride] = entry;
                    }
                }
            }
        }
    }
}

pub fn fft_convolve(
    image: &[f64],
    image_shape: &[usize],
    kernel: &[f64],
    kernel_shape: &[usize],
    crop_start: &[usize],
    output_shape: &[usize],
) -> Result<Vec<f64>, String> {
    let ndim = image_shape.len();
    if !(1..=3).contains(&ndim)
        || kernel_shape.len() != ndim
        || crop_start.len() != ndim
        || output_shape.len() != ndim
    {
        return Err("convolution needs matching 1D, 2D or 3D shapes".into());
    }
    if checked_size(image_shape)? != image.len() || checked_size(kernel_shape)? != kernel.len() {
        return Err("convolution buffer length does not match its shape".into());
    }
    let output_size = checked_size(output_shape)?;
    let mut fft_shape = Vec::with_capacity(ndim);
    for axis in 0..ndim {
        let full = image_shape[axis]
            .checked_add(kernel_shape[axis] - 1)
            .ok_or("convolution shape overflows address space")?;
        let end = crop_start[axis]
            .checked_add(output_shape[axis])
            .ok_or("convolution crop overflows address space")?;
        if end > full {
            return Err("convolution output crop exceeds full convolution".into());
        }
        fft_shape.push(smooth_size(full)?);
    }
    let fft_size = checked_size(&fft_shape)?;
    let fft_strides = strides(&fft_shape);
    let mut image_fft = vec![Complex::default(); fft_size];
    let mut kernel_fft = vec![Complex::default(); fft_size];
    for (index, &value) in image.iter().enumerate() {
        image_fft[offset(index, image_shape, &fft_strides)].re = value;
    }
    for (index, &value) in kernel.iter().enumerate() {
        kernel_fft[offset(index, kernel_shape, &fft_strides)].re = value;
    }
    transform(&mut image_fft, &fft_shape, false);
    transform(&mut kernel_fft, &fft_shape, false);
    for (value, weight) in image_fft.iter_mut().zip(kernel_fft) {
        *value *= weight;
    }
    transform(&mut image_fft, &fft_shape, true);
    let crop_offset: usize = crop_start
        .iter()
        .zip(&fft_strides)
        .map(|(a, b)| a * b)
        .sum();
    let scale = 1.0 / fft_size as f64;
    let result = (0..output_size)
        .map(|index| image_fft[crop_offset + offset(index, output_shape, &fft_strides)].re * scale)
        .collect();
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::fft_convolve;

    #[test]
    fn asymmetric_kernel_orientation() {
        let actual = fft_convolve(&[1., 2., 3.], &[3], &[1., 2., 3.], &[3], &[1], &[3]).unwrap();
        for (a, b) in actual.iter().zip([4., 10., 12.]) {
            assert!((a - b).abs() < 1e-12);
        }
    }

    #[test]
    fn invalid_shapes_fail() {
        assert!(fft_convolve(&[1.], &[0], &[1.], &[1], &[0], &[1]).is_err());
        assert!(fft_convolve(&[1.], &[1], &[1.], &[1], &[1], &[1]).is_err());
    }
}

use numpy::{IntoPyArray, PyArrayDyn, PyReadonlyArrayDyn, PyUntypedArrayMethods};
use pyo3::{exceptions::PyValueError, prelude::*};

#[pyfunction]
pub fn convolve_fft<'py>(
    py: Python<'py>,
    image: PyReadonlyArrayDyn<'py, f64>,
    kernel: PyReadonlyArrayDyn<'py, f64>,
    crop_start: Vec<usize>,
    output_shape: Vec<usize>,
) -> PyResult<Bound<'py, PyArrayDyn<f64>>> {
    if !image.is_c_contiguous() || !kernel.is_c_contiguous() {
        return Err(PyValueError::new_err(
            "image and kernel must be C-contiguous float64",
        ));
    }
    let image_shape = image.shape().to_vec();
    let kernel_shape = kernel.shape().to_vec();
    let image = crate::owned_f64(&image)?;
    let kernel = crate::owned_f64(&kernel)?;
    let result = py
        .detach(|| {
            fft_convolve(
                &image,
                &image_shape,
                &kernel,
                &kernel_shape,
                &crop_start,
                &output_shape,
            )
        })
        .map_err(PyValueError::new_err)?;
    let output =
        numpy::ndarray::ArrayD::from_shape_vec(numpy::ndarray::IxDyn(&output_shape), result)
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
    Ok(output.into_pyarray(py))
}

/// Interpolate missing pixels by dividing weighted signal by valid support.
///
/// Python has already applied the same boundary padding to image and weights.
/// Returning None delegates to the reference for empty/poorly conditioned
/// support, including the reference's warnings about holes larger than a kernel.
#[pyfunction]
#[allow(clippy::too_many_arguments)] // explicit NumPy/FFT binding arguments
pub fn convolve_fft_weighted<'py>(
    py: Python<'py>,
    image: PyReadonlyArrayDyn<'py, f64>,
    weights: PyReadonlyArrayDyn<'py, f64>,
    kernel: PyReadonlyArrayDyn<'py, f64>,
    crop_start: Vec<usize>,
    output_shape: Vec<usize>,
    kernel_sum: f64,
    min_weight_fraction: f64,
) -> PyResult<Option<Bound<'py, PyArrayDyn<f64>>>> {
    if !image.is_c_contiguous() || !weights.is_c_contiguous() || !kernel.is_c_contiguous() {
        return Err(PyValueError::new_err(
            "weighted convolution requires C-contiguous float64 arrays",
        ));
    }
    if image.shape() != weights.shape() {
        return Err(PyValueError::new_err(
            "image and weights must have identical shapes",
        ));
    }
    if !kernel_sum.is_finite()
        || kernel_sum <= 0.0
        || !min_weight_fraction.is_finite()
        || !(0.0..=1.0).contains(&min_weight_fraction)
        || min_weight_fraction == 0.0
    {
        return Err(PyValueError::new_err(
            "weighted convolution requires positive finite support guards",
        ));
    }
    let image_shape = image.shape().to_vec();
    let kernel_shape = kernel.shape().to_vec();
    let image = crate::owned_f64(&image)?;
    let weights = crate::owned_f64(&weights)?;
    let kernel = crate::owned_f64(&kernel)?;
    if image.iter().chain(&kernel).any(|v| !v.is_finite())
        || weights
            .iter()
            .any(|v| !v.is_finite() || !(0.0..=1.0).contains(v))
        || kernel.iter().any(|v| *v < 0.0)
    {
        return Err(PyValueError::new_err(
            "weighted convolution requires finite values and nonnegative weights",
        ));
    }
    let result: Option<Vec<f64>> = py
        .detach(|| -> Result<Option<Vec<f64>>, String> {
            let mut numerator = fft_convolve(
                &image,
                &image_shape,
                &kernel,
                &kernel_shape,
                &crop_start,
                &output_shape,
            )?;
            let denominator = fft_convolve(
                &weights,
                &image_shape,
                &kernel,
                &kernel_shape,
                &crop_start,
                &output_shape,
            )?;
            let minimum = min_weight_fraction * kernel_sum;
            for (value, support) in numerator.iter_mut().zip(&denominator) {
                if !support.is_finite() || *support <= minimum || !value.is_finite() {
                    return Ok(None);
                }
                *value /= support;
                if !value.is_finite() {
                    return Ok(None);
                }
            }
            Ok(Some(numerator))
        })
        .map_err(PyValueError::new_err)?;
    match result {
        None => Ok(None),
        Some(values) => {
            let output = numpy::ndarray::ArrayD::from_shape_vec(
                numpy::ndarray::IxDyn(&output_shape),
                values,
            )
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
            Ok(Some(output.into_pyarray(py)))
        }
    }
}
