//! Row statistics for Astropy's delete-one jackknife without its n by n-1 matrix.
//! Every resample is float64, even when the original statistic is not.

use crate::pairwise_sum;
use numpy::{IntoPyArray, PyArray1, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const MAX_ROWS: usize = 1 << 24;
pub(crate) const SIMD_MIN: usize = 512;
#[cfg(target_arch = "x86_64")]
mod lanes;

pub(crate) fn variance_lanes() -> usize {
    #[cfg(target_arch = "x86_64")]
    {
        lanes::width()
    }
    #[cfg(not(target_arch = "x86_64"))]
    {
        1
    }
}

fn variance_rows(input: &[f64], sums: &mut [f64]) {
    #[cfg(target_arch = "x86_64")]
    if input.len() >= SIMD_MIN && lanes::compute(input, sums) {
        return;
    }
    let m = input.len() - 1;
    let mut row = input[1..].to_vec();
    let mut squares = Vec::with_capacity(m);
    for (i, v) in sums.iter_mut().enumerate() {
        *v = crate::variance(&row, *v / m as f64, 0, &mut squares, false);
        if i < m {
            row[i] = input[i];
        }
    }
}

// A reduction of m slots sees m+1 source values. Compute m trees, one
// for each deletion before the last value. The extra final deletion is
// just an ordinary reduction of the first m values, done at the root.
fn sums(input: &[f64], output: &mut [f64]) {
    let m = output.len();
    debug_assert_eq!(input.len(), m + 1);
    if m <= 128 {
        // In a leaf, advancing the deletion by one replaces one slot.
        let mut row = [0.; 128];
        row[..m].copy_from_slice(&input[1..]);
        for (i, slot) in output.iter_mut().enumerate() {
            *slot = pairwise_sum(&row[..m]);
            row[i] = input[i];
        }
        return;
    }

    // Match the split of the *shortened* row. For deletions in the left
    // child, the right child is always shifted by one. For deletions in
    // the right child, the left child is always the original prefix.
    let mid = m / 2 / 8 * 8;
    let fixed_right = pairwise_sum(&input[mid + 1..]);
    let fixed_left = pairwise_sum(&input[..mid]);
    let (left, right) = output.split_at_mut(mid);
    sums(&input[..=mid], left);
    sums(&input[mid..], right);
    for v in left {
        *v += fixed_right;
    }
    for v in right {
        *v += fixed_left;
    }
}

fn medians(input: &[f64], output: &mut [f64]) {
    let mut ordered = input.to_vec();
    let k = input.len() / 2;
    let (below, center, above) = ordered.select_nth_unstable_by(k, f64::total_cmp);
    let mid = *center;
    let lo = below.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    // NumPy takes the mean of one or two central elements. Its add
    // reduction has a positive-zero initializer, including for -0.0.
    let (less, equal, more) = if input.len() % 2 == 0 {
        (0.0 + mid, 0.0 + lo, 0.0 + lo)
    } else {
        let hi = above.iter().copied().fold(f64::INFINITY, f64::min);
        // Normalize zero before division. A negative subnormal
        // divided by two can round to -0.0, which must survive.
        let mean = |a: f64, b: f64| (0.0 + (a + b)) / 2.;
        (mean(mid, hi), mean(lo, hi), mean(lo, mid))
    };
    for (v, out) in input.iter().zip(output) {
        *out = if *v < mid {
            less
        } else if *v > mid {
            more
        } else {
            equal
        };
    }
}

#[pyfunction]
#[pyo3(signature = (values, median, variance=false))]
pub(crate) fn jackknife_rows<'py>(
    py: Python<'py>,
    values: PyReadonlyArray1<'py, f64>,
    median: bool,
    variance: bool,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    let n = values.len();
    if !(2..=MAX_ROWS).contains(&n)
        || (variance && (median || n > 65_536))
        || !values.is_c_contiguous()
        || !values.dtype().is(numpy::dtype::<f64>(py))
        || values.data().align_offset(8) != 0
    {
        return Err(PyValueError::new_err(
            "invalid or unaligned jackknife input",
        ));
    }
    if !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(None);
    }
    let input = values.as_slice()?;
    let bound = if variance { 1e70_f64 } else { 1e100_f64 };
    if input
        .iter()
        .any(|x| (x.to_bits() & i64::MAX as u64) > bound.to_bits())
    {
        return Ok(None);
    }
    let mut output = vec![0.; n];
    if median {
        medians(input, &mut output);
    } else {
        let m = n - 1;
        sums(input, &mut output[..m]);
        output[m] = pairwise_sum(&input[..m]);
        for v in &mut output {
            *v += 0.0;
        }
        if variance {
            // Each mean changes the rounding of the differences. Keep
            // NumPy's two passes, including each row's reduction tree.
            variance_rows(input, &mut output);
        }
    }
    Ok(Some(output.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shortened_tree_matches_independent_reductions() {
        for n in [2, 8, 9, 16, 128, 129, 130, 257, 513, 2049] {
            let x: Vec<_> = (0..n)
                .map(|i| [1e35, 1., -1e35, -0., 3., -1., 1.5][i % 7])
                .collect();
            let mut got = vec![0.; n - 1];
            sums(&x, &mut got);
            for (i, v) in got.into_iter().enumerate() {
                let mut row = x.clone();
                row.remove(i);
                assert_eq!(v.to_bits(), pairwise_sum(&row).to_bits());
            }
        }
    }

    #[test]
    fn central_ranks_with_duplicate_values() {
        for n in 2..=8 {
            for mut digits in 0..3_usize.pow(n) {
                let x: Vec<_> = (0..n)
                    .map(|_| {
                        let v = (digits % 3) as f64 - 1.;
                        digits /= 3;
                        v
                    })
                    .collect();
                let mut got = vec![0.; x.len()];
                medians(&x, &mut got);
                for (i, v) in got.into_iter().enumerate() {
                    let mut row = x.clone();
                    row.remove(i);
                    row.sort_by(f64::total_cmp);
                    let k = row.len();
                    assert_eq!(v, (row[(k - 1) / 2] + row[k / 2]) / 2.);
                }
            }
        }
    }
}
