//! Fused biweight estimators and event-count Bayesian Blocks dynamic programming.
//!
//! Input snapshots are owned before the GIL is released. Conservative numeric
//! guards return None so Python can execute the reference for ambiguous cases.
use numpy::{IntoPyArray, PyArray1, PyReadonlyArray1};
use pyo3::{exceptions::PyValueError, prelude::*};

fn biweight(
    values: &[f64],
    c: f64,
    initial: Option<f64>,
    variance: bool,
    modify_sample_size: bool,
) -> Option<f64> {
    let mut scratch = values.to_vec();
    let median = crate::exact_median(&mut scratch);
    let center = initial.unwrap_or(median);
    for value in &mut scratch {
        *value = (*value - median).abs();
    }
    let mad = crate::exact_median(&mut scratch);
    if mad == 0.0 {
        return Some(if variance { 0.0 } else { center });
    }
    if mad < 1e-50 || !mad.is_finite() {
        return None;
    }
    let scale = c * mad;
    let mut first = vec![0.0; values.len()];
    let mut second = vec![0.0; values.len()];
    let mut retained = 0usize;
    for (i, &value) in values.iter().enumerate() {
        let difference = value - center;
        let u = difference / scale;
        // Astropy computes powers before zeroing rejected contributions. Avoid
        // suppressing its overflow warnings by delegating extreme ratios.
        if !u.is_finite()
            || u.abs() > 1e20
            || (u.abs() - 1.0).abs() <= 128.0 * f64::EPSILON * u.abs().max(1.0)
        {
            return None;
        }
        if u.abs() >= 1.0 {
            continue;
        }
        retained += 1;
        let squared = u * u;
        let weight = 1.0 - squared;
        let weight2 = weight * weight;
        if variance {
            first[i] = (difference * difference) * (weight2 * weight2);
            second[i] = weight * (1.0 - 5.0 * squared);
        } else {
            first[i] = difference * weight2;
            second[i] = weight2;
        }
    }
    let numerator = crate::pairwise_sum(&first);
    let denominator = crate::pairwise_sum(&second);
    let l1 = second.iter().map(|v| v.abs()).sum::<f64>();
    // Cancellation in the variance denominator can magnify low-bit differences.
    if denominator.abs() <= 256.0 * f64::EPSILON * l1.max(1.0) {
        return None;
    }
    let result = if variance {
        let sample_size = if modify_sample_size {
            retained
        } else {
            values.len()
        };
        (sample_size as f64 * numerator) / (denominator.abs() * denominator.abs())
    } else {
        center + numerator / denominator
    };
    result.is_finite().then_some(result)
}

#[pyfunction(signature=(values, c, initial, variance, modify_sample_size))]
pub fn biweight_estimate(
    py: Python<'_>,
    values: PyReadonlyArray1<'_, f64>,
    c: f64,
    initial: Option<f64>,
    variance: bool,
    modify_sample_size: bool,
) -> PyResult<Option<f64>> {
    let owned = crate::owned_f64(&values)?;
    if owned.is_empty()
        || !c.is_finite()
        || !(0.1..=100.0).contains(&c)
        || initial.is_some_and(|value| !value.is_finite() || value.abs() > 1e50)
        || owned
            .iter()
            .any(|value| !value.is_finite() || value.abs() > 1e50)
    {
        return Err(PyValueError::new_err(
            "biweight arguments outside validated native domain",
        ));
    }
    Ok(py.detach(move || biweight(&owned, c, initial, variance, modify_sample_size)))
}

fn event_blocks(block_length: &[f64], counts: &[f64], prior: f64) -> Option<Vec<i64>> {
    let n = counts.len();
    if block_length
        .windows(2)
        .any(|pair| pair[0] - pair[1] < 1e-100)
    {
        return None;
    }
    let mut best = vec![0.0; n];
    let mut last = vec![0usize; n];
    for end in 0..n {
        let mut count = 0.0;
        let (mut maximum, mut second) = (f64::NEG_INFINITY, f64::NEG_INFINITY);
        let mut winner = 0;
        let mut magnitude = prior.abs().max(1.0);
        for start in (0..=end).rev() {
            count += counts[start]; // integer sums remain exactly representable
            let width = block_length[start] - block_length[end + 1];
            let fitness = if count == 0.0 {
                0.0
            } else {
                count * (count / width).ln()
            };
            let mut score = fitness - prior;
            if start > 0 {
                score += best[start - 1];
            }
            if !score.is_finite() {
                return None;
            }
            magnitude = magnitude.max(score.abs()).max(fitness.abs());
            if score > maximum || (score == maximum && start < winner) {
                second = maximum;
                maximum = score;
                winner = start;
            } else if score > second {
                second = score;
            }
        }
        // libm and NumPy logarithms can round differently. This screen is an
        // engineering guard, not a formal error bound for every DP recurrence.
        let guard = 256.0 * f64::EPSILON * (end + 1) as f64 * magnitude;
        if second.is_finite() && maximum - second <= guard {
            return None;
        }
        best[end] = maximum;
        last[end] = winner;
    }
    let mut changes = vec![n as i64];
    let mut index = n;
    while index > 0 {
        index = last[index - 1];
        changes.push(index as i64);
    }
    changes.reverse();
    // Reference backtracking allocates N slots and has a special boundary
    // behavior when every cell is split. Delegate rather than silently return
    // an idealized N+1-edge partition in that case.
    if changes.len() > n {
        return None;
    }
    Some(changes)
}

#[pyfunction]
pub fn bayesian_events<'py>(
    py: Python<'py>,
    block_length: PyReadonlyArray1<'py, f64>,
    counts: PyReadonlyArray1<'py, f64>,
    prior: f64,
) -> PyResult<Option<Bound<'py, PyArray1<i64>>>> {
    let lengths = crate::owned_f64(&block_length)?;
    let counts = crate::owned_f64(&counts)?;
    if counts.is_empty()
        || lengths.len() != counts.len() + 1
        || !prior.is_finite()
        || !(0.0..=1000.0).contains(&prior)
        || lengths
            .iter()
            .any(|value| !value.is_finite() || !(0.0..=1e100).contains(value))
        || counts
            .iter()
            .any(|value| !value.is_finite() || *value < 0.0 || value.fract() != 0.0)
        || counts.iter().sum::<f64>() > (1u64 << 48) as f64
    {
        return Err(PyValueError::new_err(
            "invalid native event-block dimensions or numeric domain",
        ));
    }
    Ok(py
        .detach(move || event_blocks(&lengths, &counts, prior))
        .map(|indices| indices.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn biweight_constant_and_cutoff() {
        assert_eq!(biweight(&[7.0; 100], 6.0, None, false, false), Some(7.0));
        assert_eq!(biweight(&[7.0; 100], 9.0, None, true, false), Some(0.0));
        assert!(biweight(&[-1.0, 0.0, 1.0], 1.0, None, false, false).is_none());
    }
    #[test]
    fn event_tie_delegation() {
        assert!(event_blocks(&[3.0, 2.0, 1.0, 0.0], &[0.0; 3], 0.0).is_none());
        assert_eq!(
            event_blocks(&[3.0, 2.0, 1.0, 0.0], &[1.0; 3], 5.0),
            Some(vec![0, 3])
        );
    }
}
