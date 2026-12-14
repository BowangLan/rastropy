//! Guarded segmented binary32 reductions over an exact nonempty row partition.
//!
//! Both input buffers are owned before detaching. Numeric rejection discards the
//! entire column; Python must recompute it through the reference implementation.
//! Float64 is used only for count-division promotion and conservative guards,
//! never for centering, squared deviations, or reduction accumulation.

use numpy::{IntoPyArray, PyArray1, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::{exceptions::PyValueError, prelude::*};

const MAX_GROUP_ROWS: usize = 4096;
const PAIRWISE_BLOCK: usize = 128;
const MAX_INPUT: f32 = 1_125_899_906_842_624.0; // 2**50, exactly representable.
const MIN_CENTERED: f32 = 1.0 / 9_223_372_036_854_775_808.0; // 2**-63, exact.

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Operation {
    Median,
    Mad,
    Std,
    Var,
    Min,
    Max,
}

impl TryFrom<&str> for Operation {
    type Error = &'static str;

    fn try_from(value: &str) -> Result<Self, Self::Error> {
        match value {
            "median" => Ok(Self::Median),
            "mad" => Ok(Self::Mad),
            "std" => Ok(Self::Std),
            "var" => Ok(Self::Var),
            "min" => Ok(Self::Min),
            "max" => Ok(Self::Max),
            _ => Err("unknown native float32 segmented reduction"),
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum FallbackReason {
    NonFiniteInput,
    SubnormalInput,
    InputMagnitude,
    OversizedGroup,
    ZeroExtremum,
    SubnormalMedian,
    SubnormalMean,
    SmallCenteredValue,
    SubnormalVariance,
    NonFiniteIntermediate,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Fallback {
    // None identifies the preliminary input-domain scan; otherwise first group.
    group: Option<usize>,
    reason: FallbackReason,
}

fn owned_f32(array: &PyReadonlyArray1<'_, f32>) -> PyResult<Vec<f32>> {
    // Contiguity does not imply pointer alignment. Check before as_slice().
    if !array.is_c_contiguous() || array.data().align_offset(std::mem::align_of::<f32>()) != 0 {
        return Err(PyValueError::new_err(
            "native float32 payload must be aligned and C-contiguous",
        ));
    }
    Ok(array.as_slice()?.to_vec())
}

fn owned_indices(array: &PyReadonlyArray1<'_, isize>) -> PyResult<Vec<isize>> {
    if !array.is_c_contiguous() || array.data().align_offset(std::mem::align_of::<isize>()) != 0 {
        return Err(PyValueError::new_err(
            "native group boundaries must be aligned and C-contiguous",
        ));
    }
    Ok(array.as_slice()?.to_vec())
}

fn validate_partition(row_count: usize, boundaries: &[isize]) -> Result<(), &'static str> {
    if row_count > isize::MAX as usize
        || boundaries.len() < 2
        || boundaries[0] != 0
        || boundaries.last().copied() != Some(row_count as isize)
        || boundaries
            .windows(2)
            .any(|pair| pair[0] < 0 || pair[0] >= pair[1])
    {
        return Err("native group boundaries must strictly partition all rows");
    }
    Ok(())
}

/// Mirrors the NumPy 2.5.5 FLOAT_pairwise_sum operation tree in f32.
/// It intentionally does not widen accumulators, reassociate, or use mul_add.
fn pairwise_sum_f32(values: &[f32]) -> f32 {
    let n = values.len();
    if n < 8 {
        return values.iter().fold(-0.0f32, |sum, &value| sum + value);
    }
    if n <= PAIRWISE_BLOCK {
        let mut accum = [0.0f32; 8];
        accum.copy_from_slice(&values[..8]);
        let stop = n - n % 8;
        for chunk in values[8..stop].chunks_exact(8) {
            for index in 0..8 {
                accum[index] += chunk[index];
            }
        }
        let mut sum = ((accum[0] + accum[1]) + (accum[2] + accum[3]))
            + ((accum[4] + accum[5]) + (accum[6] + accum[7]));
        for &value in &values[stop..] {
            sum += value;
        }
        sum
    } else {
        let middle = (n / 2) - (n / 2) % 8;
        pairwise_sum_f32(&values[..middle]) + pairwise_sum_f32(&values[middle..])
    }
}

pub(crate) fn numpy_sum_f32(values: &[f32]) -> f32 {
    // NumPy's add reduction adds its pairwise result to an outer accumulator.
    // Preserve the explicit +0 identity, notably for a one/two-item median.
    // Iterator-buffer splitting and subclass dispatch still need validation.
    0.0f32 + pairwise_sum_f32(values)
}

fn divide_count_f32(
    numerator: f32,
    count: usize,
    subnormal_reason: FallbackReason,
) -> Result<f32, FallbackReason> {
    // Locked NumPy uses an np.intp count. Its true_divide/cast path may widen
    // this individual division; explicitly mirror that scalar promotion here.
    // The sum, mean storage, subtraction, squares and variance storage stay f32.
    let quotient = (numerator as f64) / (count as f64);
    if !quotient.is_finite() || quotient.abs() > f32::MAX as f64 {
        return Err(FallbackReason::NonFiniteIntermediate);
    }
    // Reject before an underflow-sensitive cast. Do not silently flush to zero.
    if quotient != 0.0 && quotient.abs() < f32::MIN_POSITIVE as f64 {
        return Err(subnormal_reason);
    }
    let rounded = quotient as f32;
    if rounded != 0.0 && rounded.abs() < f32::MIN_POSITIVE {
        return Err(subnormal_reason);
    }
    Ok(rounded)
}

fn median_f32(values: &mut [f32]) -> Result<f32, FallbackReason> {
    let count = values.len();
    let middle = count / 2;
    let (lower, upper, _) = values.select_nth_unstable_by(middle, f32::total_cmp);
    let sum = if count % 2 == 1 {
        numpy_sum_f32(&[*upper])
    } else {
        let lower = lower.iter().copied().max_by(f32::total_cmp).unwrap();
        numpy_sum_f32(&[lower, *upper])
    };
    divide_count_f32(
        sum,
        if count % 2 == 1 { 1 } else { 2 },
        FallbackReason::SubnormalMedian,
    )
}

/// Crate-internal median for validated finite compacted NaN-aware groups.
/// Keep the existing dtype/outer-identity/division guards in one implementation.
pub(crate) fn exact_median_f32(values: &mut [f32]) -> Option<f32> {
    if values.is_empty() {
        None
    } else {
        median_f32(values).ok()
    }
}

/// Preserve each rounded f32 stage, including nonzero constant-sample variance.
/// Kept separate so a unit test can show why f64 centering is not a substitute.
fn variance_f32(values: &[f32], squares: &mut Vec<f32>) -> Result<f32, FallbackReason> {
    let sum = numpy_sum_f32(values);
    let mean = divide_count_f32(sum, values.len(), FallbackReason::SubnormalMean)?;
    squares.clear();
    for &value in values {
        // A wider comparison is a guard only. It does not replace f32 arithmetic.
        // Tiny cancellation is exact in f64 for nearby f32 operands.
        let exact_difference = (value as f64) - (mean as f64);
        if exact_difference != 0.0 && exact_difference.abs() < MIN_CENTERED as f64 {
            return Err(FallbackReason::SmallCenteredValue);
        }
        let difference = value - mean;
        if difference != 0.0 && difference.abs() < MIN_CENTERED {
            return Err(FallbackReason::SmallCenteredValue);
        }
        squares.push(difference * difference);
    }
    divide_count_f32(
        numpy_sum_f32(squares),
        values.len(),
        FallbackReason::SubnormalVariance,
    )
}

/// Requires a validated nonempty complete partition. Mutates only owned values.
fn reduce_owned(
    values: &mut [f32],
    boundaries: &[isize],
    operation: Operation,
) -> Result<Vec<f32>, Fallback> {
    for &value in values.iter() {
        let reason = if !value.is_finite() {
            Some(FallbackReason::NonFiniteInput)
        } else if value != 0.0 && value.abs() < f32::MIN_POSITIVE {
            Some(FallbackReason::SubnormalInput)
        } else if value.abs() > MAX_INPUT
            || (operation == Operation::Mad && value != 0.0 && value.abs() < MIN_CENTERED)
        {
            Some(FallbackReason::InputMagnitude)
        } else {
            None
        };
        if let Some(reason) = reason {
            return Err(Fallback {
                group: None,
                reason,
            });
        }
    }
    let mut output: Vec<f32> = Vec::with_capacity(boundaries.len() - 1);
    let mut squares: Vec<f32> = Vec::new();
    for (group_index, boundary) in boundaries.windows(2).enumerate() {
        let group = &mut values[boundary[0] as usize..boundary[1] as usize];
        let failure = |reason| Fallback {
            group: Some(group_index),
            reason,
        };
        if group.len() > MAX_GROUP_ROWS {
            return Err(failure(FallbackReason::OversizedGroup));
        }
        let result = match operation {
            Operation::Median => median_f32(group).map_err(failure)?,
            Operation::Mad => {
                // Keep the first rounded scalar and the subtractions in
                // binary32, even when the two middle inputs are adjacent.
                let center = median_f32(group).map_err(failure)?;
                for x in group.iter_mut() {
                    *x = (*x - center).abs();
                }
                median_f32(group).map_err(failure)?
            }
            Operation::Min | Operation::Max => {
                let value = if operation == Operation::Min {
                    group.iter().copied().fold(f32::INFINITY, f32::min)
                } else {
                    group.iter().copied().fold(f32::NEG_INFINITY, f32::max)
                };
                if value == 0.0 {
                    return Err(failure(FallbackReason::ZeroExtremum));
                }
                value
            }
            Operation::Std | Operation::Var => {
                // Reference default ddof=0 yields +0 for singleton/all-zero data.
                if group.len() == 1 || group.iter().all(|&value| value == 0.0) {
                    output.push(0.0);
                    continue;
                }
                let variance = variance_f32(group, &mut squares).map_err(failure)?;
                if operation == Operation::Std {
                    variance.sqrt()
                } else {
                    variance
                }
            }
        };
        if !result.is_finite() {
            return Err(failure(FallbackReason::NonFiniteIntermediate));
        }
        output.push(result);
    }
    Ok(output)
}

#[pyfunction]
pub fn segmented_reduce_f32<'py>(
    py: Python<'py>,
    values: PyReadonlyArray1<'py, f32>,
    boundaries: PyReadonlyArray1<'py, isize>,
    operation: &str,
) -> PyResult<Option<Bound<'py, PyArray1<f32>>>> {
    let operation = Operation::try_from(operation).map_err(PyValueError::new_err)?;
    let mut values = owned_f32(&values)?;
    let boundaries = owned_indices(&boundaries)?;
    validate_partition(values.len(), &boundaries).map_err(PyValueError::new_err)?;
    if operation == Operation::Mad && !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(None);
    }
    // Closure contains only owned Rust buffers and an enum; no Python view.
    let reduced = py.detach(move || reduce_owned(&mut values, &boundaries, operation));
    Ok(reduced.ok().map(|result| result.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mad_uses_rounded_center_and_rejects_small_input() {
        let next = f32::from_bits(1f32.to_bits() + 1);
        let data = [-0.0, 1., next, 1., next, 2., 0., -1.];
        let out = run(&data, &[0, 1, 5, 8], Operation::Mad).unwrap();
        assert_eq!(out[0].to_bits(), 0);
        assert_eq!(out[1], f32::EPSILON / 2.);
        assert_eq!(out[2], 1.);
        assert!(run(&[1., 2., MIN_CENTERED / 2.], &[0, 2, 3], Operation::Mad).is_err());
    }

    fn run(
        values: &[f32],
        boundaries: &[isize],
        operation: Operation,
    ) -> Result<Vec<f32>, Fallback> {
        validate_partition(values.len(), boundaries).unwrap();
        reduce_owned(&mut values.to_vec(), boundaries, operation)
    }

    #[test]
    fn rounding_is_float32_at_each_stage() {
        // n<8: sequential float32 addition loses the isolated +1.
        let values = [16_777_216.0f32, 1.0, -16_777_216.0];
        assert_eq!(numpy_sum_f32(&values).to_bits(), 0.0f32.to_bits());
        assert_eq!(values.iter().map(|&x| x as f64).sum::<f64>() as f32, 1.0);

        // Reference f32 mean rounding also controls quiet-sample variance.
        let epsilon = f32::from_bits(0x3400_0000); // 2**-23.
        let values = [1.0f32, 1.0, 1.0 + epsilon];
        let actual = variance_f32(&values, &mut Vec::new()).unwrap();
        let delta_squared = f32::from_bits(0x2880_0000); // 2**-46.
        let expected = ((delta_squared as f64) / 3.0) as f32;
        let centered_f64 = ((2.0 / 9.0) * (delta_squared as f64)) as f32;
        assert_eq!(actual.to_bits(), expected.to_bits());
        assert_ne!(actual.to_bits(), centered_f64.to_bits());
        assert_eq!(
            run(&values, &[0, 3], Operation::Var).unwrap()[0].to_bits(),
            expected.to_bits()
        );
    }

    #[test]
    fn median_dtype_zero_and_partition_independence() {
        let input = [4.0f32, 1.0, 3.0, 2.0, -7.0, -1.0];
        let output: Vec<f32> = run(&input, &[0, 4, 6], Operation::Median).unwrap();
        assert_eq!(output, [2.5f32, -4.0]);
        for values in [
            vec![-0.0f32],
            vec![-0.0, -0.0],
            vec![-0.0, 0.0],
            vec![0.0, -0.0],
        ] {
            let result = run(&values, &[0, values.len() as isize], Operation::Median).unwrap();
            assert_eq!(result[0].to_bits(), 0.0f32.to_bits());
        }
        assert_eq!(input, [4.0, 1.0, 3.0, 2.0, -7.0, -1.0]);
    }

    #[test]
    fn sums_at_eight_and_recursive_thresholds() {
        let adversarial = [16_777_216.0f32, 1.0, 1.0, 1.0, -16_777_216.0, 1.0, 1.0, 1.0];
        assert_eq!(numpy_sum_f32(&adversarial), 5.0);
        for count in [8, 9, 127, 128, 129, 255, 256, 257, 4095, 4096] {
            let mut values = vec![0.0f32; count];
            values[..8].copy_from_slice(&adversarial);
            assert_eq!(numpy_sum_f32(&values), 5.0);
        }
        for count in [
            1, 2, 3, 7, 8, 9, 15, 16, 17, 127, 128, 129, 255, 256, 257, 4095, 4096,
        ] {
            // Small integers have exact intermediate sums, independent oracle.
            let integers: Vec<i64> = (0..count).map(|index| (index % 7) as i64 - 3).collect();
            let values: Vec<f32> = integers.iter().map(|&value| value as f32).collect();
            assert_eq!(numpy_sum_f32(&values), integers.iter().sum::<i64>() as f32);
        }
        let values = [1.0f32, 3.0];
        assert_eq!(run(&values, &[0, 2], Operation::Var).unwrap(), [1.0]);
        assert_eq!(run(&values, &[0, 2], Operation::Std).unwrap(), [1.0]);
    }

    #[test]
    fn constants_near_constants_and_zero_policy() {
        for operation in [Operation::Std, Operation::Var] {
            assert_eq!(run(&[7.0], &[0, 1], operation).unwrap()[0].to_bits(), 0);
            assert_eq!(
                run(&[-0.0, 0.0], &[0, 2], operation).unwrap()[0].to_bits(),
                0
            );
            assert!(run(&[1.0, 1.0 + 1.0 / 1024.0], &[0, 2], operation).is_ok());
            assert!(run(&[1.0, 1.0 + 1.0 / 256.0], &[0, 2], operation).is_ok());
        }
        // Seven rounded copies of 0.1 have a reference mean one f32 ULP away;
        // retaining that mean gives nonzero variance even for a constant input.
        let step = 1.0f32 / 134_217_728.0; // 2**-27, exactly representable.
        assert_eq!(
            run(&[0.1; 7], &[0, 7], Operation::Var).unwrap()[0].to_bits(),
            (step * step).to_bits()
        );
        assert_eq!(
            run(&[0.1; 7], &[0, 7], Operation::Std).unwrap()[0].to_bits(),
            step.to_bits()
        );
        for operation in [Operation::Min, Operation::Max] {
            assert_eq!(
                run(&[-0.0, 0.0], &[0, 2], operation).unwrap_err().reason,
                FallbackReason::ZeroExtremum
            );
        }
    }

    #[test]
    fn underflow_overflow_and_nonfinite_inputs_delegate() {
        let min_normal = f32::MIN_POSITIVE;
        assert_eq!(
            run(&[0.0, min_normal], &[0, 2], Operation::Var)
                .unwrap_err()
                .reason,
            FallbackReason::SubnormalMean
        );
        let tiny = f32::from_bits(0x1f80_0000); // 2**-64.
        assert_eq!(
            run(&[0.0, tiny], &[0, 2], Operation::Var)
                .unwrap_err()
                .reason,
            FallbackReason::SmallCenteredValue
        );
        assert_eq!(
            run(&[-MIN_CENTERED, MIN_CENTERED, 0.0], &[0, 3], Operation::Var)
                .unwrap_err()
                .reason,
            FallbackReason::SubnormalVariance
        );
        let neighbor = f32::from_bits(min_normal.to_bits() + 1);
        assert_eq!(
            run(&[min_normal, -neighbor], &[0, 2], Operation::Median)
                .unwrap_err()
                .reason,
            FallbackReason::SubnormalMedian
        );
        for value in [f32::MAX, -f32::MAX, MAX_INPUT * 2.0] {
            assert_eq!(
                run(&[value, value], &[0, 2], Operation::Median)
                    .unwrap_err()
                    .reason,
                FallbackReason::InputMagnitude
            );
        }
        assert_eq!(
            run(&[f32::from_bits(1)], &[0, 1], Operation::Min)
                .unwrap_err()
                .reason,
            FallbackReason::SubnormalInput
        );
        for value in [f32::NAN, f32::INFINITY, f32::NEG_INFINITY] {
            assert_eq!(
                run(&[1.0, value], &[0, 2], Operation::Median)
                    .unwrap_err()
                    .reason,
                FallbackReason::NonFiniteInput
            );
        }
        assert!(run(&[-MAX_INPUT, MAX_INPUT], &[0, 2], Operation::Var).is_ok());
    }

    #[test]
    fn boundaries_and_late_failure_expose_no_partial_result() {
        for boundaries in [
            vec![],
            vec![0],
            vec![0, 0],
            vec![-1, 2],
            vec![0, 2, 1],
            vec![0, 1],
        ] {
            assert!(validate_partition(2, &boundaries).is_err());
        }
        assert!(validate_partition(0, &[0, 0]).is_err());
        let result = run(
            &[1.0, 3.0, 0.0, f32::MIN_POSITIVE],
            &[0, 2, 4],
            Operation::Var,
        );
        assert_eq!(
            result,
            Err(Fallback {
                group: Some(1),
                reason: FallbackReason::SubnormalMean
            })
        );
        let oversized = vec![1.0f32; MAX_GROUP_ROWS + 1];
        assert_eq!(
            run(
                &oversized,
                &[0, oversized.len() as isize],
                Operation::Median
            )
            .unwrap_err()
            .reason,
            FallbackReason::OversizedGroup
        );
    }
}
