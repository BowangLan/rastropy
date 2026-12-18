//! Bounded NaN-aware segment kernels for Astropy column and time series groups.
//!
//! Target: Astropy downsample.reduceat's explicit callable loop. This is NOT
//! Astropy's different, specialized nanmean_reduceat default implementation.
pub(crate) mod masked;
use numpy::{
    Element, IntoPyArray, PyArray1, PyArrayDescrMethods, PyArrayMethods, PyUntypedArrayMethods,
};
use pyo3::{
    exceptions::{PyMemoryError, PyValueError},
    prelude::*,
    types::PyBool,
};
use std::collections::TryReserveError;

const MAX_ROWS: usize = 10_000_000;
const MAX_GROUPS: usize = 1_000_000;
const MAX_SNAPSHOT_BYTES: usize = 128 * 1024 * 1024;
const MIN_F64: f64 = 1e-100;
const MAX_F64: f64 = 1e100;
const MIN_F32: f32 = 1e-30;
const MAX_F32: f32 = 1e30;

type Arrays<'py, T> = (Bound<'py, PyArray1<T>>, Bound<'py, PyArray1<isize>>);
type OwnedInputs<T> = (Vec<T>, Vec<isize>);

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Operation {
    Min,
    Max,
    Mean,
    Median,
    Variance,
    Std,
}

impl TryFrom<&str> for Operation {
    type Error = &'static str;

    fn try_from(value: &str) -> Result<Self, Self::Error> {
        match value {
            "nanmin" => Ok(Self::Min),
            "nanmax" => Ok(Self::Max),
            "nanmean" => Ok(Self::Mean),
            "nanmedian" => Ok(Self::Median),
            "nanvar" => Ok(Self::Variance),
            "nanstd" => Ok(Self::Std),
            _ => Err("unknown native segmented NaN operation"),
        }
    }
}

#[derive(Debug)]
struct Reduced<T> {
    values: Vec<T>,
    all_nan_groups: Vec<isize>,
}

fn shape_supported<T>(n: usize, groups: usize) -> bool {
    n > 0
        && n <= MAX_ROWS
        && groups > 0
        && groups <= MAX_GROUPS
        && groups <= n
        && n.checked_mul(std::mem::size_of::<T>())
            .and_then(|input| {
                groups
                    .checked_mul(std::mem::size_of::<isize>())
                    .and_then(|metadata| input.checked_add(metadata))
            })
            .is_some_and(|bytes| bytes <= MAX_SNAPSHOT_BYTES && bytes <= isize::MAX as usize)
}

fn valid_starts(n: usize, starts: &[isize]) -> bool {
    if n == 0
        || n > MAX_ROWS
        || starts.is_empty()
        || starts.len() > MAX_GROUPS
        || starts.len() > n
        || starts[0] != 0
    {
        return false;
    }
    for (i, &start) in starts.iter().enumerate() {
        if start < 0 || start as usize >= n {
            return false;
        }
        let stop = starts.get(i + 1).copied().unwrap_or(n as isize);
        if stop <= start || stop as usize > n {
            return false;
        }
    }
    true
}

trait Kernel: Copy + PartialOrd {
    fn same_bits(self, other: Self) -> bool;
    fn supported(self) -> bool;
    fn is_nan(self) -> bool;
    fn zero() -> Self;
    fn placeholder() -> Self;
    fn mean(values: &[Self], count: usize) -> Option<Self>;
    fn median(values: &mut [Self]) -> Option<Self>;
    fn square_delta(self, center: Self) -> Option<Self>;
    fn root(self) -> Self;
}

fn normal_or_zero_f64(value: f64) -> bool {
    let bits = value.to_bits() & 0x7fff_ffff_ffff_ffff;
    bits == 0 || ((bits >> 52) != 0 && (bits >> 52) != 0x7ff)
}

impl Kernel for f64 {
    fn same_bits(self, other: Self) -> bool {
        self.to_bits() == other.to_bits()
    }

    fn supported(self) -> bool {
        let bits = self.to_bits() & 0x7fff_ffff_ffff_ffff;
        if bits >> 52 == 0x7ff {
            // Accept quiet NaNs with arbitrary sign/payload. Reject Infinity
            // and signaling NaNs without first performing an FP comparison.
            return bits & 0x0008_0000_0000_0000 != 0;
        }
        bits == 0 || (MIN_F64.to_bits()..=MAX_F64.to_bits()).contains(&bits)
    }

    fn is_nan(self) -> bool {
        self.to_bits() & 0x7fff_ffff_ffff_ffff > 0x7ff0_0000_0000_0000
    }

    fn zero() -> Self {
        0.0
    }

    fn placeholder() -> Self {
        Self::from_bits(0x7ff8_0000_0000_0000)
    }

    fn mean(values: &[Self], count: usize) -> Option<Self> {
        // np.sum's outer +0 reduction identity is distinct from the internal
        // pairwise_sum identity (-0 for n<8), notably for signed-zero groups.
        let sum = 0.0 + crate::pairwise_sum(values);
        let result = sum / count as f64;
        normal_or_zero_f64(result).then_some(result)
    }

    fn median(values: &mut [Self]) -> Option<Self> {
        let result = crate::exact_median(values);
        normal_or_zero_f64(result).then_some(result)
    }

    fn square_delta(self, center: Self) -> Option<Self> {
        // The admitted magnitudes and length bound keep the squares normal or zero.
        let d = self - center;
        Some(d * d)
    }

    fn root(self) -> Self {
        self.sqrt()
    }
}

impl Kernel for f32 {
    fn same_bits(self, other: Self) -> bool {
        self.to_bits() == other.to_bits()
    }

    fn supported(self) -> bool {
        let bits = self.to_bits() & 0x7fff_ffff;
        if bits >> 23 == 0xff {
            return bits & 0x0040_0000 != 0;
        }
        bits == 0 || (MIN_F32.to_bits()..=MAX_F32.to_bits()).contains(&bits)
    }

    fn is_nan(self) -> bool {
        self.to_bits() & 0x7fff_ffff > 0x7f80_0000
    }

    fn zero() -> Self {
        0.0
    }

    fn placeholder() -> Self {
        Self::from_bits(0x7fc0_0000)
    }

    fn mean(values: &[Self], count: usize) -> Option<Self> {
        let sum = crate::grouped_f32::numpy_sum_f32(values);
        // NumPy 2.5.5 nanmean: sum gives a float32 scalar; cnt is np.intp.
        // _divide_by_count uses a.dtype.type(a/b): strong f32/intp promotes
        // this division to f64, followed by the cast back to f32.
        let quotient = (sum as f64) / count as f64;
        let magnitude = quotient.to_bits() & 0x7fff_ffff_ffff_ffff;
        if magnitude != 0
            && (magnitude < (f32::MIN_POSITIVE as f64).to_bits()
                || magnitude > (f32::MAX as f64).to_bits())
        {
            // Reject before an underflow/overflow-sensitive f32 cast. The
            // original caller, not this helper, owns unsupported behavior.
            return None;
        }
        Some(quotient as f32)
    }

    fn median(values: &mut [Self]) -> Option<Self> {
        crate::grouped_f32::exact_median_f32(values)
    }

    fn square_delta(self, center: Self) -> Option<Self> {
        // Check before subtracting or squaring in f32. At most 4096 terms
        // of magnitude <= 2^112 leave room for pairwise addition.
        let magnitude = (f64::from(self) - f64::from(center)).abs();
        if magnitude != 0.0 && !(2.0f64.powi(-63)..=2.0f64.powi(56)).contains(&magnitude) {
            return None;
        }
        let d = self - center;
        Some(d * d)
    }

    fn root(self) -> Self {
        self.sqrt()
    }
}

const MAX_SCATTER_ROWS: usize = 4096;

/// NumPy nanvar(ddof=0) reduces at the original positions in BOTH passes.
/// Packing finite samples changes the summation tree even if the count agrees.
fn scatter<T: Kernel>(group: &[T], work: &mut Vec<T>, op: Operation) -> Option<T> {
    work.clear();
    let mut count = 0;
    for &x in group {
        if x.is_nan() {
            work.push(T::zero());
        } else {
            work.push(x);
            count += 1;
        }
    }
    // With explicit permission the caller replays these groups in Astropy,
    // replacing this placeholder with the actual scalar and any warnings.
    if count == 0 {
        return Some(T::placeholder());
    }
    let center = T::mean(work, count)?;
    for (out, &x) in work.iter_mut().zip(group) {
        if !x.is_nan() {
            *out = x.square_delta(center)?;
        }
    }
    let variance = T::mean(work, count)?;
    Some(if op == Operation::Std {
        variance.root()
    } else {
        variance
    })
}

// Every non-missing value is finite. The only equal values with different
// words are signed zeros. NumPy can resolve that tie in SIMD-dependent order.
fn extremum<T: Kernel>(group: &[T], minimum: bool) -> Option<T> {
    let mut observed = group.iter().copied().filter(|v| !v.is_nan());
    let mut best = observed.next()?;
    for value in observed {
        if value == best {
            if !value.same_bits(best) {
                return None;
            }
        } else if (value < best) == minimum {
            best = value;
        }
    }
    Some(best)
}

fn reduce_owned<T: Kernel>(
    values: &mut [T],
    starts: &[isize],
    operation: Operation,
    allow_all_nan: bool,
) -> Result<Option<Reduced<T>>, TryReserveError> {
    if !shape_supported::<T>(values.len(), starts.len())
        || !valid_starts(values.len(), starts)
        || values.iter().any(|&value| !value.supported())
    {
        return Ok(None);
    }
    let spread = matches!(operation, Operation::Variance | Operation::Std);
    let bounded = spread || matches!(operation, Operation::Min | Operation::Max);
    if bounded && !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(None);
    }
    let mut all_nan = Vec::new();
    all_nan.try_reserve_exact(starts.len())?;
    // Classify EVERY group by integer NaN words before any floating operation.
    // In particular, a later all-NaN group must cause allow=false rejection
    // before a preceding finite group's mean/median is evaluated.
    for (group_index, &start) in starts.iter().enumerate() {
        let stop = starts
            .get(group_index + 1)
            .copied()
            .unwrap_or(values.len() as isize);
        if bounded && (stop - start) as usize > MAX_SCATTER_ROWS {
            return Ok(None);
        }
        if values[start as usize..stop as usize]
            .iter()
            .all(|&value| value.is_nan())
        {
            all_nan.push(group_index as isize);
        }
    }
    if !allow_all_nan && !all_nan.is_empty() {
        return Ok(None);
    }
    let mut work = Vec::new();
    if spread {
        work.try_reserve_exact(values.len().min(MAX_SCATTER_ROWS))?;
    }
    let mut output = Vec::new();
    output.try_reserve_exact(starts.len())?;
    for (group_index, &start) in starts.iter().enumerate() {
        let stop = starts
            .get(group_index + 1)
            .copied()
            .unwrap_or(values.len() as isize);
        let group = &mut values[start as usize..stop as usize];
        let result = match operation {
            // Empty groups always delegate, even if allow_all_nan was set.
            Operation::Min => extremum(group, true),
            Operation::Max => extremum(group, false),
            Operation::Variance | Operation::Std => scatter(group, &mut work, operation),
            Operation::Mean => {
                let mut count = 0;
                for value in group.iter_mut() {
                    if value.is_nan() {
                        *value = T::zero();
                    } else {
                        count += 1;
                    }
                }
                if count == 0 {
                    Some(T::placeholder())
                } else {
                    T::mean(group, count)
                }
            }
            Operation::Median => {
                let mut count = 0;
                for i in 0..group.len() {
                    if !group[i].is_nan() {
                        group[count] = group[i];
                        count += 1;
                    }
                }
                // An all-NaN median preserves the last sign and payload.
                if count == 0 {
                    Some(group[group.len() - 1])
                } else {
                    T::median(&mut group[..count])
                }
            }
        };
        let Some(result) = result else {
            return Ok(None);
        };
        output.push(result);
    }
    Ok(Some(Reduced {
        values: output,
        all_nan_groups: all_nan,
    }))
}

fn check_layout<T: Element>(array: &Bound<'_, PyArray1<T>>) -> PyResult<()> {
    if array.dtype().is_native_byteorder() != Some(true)
        || !array.is_c_contiguous()
        || array.data().align_offset(std::mem::align_of::<T>()) != 0
    {
        return Err(PyValueError::new_err(
            "native segmented arrays must be native-endian, aligned and C-contiguous",
        ));
    }
    Ok(())
}

fn own<T: Copy>(values: &[T]) -> PyResult<Vec<T>> {
    let mut result = Vec::new();
    result
        .try_reserve_exact(values.len())
        .map_err(|_| PyMemoryError::new_err("native segmented snapshot allocation failed"))?;
    result.extend_from_slice(values);
    Ok(result)
}

fn inputs<T: Element + Copy>(
    values: &Bound<'_, PyAny>,
    starts: &Bound<'_, PyAny>,
) -> PyResult<Option<OwnedInputs<T>>> {
    let values = values
        .cast::<PyArray1<T>>()
        .map_err(|_| PyValueError::new_err("native values need an exact float dtype and rank1"))?;
    let starts = starts
        .cast::<PyArray1<isize>>()
        .map_err(|_| PyValueError::new_err("native starts need intp dtype and rank1"))?;
    check_layout(values)?;
    check_layout(starts)?;
    let n = values.shape()[0];
    if !shape_supported::<T>(n, starts.shape()[0]) {
        return Ok(None);
    }
    // All shape/resource/partition checks precede either owned snapshot.
    let owned_starts = {
        let borrow = starts
            .try_readonly()
            .map_err(|_| PyValueError::new_err("native starts have a conflicting borrow"))?;
        let slice = borrow
            .as_slice()
            .map_err(|_| PyValueError::new_err("native starts must be C-contiguous"))?;
        if !valid_starts(n, slice) {
            return Ok(None);
        }
        own(slice)?
    };
    let owned_values = {
        let borrow = values
            .try_readonly()
            .map_err(|_| PyValueError::new_err("native values have a conflicting borrow"))?;
        own(borrow
            .as_slice()
            .map_err(|_| PyValueError::new_err("native values must be C-contiguous"))?)?
    };
    Ok(Some((owned_values, owned_starts)))
}

fn call<'py, T: Element + Kernel + Send>(
    py: Python<'py>,
    values: &Bound<'py, PyAny>,
    starts: &Bound<'py, PyAny>,
    operation: &Bound<'py, PyAny>,
    allow_all_nan: bool,
) -> PyResult<Option<Arrays<'py, T>>> {
    let operation = operation
        .extract::<&str>()
        .map_err(|_| PyValueError::new_err("native operation must be a string"))?;
    let operation = Operation::try_from(operation).map_err(PyValueError::new_err)?;
    let Some((mut owned_values, owned_starts)) = inputs::<T>(values, starts)? else {
        return Ok(None);
    };
    let result = py
        .detach(move || reduce_owned(&mut owned_values, &owned_starts, operation, allow_all_nan))
        .map_err(|_| PyMemoryError::new_err("native segmented output allocation failed"))?;
    Ok(result.map(|result| {
        (
            result.values.into_pyarray(py),
            result.all_nan_groups.into_pyarray(py),
        )
    }))
}

fn exact_bool(value: &Bound<'_, PyAny>) -> PyResult<bool> {
    Ok(value
        .cast::<PyBool>()
        .map_err(|_| PyValueError::new_err("allow_all_nan must be an actual Python bool"))?
        .is_true())
}

#[pyfunction(signature = (values, starts, operation, *, allow_all_nan=false))]
pub fn segmented_nan_reduce_f64<'py>(
    py: Python<'py>,
    values: &Bound<'py, PyAny>,
    starts: &Bound<'py, PyAny>,
    operation: &Bound<'py, PyAny>,
    #[pyo3(from_py_with = exact_bool)] allow_all_nan: bool,
) -> PyResult<Option<Arrays<'py, f64>>> {
    call::<f64>(py, values, starts, operation, allow_all_nan)
}

#[pyfunction(signature = (values, starts, operation, *, allow_all_nan=false))]
pub fn segmented_nan_reduce_f32<'py>(
    py: Python<'py>,
    values: &Bound<'py, PyAny>,
    starts: &Bound<'py, PyAny>,
    operation: &Bound<'py, PyAny>,
    #[pyo3(from_py_with = exact_bool)] allow_all_nan: bool,
) -> PyResult<Option<Arrays<'py, f32>>> {
    call::<f32>(py, values, starts, operation, allow_all_nan)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn run<T: Kernel>(values: &[T], starts: &[isize], op: Operation) -> Option<Reduced<T>> {
        reduce_owned(&mut values.to_vec(), starts, op, true).unwrap()
    }

    #[test]
    fn extrema_preserve_the_original_observation_or_delegate() {
        for op in [Operation::Min, Operation::Max] {
            for zeros in [[0.0_f64, -0.0], [-0.0, 0.0]] {
                assert!(run(&zeros, &[0], op).is_none());
            }
            assert!(run(&[2.0f32, f32::NAN], &[0, 1], op).is_none());
            assert!(run(&[f32::NEG_INFINITY, 1.0], &[0], op).is_none());
            assert!(run(&[1.0f64; MAX_SCATTER_ROWS + 1], &[0], op).is_none());
            if crate::short_stack_mad::short_stack_fp_supported() {
                let a = [f32::NAN, -0.0, -0.0, 7.0, f32::NAN, -1.0, 7.0];
                let out = run(&a, &[0, 3], op).unwrap();
                assert_eq!(out.values[0].to_bits(), (-0.0f32).to_bits());
                assert_eq!(out.values[1], if op == Operation::Min { -1.0 } else { 7.0 });
            }
        }
    }

    #[test]
    fn scatter_guards_and_finite_count() {
        for op in [Operation::Std, Operation::Variance] {
            assert!(reduce_owned(&mut [1.0f32, f32::NAN], &[0, 1], op, false)
                .unwrap()
                .is_none());
            assert!(run(&[1.0f64; MAX_SCATTER_ROWS + 1], &[0], op).is_none());
            assert!(run(&[0.0f32, 1e-25], &[0], op).is_none());
            assert!(run(&[1e29f32, -1e29], &[0], op).is_none());
            if crate::short_stack_mad::short_stack_fp_supported() {
                let gaps = run(&[f32::NAN, 7.0, f32::NAN], &[0, 1, 2], op).unwrap();
                assert_eq!(gaps.all_nan_groups, [0, 2]);
                assert!(gaps.values[0].is_nan() && gaps.values[2].is_nan());
                let x = [1.0, f64::NAN, 5.0, -0.0, f64::NAN];
                let expected = if op == Operation::Std { 2.0 } else { 4.0 };
                let a = run(&x, &[0, 3], op).unwrap();
                assert_eq!(a.values, [expected, 0.0]);
                assert_eq!(a.values[1].to_bits(), 0);
                let b = run(&x.map(|v| v as f32), &[0, 3], op).unwrap();
                assert_eq!(b.values, [expected as f32, 0.0]);
                assert!(run(&[1.0f32; MAX_SCATTER_ROWS], &[0], op).is_some());
            }
        }
    }

    #[test]
    fn partition_and_resource_preflight_without_large_allocations() {
        assert!(crate::grouped_f32::exact_median_f32(&mut []).is_none());
        assert!(valid_starts(8, &[0, 1, 3, 7]));
        for (n, starts) in [
            (0, vec![]),
            (2, vec![]),
            (2, vec![1]),
            (2, vec![0, 0]),
            (2, vec![0, -1]),
            (2, vec![0, 2]),
            (3, vec![0, 2, 1]),
        ] {
            assert!(!valid_starts(n, &starts));
        }
        assert!(valid_starts(4096, &[0]));
        assert!(valid_starts(4097, &[0]));
        assert!(valid_starts(65536, &[0, 4097]));
        assert!(valid_starts(MAX_ROWS, &[0]));
        assert!(shape_supported::<f64>(MAX_ROWS, MAX_GROUPS));
        assert!(!shape_supported::<f64>(MAX_ROWS + 1, 1));
        assert!(!shape_supported::<f32>(MAX_ROWS, MAX_GROUPS + 1));
        assert!(!shape_supported::<f64>(usize::MAX, usize::MAX));
        assert!(shape_supported::<f64>(MAX_ROWS, 1));
        assert!(!shape_supported::<f64>(1, MAX_GROUPS));
        assert!(!shape_supported::<[u8; 16]>(MAX_ROWS, 1));
    }

    #[test]
    fn quiet_nan_payloads_are_accepted_and_unsafe_values_rejected_by_bits() {
        for value in [
            f64::from_bits(0x7ff8_0000_0000_0012),
            f64::from_bits(0xfff9_0000_0000_0067),
        ] {
            assert!(value.supported() && value.is_nan());
        }
        for value in [
            f64::INFINITY,
            f64::NEG_INFINITY,
            f64::from_bits(0x7ff0_0000_0000_0001),
            f64::from_bits(1),
            f64::from_bits(0x8000_0000_0000_0001),
            1e101,
            1e-101,
        ] {
            assert!(!value.supported());
        }
        for value in [f32::from_bits(0x7fc0_0027), f32::from_bits(0xffc1_0067)] {
            assert!(value.supported() && value.is_nan());
        }
        for value in [
            f32::INFINITY,
            f32::NEG_INFINITY,
            f32::from_bits(0x7f80_0001),
            f32::from_bits(1),
            f32::from_bits(0x8000_0001),
            1e31,
            1e-31,
        ] {
            assert!(!value.supported());
        }
        for value in [-0.0f64, 0.0, MIN_F64, -MIN_F64, MAX_F64, -MAX_F64] {
            assert!(value.supported());
        }
        for value in [-0.0f32, 0.0, MIN_F32, -MIN_F32, MAX_F32, -MAX_F32] {
            assert!(value.supported());
        }
    }

    #[test]
    fn mean_preserves_nan_positions_in_the_pairwise_tree_instead_of_compacting() {
        let values = [1e16, f64::NAN, 1., -1e16, 1., 1., 1., 1., 1.];
        let output = run(&values, &[0], Operation::Mean).unwrap();
        assert_eq!(output.values[0].to_bits(), 0.625f64.to_bits());
        let compact = [1e16, 1., -1e16, 1., 1., 1., 1., 1.];
        assert_eq!(
            ((0.0 + crate::pairwise_sum(&compact)) / 8.0).to_bits(),
            0.5f64.to_bits()
        );
        let values = [1e8f32, f32::NAN, 1., -1e8, 1., 1., 1., 1., 1.];
        assert_eq!(
            run(&values, &[0], Operation::Mean).unwrap().values[0].to_bits(),
            0.625f32.to_bits()
        );
        let compact = [1e8f32, 1., -1e8, 1., 1., 1., 1., 1.];
        assert_eq!(
            (crate::grouped_f32::numpy_sum_f32(&compact) / 8.0).to_bits(),
            0.5f32.to_bits()
        );
    }

    #[test]
    fn mean_does_not_widen_float32_accumulation() {
        let input = [16_777_216f32, 1., -16_777_216.];
        assert_eq!(
            run(&input, &[0], Operation::Mean).unwrap().values[0].to_bits(),
            0f32.to_bits()
        );
        assert_ne!(
            (input.iter().map(|&v| v as f64).sum::<f64>() / 3.0) as f32,
            0.0
        );
    }

    #[test]
    fn all_nan_metadata_is_complete_ordered_and_not_a_public_nan_bit_claim() {
        let input = [
            f64::NAN,
            f64::from_bits(0xfff8_0000_0000_0067),
            4.,
            2.,
            f64::NAN,
        ];
        for op in [Operation::Mean, Operation::Median] {
            let output = run(&input, &[0, 2, 4], op).unwrap();
            assert_eq!(output.all_nan_groups, [0, 2]);
            assert_eq!(
                output.values[0].to_bits(),
                if op == Operation::Mean {
                    f64::placeholder().to_bits()
                } else {
                    input[1].to_bits()
                }
            );
            assert_eq!(output.values[1].to_bits(), 3f64.to_bits());
            assert_eq!(output.values[2].to_bits(), f64::placeholder().to_bits());
        }
        let output = run(
            &[f32::NAN, 2., f32::NAN, 4.],
            &[0, 1, 2, 3],
            Operation::Median,
        )
        .unwrap();
        assert_eq!(output.all_nan_groups, [0, 2]);
        assert_eq!(output.values[1], 2.);
        assert_eq!(output.values[3], 4.);
    }

    #[test]
    fn all_nan_decline_happens_before_any_group_arithmetic() {
        #[derive(Clone, Copy, PartialEq, PartialOrd)]
        struct Word(bool);
        impl Kernel for Word {
            fn same_bits(self, _other: Self) -> bool {
                panic!("unexpected comparison")
            }
            fn supported(self) -> bool {
                true
            }
            fn is_nan(self) -> bool {
                self.0
            }
            fn zero() -> Self {
                Self(false)
            }
            fn placeholder() -> Self {
                Self(true)
            }
            fn mean(_: &[Self], _: usize) -> Option<Self> {
                panic!("arithmetic before all-NaN policy")
            }
            fn median(_: &mut [Self]) -> Option<Self> {
                panic!("arithmetic before all-NaN policy")
            }
            fn square_delta(self, _: Self) -> Option<Self> {
                panic!("subtraction before all-NaN policy")
            }
            fn root(self) -> Self {
                panic!("square root before all-NaN policy")
            }
        }
        for op in [
            Operation::Min,
            Operation::Max,
            Operation::Mean,
            Operation::Median,
            Operation::Variance,
            Operation::Std,
        ] {
            assert!(
                reduce_owned(&mut [Word(false), Word(true)], &[0, 1], op, false)
                    .unwrap()
                    .is_none()
            );
        }
        let input = [f32::NAN, f32::from_bits(0xffc0_0167)];
        let output = run(&input, &[0], Operation::Median).unwrap();
        assert_eq!(output.values[0].to_bits(), input[1].to_bits());
        assert!(
            reduce_owned(&mut input.to_vec(), &[0], Operation::Median, false)
                .unwrap()
                .is_none()
        );
    }

    #[test]
    fn finite_medians_compact_nan_values_and_normalize_signed_zero() {
        for op in [Operation::Mean, Operation::Median] {
            assert_eq!(
                run(&[-0.0f64, f64::NAN], &[0], op).unwrap().values[0].to_bits(),
                0f64.to_bits()
            );
            assert_eq!(
                run(&[-0.0f32, f32::NAN], &[0], op).unwrap().values[0].to_bits(),
                0f32.to_bits()
            );
        }
        assert_eq!(
            run(
                &[4., f64::NAN, 1., 3., f64::NAN, 2.],
                &[0],
                Operation::Median
            )
            .unwrap()
            .values,
            [2.5]
        );
        assert_eq!(
            run(
                &[4f32, f32::NAN, 1., 3., f32::NAN, 2.],
                &[0],
                Operation::Median
            )
            .unwrap()
            .values,
            [2.5]
        );
    }

    #[test]
    fn constant_and_zero_invariants_across_pairwise_boundaries() {
        for n in [1, 2, 7, 8, 127, 128, 129, 4095, 4096, 4097, 65536] {
            let values64: Vec<f64> = (0..n)
                .map(|i| if i % 3 == 1 { f64::NAN } else { 2.5 })
                .collect();
            let values32: Vec<f32> = (0..n)
                .map(|i| if i % 3 == 1 { f32::NAN } else { 2.5 })
                .collect();
            for op in [Operation::Mean, Operation::Median] {
                assert_eq!(run(&values64, &[0], op).unwrap().values, [2.5]);
                assert_eq!(run(&values32, &[0], op).unwrap().values, [2.5]);
                assert_eq!(
                    run(&vec![-0f64; n], &[0], op).unwrap().values[0].to_bits(),
                    0f64.to_bits()
                );
                assert_eq!(
                    run(&vec![-0f32; n], &[0], op).unwrap().values[0].to_bits(),
                    0f32.to_bits()
                );
            }
        }
    }

    #[test]
    fn partition_independence_and_whole_column_rejection() {
        let values = [1., f64::NAN, 5., 2., 8., f64::NAN, 3., 4.];
        let starts = [0, 3, 5];
        for op in [Operation::Mean, Operation::Median] {
            let whole = run(&values, &starts, op).unwrap();
            for i in 0..starts.len() {
                let stop = starts.get(i + 1).copied().unwrap_or(values.len() as isize);
                let single = run(&values[starts[i] as usize..stop as usize], &[0], op).unwrap();
                assert_eq!(whole.values[i].to_bits(), single.values[0].to_bits());
            }
            assert!(run(&[1., 2., f64::INFINITY], &[0, 2], op).is_none());
        }
    }

    #[test]
    fn float32_underflow_sensitive_mean_declines_before_cast() {
        let mut values = vec![0f32; 4096];
        values[0] = MIN_F32;
        values[1] = -f32::from_bits(MIN_F32.to_bits() + 1);
        assert!(run(&values, &[0], Operation::Mean).is_none());
        assert_eq!(
            run(&values, &[0], Operation::Median).unwrap().values[0].to_bits(),
            0f32.to_bits()
        );
    }
}
