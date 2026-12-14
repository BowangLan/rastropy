//! Exact unweighted histogram membership with a uniform-bin index estimate.
//! Actual supplied edge comparisons correct floating-point index estimates.
use numpy::{IntoPyArray, PyArray1, PyReadonlyArray1};
use pyo3::{exceptions::PyValueError, prelude::*};

fn count(values: &[f64], edges: &[f64]) -> Option<Vec<isize>> {
    let bins = edges.len() - 1;
    let first = edges[0];
    let last = edges[bins];
    let span = last - first;
    if span < 1e-100 || !span.is_finite() || edges.windows(2).any(|p| p[1] <= p[0]) {
        return None;
    }
    let normalization = bins as f64 / span;
    let mut counts = vec![0isize; bins];
    for &value in values {
        // Fuse validation with counting: nonfinite data selects reference
        // counting without a second full data pass or partial output exposure.
        if !value.is_finite() {
            return None;
        }
        if value < first || value > last {
            continue;
        }
        let mut bin = (((value - first) * normalization) as usize).min(bins - 1);
        // The estimate is only a search hint. Comparing actual edges handles
        // last-edge inclusion, exact boundaries and neighboring representables.
        while bin > 0 && value < edges[bin] {
            bin -= 1;
        }
        while bin + 1 < bins && value >= edges[bin + 1] {
            bin += 1;
        }
        counts[bin] += 1;
    }
    Some(counts)
}

#[pyfunction]
pub fn histogram_uniform<'py>(
    py: Python<'py>,
    values: PyReadonlyArray1<'py, f64>,
    edges: PyReadonlyArray1<'py, f64>,
) -> PyResult<Option<Bound<'py, PyArray1<isize>>>> {
    let values = crate::owned_f64(&values)?;
    let edges = crate::owned_f64(&edges)?;
    if !(2..=4097).contains(&edges.len()) || edges.iter().any(|v| !v.is_finite() || v.abs() > 1e100)
    {
        return Err(PyValueError::new_err(
            "invalid native histogram values or edge domain",
        ));
    }
    Ok(py
        .detach(move || count(&values, &edges))
        .map(|v| v.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn endpoints_and_neighbors() {
        let edges = [0.0, 0.5, 1.0];
        let values = [
            -1.0,
            0.0,
            f64::from_bits(0.5f64.to_bits() - 1),
            0.5,
            1.0,
            2.0,
        ];
        assert_eq!(count(&values, &edges), Some(vec![2, 2]));
        assert!(count(&values, &[0.0, 0.0, 1.0]).is_none());
    }
}
