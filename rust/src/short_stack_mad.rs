//! Private exact 3/6-frame MAD: own the input before releasing the GIL.
//! No fast-math, FMA, approximations, caches, or externally mutable slices.
use numpy::{
    PyArray2, PyArray3, PyArrayDescrMethods, PyArrayMethods, PyReadonlyArray3, PyUntypedArray,
    PyUntypedArrayMethods,
};
use pyo3::exceptions::{PyMemoryError, PyTypeError, PyValueError};
use pyo3::prelude::*;

const MAX_PIXELS: usize = 4_194_304;
const MAX_ABS: f64 = 1_000_000_000.0;

#[cfg(all(target_os = "linux", target_arch = "x86_64"))]
#[link(name = "m")]
extern "C" {
    fn fegetround() -> std::ffi::c_int;
}

/// Read only: nearest rounding, gradual underflow, hardware exceptions masked.
#[pyfunction]
pub fn short_stack_fp_supported() -> bool {
    #[cfg(all(target_os = "linux", target_arch = "x86_64"))]
    {
        let mut mxcsr = 0_u32;
        let mut control = 0_u16;
        // SAFETY: both outputs point to live, correctly sized stack storage.
        // Instructions only read control state; no scientific flags are reset.
        unsafe {
            std::arch::asm!("stmxcsr [{p}]", p = in(reg) &mut mxcsr, options(nostack, preserves_flags));
            std::arch::asm!("fnstcw [{p}]", p = in(reg) &mut control, options(nostack, preserves_flags));
            fp_controls_supported(fegetround(), mxcsr, control)
        }
    }
    #[cfg(not(all(target_os = "linux", target_arch = "x86_64")))]
    {
        false
    }
}

#[cfg(any(test, all(target_os = "linux", target_arch = "x86_64")))]
fn fp_controls_supported(rounding: i32, mxcsr: u32, control: u16) -> bool {
    rounding == 0 && mxcsr & 0xe040 == 0 && mxcsr & 0x1f80 == 0x1f80 && control & 0x003f == 0x003f
}

fn admitted(value: f64) -> bool {
    value.is_finite() && value.abs() <= MAX_ABS && value.to_bits() != (-0.0_f64).to_bits()
}

fn sort_small(values: &mut [f64]) {
    // At most six finite values; comparisons cannot distinguish equal bits
    // except signed zero, which is rejected in inputs and abs-normalized later.
    for i in 1..values.len() {
        let mut j = i;
        while j > 0 && values[j] < values[j - 1] {
            values.swap(j, j - 1);
            j -= 1;
        }
    }
}

fn median_sorted(values: &[f64]) -> f64 {
    if values.len() == 3 {
        // NumPy takes the mean of one selected value. +0 matches its sum
        // identity, without hiding an input negative-zero ordering issue.
        0.0 + values[1]
    } else {
        // NumPy _median uses mean of the two middle values: addition, then
        // division. Domain bounds prevent overflow; do not rewrite as a/2+b/2.
        (values[2] + values[3]) / 2.0
    }
}

fn compute(owned: &[f64], frames: usize, pixels: usize) -> Vec<f64> {
    let mut output = vec![0.0; pixels];
    for pixel in 0..pixels {
        let mut local = [0.0; 6];
        for frame in 0..frames {
            local[frame] = owned[frame * pixels + pixel];
        }
        let values = &mut local[..frames];
        sort_small(values);
        let center = median_sorted(values);
        for value in values.iter_mut() {
            *value = (*value - center).abs();
        }
        sort_small(values);
        output[pixel] = median_sorted(values);
    }
    output
}

/// Return None for unsupported numeric/FP values; reject structural misuse.
#[pyfunction]
pub fn short_stack_mad_axis0<'py>(
    py: Python<'py>,
    input: &Bound<'py, PyAny>,
) -> PyResult<Option<Bound<'py, PyArray2<f64>>>> {
    if !input.is_exact_instance_of::<PyArray3<f64>>() {
        return Err(PyTypeError::new_err("a plain numpy.ndarray is required"));
    }
    if input
        .cast::<PyUntypedArray>()?
        .dtype()
        .is_native_byteorder()
        != Some(true)
    {
        return Err(PyTypeError::new_err("native-endian dtype is required"));
    }
    if !input
        .cast::<PyUntypedArray>()?
        .dtype()
        .is(numpy::dtype::<f64>(py))
    {
        return Err(PyTypeError::new_err(
            "canonical native float64 descriptor is required",
        ));
    }
    let values: PyReadonlyArray3<'_, f64> = input.extract()?;
    let shape = values.shape();
    let (frames, height, width) = (shape[0], shape[1], shape[2]);
    if frames != 3 && frames != 6 {
        return Err(PyValueError::new_err(
            "frame axis must contain exactly 3 or 6 values",
        ));
    }
    let pixels = height
        .checked_mul(width)
        .ok_or_else(|| PyValueError::new_err("shape overflow"))?;
    if pixels > MAX_PIXELS {
        return Err(PyValueError::new_err(
            "pixel count exceeds bounded short-stack domain",
        ));
    }
    if !values.is_c_contiguous() {
        return Err(PyValueError::new_err("C-contiguous input is required"));
    }
    // Check alignment before numpy-rust is allowed to create a Rust slice.
    if values.data().align_offset(std::mem::align_of::<f64>()) != 0 {
        return Err(PyValueError::new_err("aligned float64 input is required"));
    }
    if !short_stack_fp_supported() {
        return Ok(None);
    }
    let slice = values.as_slice()?;
    let mut owned = Vec::new();
    owned
        .try_reserve_exact(slice.len())
        .map_err(|_| PyMemoryError::new_err("input snapshot allocation failed"))?;
    owned.extend_from_slice(slice);
    if owned.iter().any(|value| !admitted(*value)) {
        return Ok(None);
    }
    // All computation observes this immutable owned snapshot. No Python-backed
    // pointer survives into the detached section. No concurrent input mutation
    // during the snapshot is admitted by the caller contract.
    let computed = py.detach(move || compute(&owned, frames, pixels));
    let output = PyArray2::<f64>::zeros(py, [height, width], false);
    // SAFETY: output is a newly allocated ordinary NumPy-owned array, not yet
    // exposed to Python or any other alias. The slice has exactly pixels items.
    unsafe { output.as_slice_mut()? }.copy_from_slice(&computed);
    Ok(Some(output))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fp_control_fences() {
        assert!(fp_controls_supported(0, 0x1f80, 0x037f));
        assert!(fp_controls_supported(0, 0x1fbf, 0x037f)); // sticky flags ignored
        for bit in [0x0040, 0x2000, 0x4000, 0x8000] {
            assert!(!fp_controls_supported(0, 0x1f80 | bit, 0x037f));
        }
        for bit in [0x0080, 0x0100, 0x0200, 0x0400, 0x0800, 0x1000] {
            assert!(!fp_controls_supported(0, 0x1f80 & !bit, 0x037f));
        }
        assert!(!fp_controls_supported(0x400, 0x1f80, 0x037f));
        assert!(!fp_controls_supported(0, 0x1f80, 0x037e));
    }

    #[test]
    fn domain_fences() {
        assert!(admitted(0.0));
        assert!(admitted(f64::from_bits(1)));
        assert!(admitted(MAX_ABS));
        assert!(admitted(-MAX_ABS));
        for value in [
            -0.0,
            f64::NAN,
            f64::INFINITY,
            f64::NEG_INFINITY,
            MAX_ABS + 1.0,
        ] {
            assert!(!admitted(value));
        }
    }

    #[test]
    fn three_and_six_with_ties() {
        assert_eq!(compute(&[3.0, 1.0, 9.0], 3, 1), [2.0]);
        assert_eq!(compute(&[1.0, 2.0, 3.0, 4.0, 5.0, 6.0], 6, 1), [1.5]);
        assert_eq!(compute(&[17.3; 6], 6, 1)[0].to_bits(), 0);
        assert!(compute(&[], 3, 0).is_empty());
    }

    #[test]
    fn pixels_are_frame_major_and_independent() {
        let input = [0.0, 9.0, 2.0, 4.0, 7.0, 5.0];
        assert_eq!(compute(&input, 3, 2), [2.0, 1.0]);
        assert_eq!(input, [0.0, 9.0, 2.0, 4.0, 7.0, 5.0]);
    }

    #[test]
    fn even_median_keeps_add_then_divide_underflow() {
        let tiny = f64::from_bits(1);
        let values = [-2.0 * tiny, -tiny, 0.0, tiny, 2.0 * tiny, 3.0 * tiny];
        assert_eq!(compute(&values, 6, 1)[0].to_bits(), 2);
    }
}
