//! Stateful global clipping for the original Astropy SigmaClip class.
use numpy::{IntoPyArray, PyArray1, PyArrayDescrMethods, PyArrayMethods, PyUntypedArrayMethods};
use pyo3::exceptions::{PyMemoryError, PyValueError};
use pyo3::prelude::*;

use crate::grouped_f32::{exact_median_f32, numpy_sum_f32};
use crate::ClipState;
type ResultState<'py, T> = (Option<Bound<'py, PyArray1<T>>>, T, T, usize);

fn supported(value: f64) -> bool {
    // Inspect raw bits before using a signaling NaN in any FP operation.
    let word = value.to_bits() & 0x7fff_ffff_ffff_ffff;
    word == 0 || (1e-100_f64.to_bits()..=1e100_f64.to_bits()).contains(&word)
}

fn snapshot<T: numpy::Element + Copy>(
    values: &Bound<'_, PyArray1<T>>,
    lower: f64,
    upper: f64,
    limit: usize,
) -> PyResult<Option<Vec<T>>> {
    if values.dtype().is_native_byteorder() != Some(true)
        || !values.is_c_contiguous()
        || values.data().align_offset(std::mem::align_of::<T>()) != 0
    {
        return Err(PyValueError::new_err(
            "clipping needs aligned native contiguous floating point values",
        ));
    }
    if !(8..=10_000_000).contains(&values.shape()[0])
        || !(1..=1000).contains(&limit)
        || !(1e-6..=1e6).contains(&lower)
        || !(1e-6..=1e6).contains(&upper)
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    let mut owned = Vec::new();
    {
        let lease = values
            .try_readonly()
            .map_err(|_| PyValueError::new_err("clipping input already mutably borrowed"))?;
        let slice = lease.as_slice()?;
        owned
            .try_reserve_exact(slice.len())
            .map_err(|_| PyMemoryError::new_err("clipping snapshot allocation failed"))?;
        owned.extend_from_slice(slice);
    }
    Ok(Some(owned))
}

fn export<T: numpy::Element>(
    py: Python<'_>,
    result: ClipState<T>,
    need_values: bool,
) -> ResultState<'_, T> {
    (
        need_values.then(|| result.accepted.into_pyarray(py)),
        result.lower,
        result.upper,
        result.iterations,
    )
}

#[pyfunction(signature = (values, lower, upper, limit, median_center, mad_scale, need_values, swapped=false))]
#[allow(clippy::too_many_arguments)]
pub fn sigma_clip_state<'py>(
    py: Python<'py>,
    values: &Bound<'py, PyArray1<f64>>,
    lower: f64,
    upper: f64,
    limit: usize,
    median_center: bool,
    mad_scale: bool,
    need_values: bool,
    swapped: bool,
) -> PyResult<Option<ResultState<'py, f64>>> {
    let Some(owned) = snapshot(values, lower, upper, limit)? else {
        return Ok(None);
    };
    let answer = py.detach(move || {
        if !owned.iter().copied().all(supported) {
            return None;
        }
        crate::clip_owned(
            owned,
            lower,
            upper,
            limit,
            median_center,
            mad_scale,
            swapped,
        )
    });
    Ok(answer.map(|result| export(py, result, need_values)))
}

// Float32 reduction order is observable both in returned bounds and membership.
// A native float32 sum has one pairwise tree. Byte swapping requires a fresh
// tree per NumPy conversion buffer, even after the first compaction.
fn sum32(x: &[f32], swapped: bool) -> f32 {
    if swapped {
        x.chunks(8192).fold(0.0, |s, part| s + numpy_sum_f32(part))
    } else {
        numpy_sum_f32(x)
    }
}

fn mean32(x: &[f32], swapped: bool) -> Option<f32> {
    // The integer count promotes just this division before the output cast.
    let value = (sum32(x, swapped) as f64) / (x.len() as f64);
    if value == 0.0 || (f32::MIN_POSITIVE as f64..=f32::MAX as f64).contains(&value.abs()) {
        Some(value as f32)
    } else {
        None
    }
}

fn clip32(
    mut x: Vec<f32>,
    lo: f32,
    hi: f32,
    limit: usize,
    median_center: bool,
    mad_scale: bool,
    swapped: bool,
) -> Option<ClipState<f32>> {
    // Inspect raw bits first so signaling NaNs reach Astropy untouched.
    if !x.iter().all(|v| {
        let word = v.to_bits() & 0x7fffffff;
        word == 0 || (1e-10_f32.to_bits()..=1e12_f32.to_bits()).contains(&word)
    }) {
        return None;
    }
    let mut scratch = Vec::with_capacity(x.len());
    for iterations in 1..=limit {
        if x.is_empty() {
            return None;
        }
        let mean = if median_center && mad_scale {
            0.
        } else {
            mean32(&x, swapped)?
        };
        let median = if median_center || mad_scale {
            scratch.clear();
            scratch.extend_from_slice(&x);
            exact_median_f32(&mut scratch)?
        } else {
            0.
        };
        let center = if median_center { median } else { mean };
        scratch.clear();
        let spread = if mad_scale {
            scratch.extend(x.iter().map(|v| (v - median).abs()));
            exact_median_f32(&mut scratch)? * (1.482602218505602_f64 as f32)
        } else {
            scratch.extend(x.iter().map(|v| {
                let d = v - mean;
                d * d
            }));
            mean32(&scratch, swapped)?.sqrt()
        };
        let lower = center - lo * spread;
        let upper = center + hi * spread;
        if !lower.is_finite() || !upper.is_finite() || lower >= upper {
            return None;
        }
        let n = x.len();
        // Exact ties are delicate under a different reduction order. Decline
        // before any externally observable state is committed.
        let mut tied = false;
        x.retain(|v| {
            tied |= *v == lower || *v == upper;
            *v >= lower && *v <= upper
        });
        if tied {
            return None;
        }
        if n == x.len() || iterations == limit {
            return Some(ClipState {
                accepted: x,
                lower,
                upper,
                iterations,
            });
        }
    }
    None
}

#[pyfunction(signature = (values, lower, upper, limit, median_center, mad_scale, need_values, swapped=false))]
#[allow(clippy::too_many_arguments)]
pub fn sigma_clip_state_f32<'py>(
    py: Python<'py>,
    values: &Bound<'py, PyArray1<f32>>,
    lower: f64,
    upper: f64,
    limit: usize,
    median_center: bool,
    mad_scale: bool,
    need_values: bool,
    swapped: bool,
) -> PyResult<Option<ResultState<'py, f32>>> {
    let Some(owned) = snapshot(values, lower, upper, limit)? else {
        return Ok(None);
    };
    let answer = py.detach(move || {
        clip32(
            owned,
            lower as f32,
            upper as f32,
            limit,
            median_center,
            mad_scale,
            swapped,
        )
    });
    Ok(answer.map(|result| export(py, result, need_values)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn count_the_last_stable_pass_and_keep_order() {
        let values = vec![4., 1., 2., 1000., 7., 3., -1000., 5., 6., 8.];
        for median in [false, true] {
            for mad in [false, true] {
                for limit in [1, 2, 5] {
                    let state =
                        crate::clip_owned(values.clone(), 2., 2., limit, median, mad, false)
                            .unwrap();
                    assert_eq!(state.iterations, limit.min(2));
                    assert_eq!(state.accepted, [4., 1., 2., 7., 3., 5., 6., 8.]);
                }
            }
        }
    }

    #[test]
    fn mean_can_lie_outside_all_observations_by_multiple_mads() {
        let values = vec![4., 1., 2., 1000., 7., 3., 5., 6., 8.];
        let state = crate::clip_owned(values.clone(), 2., 2., 1, false, true, false).unwrap();
        assert!(state.accepted.is_empty());
        // If another iteration is requested, Astropy owns empty-slice behavior.
        assert!(crate::clip_owned(values, 2., 2., 2, false, true, false).is_none());
    }

    #[test]
    fn conversion_blocks_change_the_reduction_tree() {
        let mut x = vec![0.0; 8193];
        x[0] = 1e20;
        x[8191] = -1e20;
        x[8192] = 1.0;
        assert_eq!(crate::clip_sum(&x, false), 0.);
        assert_eq!(crate::clip_sum(&x, true), 1.);
    }

    #[test]
    fn float32_buffer_rounding_and_rejections() {
        let mut v = vec![0_f32; 8193];
        v[0] = 1e9;
        v[8191] = -1e9;
        v[8192] = 1.;
        assert_eq!(sum32(&v, true), 1.);
        assert_eq!(sum32(&v, false), 0.);
        for bad in [f32::INFINITY, f32::from_bits(0x7f800001), 1e-13, 1e15] {
            v[10] = bad;
            assert!(clip32(v.clone(), 3., 3., 5, true, false, false).is_none());
        }
        assert!(clip32([-1., 1.].repeat(4), 1., 1., 5, true, false, false).is_none());
    }

    #[test]
    fn float32_robust_center_is_independent_of_scale() {
        let a = vec![1., 2., -500., 3., 4., 5., 500., 6.];
        for center in [false, true] {
            for scale in [false, true] {
                let result = clip32(a.clone(), 1.8, 1.8, 5, center, scale, false).unwrap();
                assert_eq!(result.accepted, [1., 2., 3., 4., 5., 6.]);
                assert_eq!(result.iterations, 2);
            }
        }
    }

    #[test]
    fn finite_and_nonfinite_boundaries() {
        for x in [-0., 0., -1e-100, 1e100] {
            assert!(supported(x));
        }
        for x in [
            f64::INFINITY,
            f64::NAN,
            -1e-101,
            1e101,
            f64::from_bits(1),
            f64::from_bits(0x7ff0000000000001),
        ] {
            assert!(!supported(x));
        }
    }
}
