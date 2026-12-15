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
    Mad,
    Sum,
    Mean,
    Variance,
    Std,
    Min,
    Max,
}

trait Photometry: Kernel + Into<f64> {
    fn sum(group: &[Self]) -> f64;
    fn deviation(self, center: Self) -> Self;
}

impl Photometry for f64 {
    fn deviation(self, center: Self) -> Self {
        (self - center).abs()
    }
    fn sum(group: &[Self]) -> f64 {
        0.0 + crate::pairwise_sum(group)
    }
}

impl Photometry for f32 {
    fn deviation(self, center: Self) -> Self {
        (self - center).abs()
    }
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
    let scatter = matches!(op, Reducer::Variance | Reducer::Std | Reducer::Mad);
    if scatter && !crate::short_stack_mad::short_stack_fp_supported() {
        return None;
    }
    let mut squares = Vec::new();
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
                // FITS floating columns use quiet NaNs for missing data.
                // NumPy can evaluate masked slots before restoring the mask.
                // Quiet NaNs propagate silently in subtraction and squaring.
                // The bit test rejects signaling NaNs, infinity and outliers.
                if scatter && !group[j].supported() {
                    return None;
                }
                group[j] = T::zero();
                continue;
            }
            let value = group[j];
            if flag != 0 || !value.supported() || value.is_nan() {
                return None;
            }
            if matches!(
                op,
                Reducer::Median | Reducer::Mad | Reducer::Min | Reducer::Max
            ) {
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
            Reducer::Mad => {
                // Both medians use the sorted multiset of valid values.
                // The first selection may freely permute the compact prefix.
                let valid = &mut group[..count];
                let center = T::median(valid)?;
                for x in valid.iter_mut() {
                    *x = x.deviation(center);
                }
                T::median(valid)?.into()
            }
            Reducer::Sum => T::sum(group),
            // MaskedArray.mean divides the dtype-precision sum by an intp
            // scalar. Even for f32 input this division returns f64.
            Reducer::Mean => T::sum(group) / count as f64,
            Reducer::Variance | Reducer::Std => {
                // MaskedArray.var subtracts its keepdims mean, promoted to
                // float64 by the intp count even when the initial sum is f32.
                // Zeroes stay at the masked indices in BOTH pairwise trees.
                let mean = T::sum(group) / count as f64;
                squares.clear();
                let flags = &mask[start as usize..stop];
                squares.extend(group.iter().zip(flags).map(|(&x, &flag)| {
                    if flag == 0 {
                        let delta = x.into() - mean;
                        delta * delta
                    } else {
                        0.0
                    }
                }));
                let variance = (0.0 + crate::pairwise_sum(&squares)) / count as f64;
                if matches!(op, Reducer::Std) {
                    variance.sqrt()
                } else {
                    variance
                }
            }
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
        "mad" => Reducer::Mad,
        "var" => Reducer::Variance,
        "std" => Reducer::Std,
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

    #[test]
    fn fits_nulls_are_accepted_only_behind_the_mask() {
        for op in [Variance, Std, Mad] {
            for bits in [0x7fc0_0000, 0xffcf_0023, 0x7f80_0001, 0xff80_0000] {
                let quiet = bits & 0x0040_0000 != 0;
                for hidden in [0u8, 1] {
                    let mut x = [2f32, f32::from_bits(bits), 4.];
                    let mut out = vec![];
                    let ok = reduce(&mut x, &[0, hidden, 0], &[0], op, &mut out);
                    assert_eq!(ok.is_some(), quiet && hidden == 1);
                    if ok.is_some() {
                        assert_eq!(out, [1.]);
                    }
                }
            }
        }
    }

    #[test]
    fn scatter_exhausts_small_validity_patterns() {
        let x = [3f32, -6., 1., 4., 8., 3., -2., 0.];
        for bits in 0..=255 {
            let flags: [u8; 8] = std::array::from_fn(|i| ((bits >> i) & 1) as u8);
            let mut data: Vec<f64> = x
                .iter()
                .zip(flags)
                .filter(|(_, flag)| *flag == 0)
                .map(|(&y, _)| y as f64)
                .collect();
            for op in [Std, Variance, Mad] {
                let mut output = vec![];
                let mut copy = x;
                let got = reduce(&mut copy, &flags, &[0], op, &mut output);
                if data.is_empty() {
                    assert!(got.is_none());
                    continue;
                }
                got.unwrap();
                let n = data.len();
                let mean = data.iter().sum::<f64>() / n as f64;
                // In this eight-lane case the reference tree has three
                // levels, even when only a few visits survive. A linear
                // sum changes the last bit for 35 of the 255 valid masks.
                let q: [f64; 8] = std::array::from_fn(|i| {
                    if flags[i] == 0 {
                        (f64::from(x[i]) - mean).powi(2)
                    } else {
                        0.0
                    }
                });
                let var =
                    (((q[0] + q[1]) + (q[2] + q[3])) + ((q[4] + q[5]) + (q[6] + q[7]))) / n as f64;
                let expected = match op {
                    Variance => var,
                    Std => var.sqrt(),
                    Mad => {
                        data.sort_by(f64::total_cmp);
                        let center = (data[(n - 1) / 2] + data[n / 2]) * 0.5;
                        let mut dev = data.iter().map(|x| (x - center).abs()).collect::<Vec<_>>();
                        dev.sort_by(f64::total_cmp);
                        (dev[(n - 1) / 2] + dev[n / 2]) * 0.5
                    }
                    _ => unreachable!(),
                };
                assert_eq!(output, [expected]);
            }
        }
    }
}
