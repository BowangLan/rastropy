//! Independent standard deviations on dense arrays. Preserve Astropy's
//! separate roundings. In particular, sqrt(sigma² * gain²) is not generally
//! bitwise equal to abs(sigma * gain).
use numpy::{ndarray::IxDyn, PyArrayDyn, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::prelude::*;

const MAX: usize = 16_777_216;
// CCDProc's create_deviation marks missing errors with this exact bit pattern.
const MISSING: u64 = 0x7ff8_0000_0000_0000;

fn layout(a: &PyReadonlyArray1<'_, f64>) -> bool {
    a.len() <= MAX && a.is_c_contiguous() && a.data().align_offset(std::mem::align_of::<f64>()) == 0
}

#[inline(always)]
pub(crate) fn admissible<const NONZERO: bool>(input: &[f64], bound: u64) -> bool {
    check_range::<NONZERO, false>(input, bound)
}

#[inline(always)]
pub(crate) fn check_range<const NONZERO: bool, const ALLOW_MISSING: bool>(
    input: &[f64],
    bound: u64,
) -> bool {
    // Raw magnitudes in [2^-bound, 2^bound). Avoid even comparing a
    // signaling NaN. Zero is allowed except in a divisor.
    let lo = (1023 - bound) << 52;
    let hi = (1023 + bound) << 52;
    input.iter().fold(0u64, |bad, v| {
        let mag = v.to_bits() & (u64::MAX >> 1);
        let outside = (mag.wrapping_sub(lo) >= hi - lo) & (NONZERO | (mag != 0));
        bad | (outside & !(ALLOW_MISSING & (v.to_bits() == MISSING))) as u64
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

fn validate<const ALLOW_MISSING: bool>(sigma: &[f64], scale: &[f64], n: usize) -> bool {
    if sigma.is_empty() {
        return scale.is_empty();
    }
    sigma.len() == n
        && check_range::<false, ALLOW_MISSING>(sigma, 100)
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
    // With a single error plane, preserve the exact quiet-NaN sentinel.
    // Keep the common shape cases outside the loop for vectorization.
    if let ([], [], []) = (right, x, divisor) {
        // sqrt(round(s*s)) rounds back to |s| within the checked range.
        for (result, &s) in output.iter_mut().zip(left) {
            *result = s.abs();
        }
    } else if let ([], [scale], []) = (right, x, divisor) {
        for (result, &s) in output.iter_mut().zip(left) {
            let value = (scale * (s * s)).sqrt();
            *result = if s.to_bits() == MISSING { s } else { value };
        }
    } else if right.is_empty() && x.len() == output.len() && divisor.len() == output.len() {
        for (((result, &s), &b), &d) in output.iter_mut().zip(left).zip(x).zip(divisor) {
            let value = ((b * b) * (s * s) / d).sqrt();
            *result = if s.to_bits() == MISSING { s } else { value };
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
            let value = match divisor {
                [] => sum,
                [v] => sum / v,
                _ => sum / divisor[i],
            }
            .sqrt();
            *result = if right.is_empty() && left[i].to_bits() == MISSING {
                left[i]
            } else {
                value
            };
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
    let valid_left = if b.is_empty() {
        validate::<true>(a, x, n)
    } else {
        validate::<false>(a, x, n)
    };
    if !valid_left
        || !validate::<false>(b, y, n)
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
    fn only_the_positive_canonical_quiet_marker_is_missing() {
        let sigma = [-0., f64::from_bits(MISSING), -3.];
        assert!(validate::<true>(&sigma, &[4.], 3));
        assert!(!validate::<false>(&sigma, &[], 3));
        assert!(!validate::<true>(&[1.; 3], &sigma, 3));
        for bit in 0..64 {
            let adjacent = f64::from_bits(MISSING ^ (1 << bit));
            assert_eq!(
                validate::<true>(&[adjacent], &[], 1),
                admissible::<false>(&[adjacent], 100)
            );
        }
        let mut out = [0.; 3];
        for (x, divisor, last) in [
            (&[][..], &[][..], 3.),
            (&[4.][..], &[][..], 6.),
            (&[4.][..], &[16.][..], 1.5),
            (&[2.; 3][..], &[16.; 3][..], 1.5),
        ] {
            propagate(&mut out, &sigma, &[], x, &[], divisor);
            assert_eq!(out.map(f64::to_bits), [0, MISSING, f64::to_bits(last)]);
        }
    }

    #[test]
    fn square_root_round_trip_at_binade_edges() {
        for exponent in 923u64..1123 {
            for center in [exponent << 52, (exponent + 1) << 52] {
                for delta in -8..=8 {
                    let x = f64::from_bits(center.wrapping_add_signed(delta));
                    assert_eq!(x.to_bits(), (x * x).sqrt().to_bits());
                }
            }
        }
    }

    #[test]
    fn missing_error_and_vector_scales() {
        let mut out = [0.; 3];
        let a = [-3., -0., 5.];
        let b = [4., 0., 12.];
        assert!(!validate::<false>(&[], &a, 3));
        assert!(!validate::<false>(&a, &[-1.], 3));
        assert!(!validate::<false>(&a, &[1., 2.], 3));
        assert!(validate::<false>(&a, &[4.], 3));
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
