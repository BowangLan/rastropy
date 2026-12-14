//! Segmented f64 reductions over an exact, nonempty row partition.

use numpy::{IntoPyArray, PyArray1, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::{exceptions::PyValueError, prelude::*};

pub(crate) fn owned_indices(array: &PyReadonlyArray1<'_, isize>) -> PyResult<Vec<isize>> {
    if !array.is_c_contiguous() || array.data().align_offset(std::mem::align_of::<isize>()) != 0 {
        return Err(PyValueError::new_err(
            "native group boundaries must be aligned and C-contiguous",
        ));
    }
    Ok(array.as_slice()?.to_vec())
}

fn reduce(values: &mut [f64], boundaries: &[isize], operation: &str) -> Option<Vec<f64>> {
    let mut result = Vec::with_capacity(boundaries.len() - 1);
    let mut squares = Vec::new();
    for boundary in boundaries.windows(2) {
        let start = boundary[0] as usize;
        let stop = boundary[1] as usize;
        let group = &mut values[start..stop];
        if group.len() > 4096 {
            return None;
        }
        let output = match operation {
            "median" => crate::exact_median(group),
            "mad" => {
                // Selection permutes the owned segment. The multiset of
                // deviations is independent of that permutation.
                let center = crate::exact_median(group);
                for x in group.iter_mut() {
                    *x = (*x - center).abs();
                }
                crate::exact_median(group)
            }
            "min" | "max" => {
                let value = if operation == "min" {
                    group.iter().copied().fold(f64::INFINITY, f64::min)
                } else {
                    group.iter().copied().fold(f64::NEG_INFINITY, f64::max)
                };
                // NumPy's zero tie presentation depends on its reduction loop.
                // Preserve it by delegating rather than choosing a zero sign.
                if value == 0.0 {
                    return None;
                }
                value
            }
            _ => {
                if group.len() == 1 {
                    result.push(0.0);
                    continue;
                }
                let minimum = group.iter().copied().fold(f64::INFINITY, f64::min);
                let maximum = group.iter().copied().fold(f64::NEG_INFINITY, f64::max);
                let scale = minimum.abs().max(maximum.abs());
                if scale == 0.0 {
                    result.push(0.0);
                    continue;
                }
                // A constant nonzero sample can have nonzero reference variance
                // from its rounded mean. Nearly constant, offset-dominated data
                // also amplifies differences in reduction order. Delegate both.
                if maximum - minimum <= 1e-6 * scale {
                    return None;
                }
                let mean = crate::pairwise_sum(group) / group.len() as f64;
                squares.clear();
                squares.extend(group.iter().map(|value| (value - mean) * (value - mean)));
                let variance = crate::pairwise_sum(&squares) / group.len() as f64;
                if operation == "std" {
                    variance.sqrt()
                } else {
                    variance
                }
            }
        };
        if !output.is_finite() {
            return None;
        }
        result.push(output);
    }
    Some(result)
}

#[pyfunction]
pub fn segmented_reduce<'py>(
    py: Python<'py>,
    values: PyReadonlyArray1<'py, f64>,
    boundaries: PyReadonlyArray1<'py, isize>,
    operation: &str,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    let mut values = crate::owned_f64(&values)?;
    let boundaries = owned_indices(&boundaries)?;
    if !matches!(operation, "median" | "mad" | "std" | "var" | "min" | "max") {
        return Err(PyValueError::new_err("unknown native segmented reduction"));
    }
    if boundaries.len() < 2
        || boundaries[0] != 0
        || boundaries.last().copied() != Some(values.len() as isize)
        || boundaries
            .windows(2)
            .any(|pair| pair[0] < 0 || pair[0] >= pair[1])
    {
        return Err(PyValueError::new_err(
            "native group boundaries must strictly partition all rows",
        ));
    }
    if (operation == "mad" && !crate::short_stack_mad::short_stack_fp_supported())
        || values.iter().any(|value| {
            !value.is_finite() || value.abs() > 1e100 || (*value != 0.0 && value.abs() < 1e-100)
        })
    {
        return Ok(None);
    }
    let operation = operation.to_owned();
    Ok(py
        .detach(move || reduce(&mut values, &boundaries, &operation))
        .map(|values| values.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::reduce;

    #[test]
    fn mad_preserves_even_midpoints_and_positive_zero() {
        let mut data = [-0., 7., 1., 17., -1., 2., 3., 4., 3., 4.];
        let out = reduce(&mut data, &[0, 1, 5, 10], "mad").unwrap();
        assert_eq!(out[0].to_bits(), 0);
        assert_eq!(out[1..], [4., 1.]);
    }

    #[test]
    fn basic_partition_and_median_order() {
        let original = [4., 1., 3., 2., -7., -1.];
        let mut values = original;
        assert_eq!(
            reduce(&mut values, &[0, 4, 6], "median").unwrap(),
            [2.5, -4.]
        );
        values = original;
        assert_eq!(reduce(&mut values, &[0, 4, 6], "min").unwrap(), [1., -7.]);
        values = original;
        assert_eq!(reduce(&mut values, &[0, 4, 6], "max").unwrap(), [4., -1.]);
        assert_eq!(
            reduce(&mut [1., 2., 3., 4.], &[0, 4], "var").unwrap(),
            [1.25]
        );
    }

    #[test]
    fn guarded_zero_and_near_constant_cases() {
        assert!(reduce(&mut [-0., 0.], &[0, 2], "min").is_none());
        assert!(reduce(&mut [1e12, 1e12 + 0.01], &[0, 2], "var").is_none());
        assert_eq!(reduce(&mut [-0., 0.], &[0, 2], "std").unwrap(), [0.]);
        assert_eq!(reduce(&mut [4.], &[0, 1], "var").unwrap(), [0.]);
    }
}
