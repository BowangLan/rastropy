//! Resampling with replacement. NumPy owns the draw stream and its state.
//! The positions in a draw are significant for floating-point reductions.

use numpy::{IntoPyArray, PyArray1, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

// Select both middle order statistics from multiplicities. Equal values can
// have distinct ranks. As in NumPy, normalize zero *before* the division.
fn midpoint(a: f64, b: f64, odd: bool) -> f64 {
    if odd {
        0.0 + b
    } else {
        (0.0 + (a + b)) / 2.0
    }
}

fn medians(values: &[f64], draws: &[i64], width: usize) -> Vec<f64> {
    let n = values.len();
    let mut order: Vec<_> = (0..n).collect();
    order.sort_unstable_by(|&a, &b| values[a].total_cmp(&values[b]));
    let mut rank = vec![0; n];
    for (i, &index) in order.iter().enumerate() {
        rank[index] = i;
    }
    let high = width / 2;
    let low = (width - 1) / 2;
    let mut result = Vec::with_capacity(draws.len() / width);
    // Each byte holds the number of draws at or below that rank. No lane
    // can reach 128. Setting the high bit before subtraction prevents a
    // borrow from a neighbor. The first surviving high bit locates the rank.
    if n <= 16 && width <= 127 {
        const ONES: u128 = u128::MAX / 255;
        const FLAGS: u128 = ONES * 128;
        let masks: Vec<_> = rank.iter().map(|r| ONES << (r * 8)).collect();
        for row in draws.chunks_exact(width) {
            let counts = row.iter().fold(0u128, |sum, &i| sum + masks[i as usize]);
            let select = |k: usize| {
                let found = ((counts | FLAGS) - ONES * (k as u128 + 1)) & FLAGS;
                values[order[found.trailing_zeros() as usize / 8]]
            };
            result.push(midpoint(select(low), select(high), low == high));
        }
    } else {
        let mut counts = vec![0u32; n];
        for row in draws.chunks_exact(width) {
            counts.fill(0);
            for &i in row {
                counts[rank[i as usize]] += 1;
            }
            let mut i = 0;
            let mut total = counts[0] as usize;
            while total <= low {
                i += 1;
                total += counts[i] as usize;
            }
            let a = values[order[i]];
            while total <= high {
                i += 1;
                total += counts[i] as usize;
            }
            result.push(midpoint(a, values[order[i]], low == high));
        }
    }
    result
}

#[pyfunction]
pub(crate) fn bootstrap_rows<'py>(
    py: Python<'py>,
    values: PyReadonlyArray1<'py, f64>,
    draws: PyReadonlyArray1<'py, i64>,
    width: usize,
    statistic: &str,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    if values.data().align_offset(8) != 0
        || draws.data().align_offset(8) != 0
        || !values.is_c_contiguous()
        || !draws.is_c_contiguous()
        || !values.dtype().is(numpy::dtype::<f64>(py))
        || !draws.dtype().is(numpy::dtype::<i64>(py))
        || !(1..=65536).contains(&width)
        || !(1..=1 << 19).contains(&draws.len())
        || draws.len() % width != 0
    {
        return Err(PyValueError::new_err("expected aligned bootstrap rows"));
    }
    let x = values.as_slice()?;
    let indices = draws.as_slice()?;
    if indices.iter().any(|&i| (i as u64) >= x.len() as u64) {
        return Err(PyValueError::new_err("invalid bootstrap index"));
    }
    if statistic == "raw" {
        let samples: Vec<_> = indices.iter().map(|&i| x[i as usize]).collect();
        return Ok(samples.into_pyarray(py));
    }
    if statistic == "median" && x.len() <= 2 * width && x.len() <= 8192 {
        return Ok(medians(x, indices, width).into_pyarray(py));
    }
    let mut row = Vec::with_capacity(width);
    let mut squares = Vec::new();
    let mut output = Vec::with_capacity(indices.len() / width);
    for sample in indices.chunks_exact(width) {
        row.clear();
        row.extend(sample.iter().map(|&i| x[i as usize]));
        let value = match statistic {
            "median" => crate::exact_median(&mut row),
            "sum" => 0.0 + crate::pairwise_sum(&row),
            "mean" => (0.0 + crate::pairwise_sum(&row)) / width as f64,
            "var" | "std" => {
                let mean = (0.0 + crate::pairwise_sum(&row)) / width as f64;
                let var = crate::variance(&row, mean, 0, &mut squares, false);
                if statistic == "std" {
                    var.sqrt()
                } else {
                    var
                }
            }
            _ => return Err(PyValueError::new_err("invalid bootstrap statistic")),
        };
        output.push(value);
    }
    Ok(output.into_pyarray(py))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn all_short_draws_match_selection_including_zeros_and_ties() {
        let x = [4., -0., 0., -3., -3.];
        for width in 1..=7 {
            let mut indices = Vec::new();
            for mut k in 0..x.len().pow(width as u32) {
                for _ in 0..width {
                    indices.push((k % x.len()) as i64);
                    k /= x.len();
                }
            }
            for (row, actual) in indices
                .chunks_exact(width)
                .zip(medians(&x, &indices, width))
            {
                let mut values: Vec<_> = row.iter().map(|&i| x[i as usize]).collect();
                assert_eq!(actual.to_bits(), crate::exact_median(&mut values).to_bits());
            }
        }
    }
}
