//! Independent standard deviations on dense arrays. Preserve Astropy's
//! separate roundings. In particular, sqrt(sigma² * gain²) is not generally
//! bitwise equal to abs(sigma * gain).
use numpy::{ndarray::IxDyn, PyArrayDyn, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::prelude::*;

const MAX: usize = 16_777_216;

fn layout(a: &PyReadonlyArray1<'_, f64>) -> bool {
    a.len() <= MAX && a.is_c_contiguous() && a.data().align_offset(std::mem::align_of::<f64>()) == 0
}

pub(crate) fn admissible<const NONZERO: bool>(input: &[f64], bound: u64) -> bool {
    // Raw magnitudes in [2^-bound, 2^bound). Avoid even comparing a
    // signaling NaN. Zero is allowed except in a divisor.
    let lo = (1023 - bound) << 52;
    let hi = (1023 + bound) << 52;
    input.iter().fold(0u64, |bad, v| {
        let mag = v.to_bits() & (u64::MAX >> 1);
        bad | ((mag.wrapping_sub(lo) >= hi - lo) & (NONZERO | (mag != 0))) as u64
    }) == 0
}

// Check before asking the original NumPy runtime for a scalar square or
// a fourth power. Invalid calls must produce only Astropy's diagnostics.
#[pyfunction]
pub fn stddev_factor(input: PyReadonlyArray1<'_, f64>, nonzero: bool) -> PyResult<bool> {
    if !layout(&input) || !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(false);
    }
    let data = input.as_slice()?;
    Ok(if nonzero {
        admissible::<true>(data, 100)
    } else {
        admissible::<false>(data, 100)
    })
}

// A missing scale is one (addition/subtraction), a singleton is an
// already squared scalar. Images are squared in the loop.
#[inline(always)]
fn term(sigma: &[f64], scale: &[f64], i: usize) -> f64 {
    if sigma.is_empty() {
        return 0.0;
    }
    let weight = match scale {
        [] => 1.0,
        [v] => *v,
        _ => scale[i] * scale[i],
    };
    weight * (sigma[i] * sigma[i])
}

fn validate(sigma: &[f64], scale: &[f64], n: usize) -> bool {
    if sigma.is_empty() {
        return scale.is_empty();
    }
    sigma.len() == n
        && admissible::<false>(sigma, 100)
        && match scale {
            [] => true,
            [v] => !v.is_sign_negative() && admissible::<false>(scale, 201),
            _ => scale.len() == n && admissible::<false>(scale, 100),
        }
}

fn propagate(
    output: &mut [f64],
    left: &[f64],
    right: &[f64],
    x: &[f64],
    y: &[f64],
    divisor: &[f64],
) {
    // Common case in gain correction. Separate loops keep shape dispatch
    // outside the vectorized arithmetic.
    if let ([], [scale], []) = (right, x, divisor) {
        for (result, &s) in output.iter_mut().zip(left) {
            *result = (scale * (s * s)).sqrt();
        }
    } else if x.is_empty()
        && y.is_empty()
        && divisor.is_empty()
        && !left.is_empty()
        && !right.is_empty()
    {
        for ((result, &a), &b) in output.iter_mut().zip(left).zip(right) {
            *result = (a * a + b * b).sqrt();
        }
    } else if x.len() == output.len() && y.len() == output.len() && divisor.is_empty() {
        for (i, result) in output.iter_mut().enumerate() {
            *result = ((x[i] * x[i]) * (left[i] * left[i]) + (y[i] * y[i]) * (right[i] * right[i]))
                .sqrt();
        }
    } else {
        for (i, result) in output.iter_mut().enumerate() {
            let sum = term(left, x, i) + term(right, y, i);
            *result = match divisor {
                [] => sum,
                [v] => sum / v,
                _ => sum / divisor[i],
            }
            .sqrt();
        }
    }
}

#[pyfunction]
pub fn independent_stddev<'py>(
    py: Python<'py>,
    left: PyReadonlyArray1<'py, f64>,
    right: PyReadonlyArray1<'py, f64>,
    x: PyReadonlyArray1<'py, f64>,
    y: PyReadonlyArray1<'py, f64>,
    divisor: PyReadonlyArray1<'py, f64>,
    shape: Vec<usize>,
) -> PyResult<Option<Bound<'py, PyArrayDyn<f64>>>> {
    if !crate::short_stack_mad::short_stack_fp_supported()
        || ![&left, &right, &x, &y, &divisor].iter().all(|a| layout(a))
    {
        return Ok(None);
    }
    let n = left.len().max(right.len());
    if !(2..=MAX).contains(&n)
        || !(1..=3).contains(&shape.len())
        || shape.iter().copied().try_fold(1usize, usize::checked_mul) != Some(n)
    {
        return Ok(None);
    }
    let (a, b, x, y, d) = (
        left.as_slice()?,
        right.as_slice()?,
        x.as_slice()?,
        y.as_slice()?,
        divisor.as_slice()?,
    );
    if !validate(a, x, n)
        || !validate(b, y, n)
        || !(d.is_empty() || d.len() == 1 || d.len() == n)
        || !admissible::<true>(d, 401)
        || d.iter().any(|v| v.is_sign_negative())
    {
        return Ok(None);
    }
    let result = PyArrayDyn::<f64>::zeros(py, IxDyn(&shape), false);
    propagate(result.readwrite().as_slice_mut()?, a, b, x, y, d);
    Ok(Some(result))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn magnitude_limits_and_special_values() {
        let low = 2.0f64.powi(-100);
        let high = 2.0f64.powi(100);
        assert!(admissible::<false>(
            &[low, -low, -0., 0., f64::from_bits(high.to_bits() - 1)],
            100
        ));
        assert!(!admissible::<true>(&[1.0, -0.0], 100));
        for v in [
            f64::from_bits(low.to_bits() - 1),
            high,
            f64::MAX,
            f64::INFINITY,
            f64::from_bits(0x7ff0000000000001),
            f64::NAN,
        ] {
            assert!(!admissible::<false>(&[v], 100));
            assert!(!admissible::<true>(&[-v], 100));
        }
    }

    #[test]
    fn missing_error_and_vector_scales() {
        let mut out = [0.; 3];
        let a = [-3., -0., 5.];
        let b = [4., 0., 12.];
        assert!(!validate(&[], &a, 3));
        assert!(!validate(&a, &[-1.], 3));
        assert!(!validate(&a, &[1., 2.], 3));
        assert!(validate(&a, &[4.], 3));
        propagate(&mut out, &a, &b, &[], &[], &[]);
        assert_eq!(out, [5., 0., 13.]);
        propagate(&mut out, &a, &[], &[4.], &[], &[]);
        assert_eq!(out, [6., 0., 10.]);
        assert_eq!(out[1].to_bits(), 0);
        propagate(&mut out, &[], &a, &[], &b, &[16.]);
        assert_eq!(out, [3., 0., 15.]);
        propagate(&mut out, &a, &b, &[2.; 3], &[2.; 3], &[]);
        assert_eq!(out, [10., 0., 26.]);
    }
}
