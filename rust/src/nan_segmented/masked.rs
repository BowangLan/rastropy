//! TableGroups callbacks with a real validity bitmap. Never compact a sum:
//! NumPy fills missing positions with zero before its pairwise reduction.
use super::{inputs, own, Kernel};
use numpy::{Element, IntoPyArray, PyArray1, PyArrayMethods, PyUntypedArrayMethods};
use pyo3::{
    exceptions::{PyMemoryError, PyValueError},
    prelude::*,
};

#[derive(Clone, Copy)]
enum Reducer {
    Median,
    Sum,
    Mean,
    Min,
    Max,
}

trait Photometry: Kernel + Into<f64> {
    fn sum(group: &[Self]) -> f64;
}

impl Photometry for f64 {
    fn sum(group: &[Self]) -> f64 {
        0.0 + crate::pairwise_sum(group)
    }
}

impl Photometry for f32 {
    fn sum(group: &[Self]) -> f64 {
        crate::grouped_f32::numpy_sum_f32(group) as f64
    }
}

fn reduce<T: Photometry>(
    values: &mut [T],
    mask: &[u8],
    starts: &[isize],
    op: Reducer,
    output: &mut Vec<f64>,
) -> Option<()> {
    // inputs() already checked strict starts and the resource limits. No
    // Python buffer or Python-owned iterator survives into this loop.
    for (i, &start) in starts.iter().enumerate() {
        let stop = starts.get(i + 1).map_or(values.len(), |&n| n as usize);
        let group = &mut values[start as usize..stop];
        if group.len() > 4096 {
            return None;
        }
        let mut count = 0;
        for j in 0..group.len() {
            let flag = mask[start as usize + j];
            if flag == 1 {
                group[j] = T::zero();
                continue;
            }
            let value = group[j];
            if flag != 0 || !value.supported() || value.is_nan() {
                return None;
            }
            if !matches!(op, Reducer::Mean | Reducer::Sum) {
                group[count] = value;
            }
            count += 1;
        }
        // The reference can warn, change dtype and store a hidden NaN.
        if count == 0 {
            return None;
        }
        let value = match op {
            Reducer::Median => T::median(&mut group[..count])?.into(),
            Reducer::Sum => T::sum(group),
            // MaskedArray.mean divides the dtype-precision sum by an intp
            // scalar. Even for f32 input this division returns f64.
            Reducer::Mean => T::sum(group) / count as f64,
            Reducer::Min | Reducer::Max => {
                let valid = group[..count].iter().copied().map(Into::<f64>::into);
                let value = if matches!(op, Reducer::Min) {
                    valid.reduce(f64::min)?
                } else {
                    valid.reduce(f64::max)?
                };
                if value == 0.0 {
                    return None;
                }
                value
            }
        };
        if !value.is_finite() || value.is_subnormal() {
            return None;
        }
        output.push(value);
    }
    Some(())
}

fn call<'py, T: Photometry + Element + Send>(
    py: Python<'py>,
    values: &Bound<'py, PyAny>,
    starts: &Bound<'py, PyAny>,
    flags: &Bound<'py, PyArray1<u8>>,
    operation: Reducer,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    let Some((mut values, starts)) = inputs::<T>(values, starts)? else {
        return Ok(None);
    };
    if flags.shape()[0] != values.len() || !flags.is_c_contiguous() {
        return Err(PyValueError::new_err(
            "mask must be contiguous with one byte per value",
        ));
    }
    let mask = {
        let borrow = flags
            .try_readonly()
            .map_err(|_| PyValueError::new_err("mask has a conflicting borrow"))?;
        own(borrow.as_slice()?)?
    };
    let mut output = Vec::new();
    output
        .try_reserve_exact(starts.len())
        .map_err(|_| PyMemoryError::new_err("masked output allocation failed"))?;
    let result = py.detach(move || {
        reduce(&mut values, &mask, &starts, operation, &mut output)?;
        Some(output)
    });
    Ok(result.map(|data| data.into_pyarray(py)))
}

#[pyfunction]
pub fn segmented_masked_reduce<'py>(
    py: Python<'py>,
    values: &Bound<'py, PyAny>,
    starts: &Bound<'py, PyAny>,
    flags: &Bound<'py, PyArray1<u8>>,
    operation: &str,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    let operation = match operation {
        "median" => Reducer::Median,
        "mean" => Reducer::Mean,
        "sum" => Reducer::Sum,
        "min" => Reducer::Min,
        "max" => Reducer::Max,
        _ => return Err(PyValueError::new_err("unknown masked operation")),
    };
    if values.is_instance_of::<PyArray1<f32>>() {
        call::<f32>(py, values, starts, flags, operation)
    } else {
        call::<f64>(py, values, starts, flags, operation)
    }
}

#[cfg(test)]
mod tests {
    use super::{reduce, Reducer::*};

    #[test]
    fn every_small_mask_and_partition() {
        for split in 1..8 {
            for bits in 0u32..256 {
                let mask: Vec<_> = (0..8).map(|i| ((bits >> i) & 1) as u8).collect();
                let input = [3., 2., 9., 4., 6., 5., 8., 7.];
                let mut expected = vec![];
                for range in [0..split, split..8] {
                    let mut selected: Vec<f64> =
                        range.filter(|&i| mask[i] == 0).map(|i| input[i]).collect();
                    if selected.is_empty() {
                        break;
                    }
                    selected.sort_by(f64::total_cmp);
                    let n = selected.len();
                    expected.push((selected[(n - 1) / 2] + selected[n / 2]) / 2.);
                }
                let mut output = vec![];
                let mut copy = input;
                let ok = reduce(&mut copy, &mask, &[0, split as isize], Median, &mut output);
                assert_eq!(ok.is_some(), expected.len() == 2);
                if ok.is_some() {
                    assert_eq!(output, expected);
                }
            }
        }
    }

    #[test]
    fn zero_fill_preserves_rounding_and_masks_hidden_nan() {
        let input = [1e20f32, f32::NAN, -1e20, 1., 2., 3., 4., 5.];
        for (op, expected) in [
            (Sum, 14.),
            (Mean, 14. / 7.),
            (Min, -1e20f32 as f64),
            (Max, 1e20f32 as f64),
        ] {
            let mut output = vec![];
            let mut data = input;
            reduce(&mut data, &[0, 1, 0, 0, 0, 0, 0, 0], &[0], op, &mut output).unwrap();
            assert_eq!(output, [expected]);
        }
    }
}
