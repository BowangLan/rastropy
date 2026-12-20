//! Gaussian point-measure Bayesian Blocks, with conservative PELT pruning.
//! Keep a contiguous suffix so its reverse sums are identical to NumPy's.
//! The rounding budget and the discard inequality are derived in
//! docs/benchmarks/development293/PROOF.md.

use numpy::{IntoPyArray, PyArray1, PyReadonlyArray1};
use pyo3::{exceptions::PyValueError, prelude::*};

const MAX: usize = 2_000_000;

fn budget(a: &[f64], b: &[f64], prior: f64) -> f64 {
    let n = a.len() as f64;
    let energy: f64 = a.iter().zip(b).map(|(w, y)| y * y / w).sum();
    128.0 * f64::EPSILON * n * (1.0 + n * prior + energy)
}

fn solve(a: &[f64], b: &[f64], prior: f64, guard: f64) -> Vec<usize> {
    let n = a.len();
    let mut best = vec![0.0; n + 1];
    let mut last = vec![0; n + 1];
    let mut scores = vec![0.0; n];
    let mut first = 0;
    for end in 1..=n {
        let (mut weight, mut flux) = (0.0, 0.0);
        let mut winner = f64::NEG_INFINITY;
        let mut index = 0;
        for i in (first..end).rev() {
            weight += a[i];
            flux += b[i];
            // Match PointMeasures.fitness, subtraction, then prefix addition.
            let score = flux * flux / (2.0 * weight) - prior + best[i];
            scores[i] = score;
            // Reverse scan with equality replaces a later tied winner.
            if score >= winner {
                winner = score;
                index = i;
            }
        }
        best[end] = winner;
        last[end] = index;
        // A block's exact score cannot decrease when split for free.
        // Only discard a prefix. Keeping extra starts is always safe.
        while first < index && scores[first] + prior + guard < winner {
            first += 1;
        }
    }
    last
}

fn backtrack(last: &[usize]) -> Vec<i64> {
    let n = last.len() - 1;
    let mut changes = Vec::new();
    let mut end = n;
    // Astropy 7.2.4 allocates only N slots. In the all-singleton case
    // it overwrites the first internal boundary with zero.
    while end != 0 && changes.len() < n - 1 {
        changes.push(end as i64);
        end = last[end];
    }
    changes.push(0);
    changes.reverse();
    changes
}

#[pyfunction]
pub fn bayesian_measures<'py>(
    py: Python<'py>,
    weights: PyReadonlyArray1<'py, f64>,
    weighted_flux: PyReadonlyArray1<'py, f64>,
    prior: f64,
) -> PyResult<Bound<'py, PyArray1<i64>>> {
    let a = crate::owned_f64(&weights)?;
    let b = crate::owned_f64(&weighted_flux)?;
    if a.is_empty()
        || a.len() > MAX
        || a.len() != b.len()
        || !(0.0..=1000.0).contains(&prior)
        || !crate::short_stack_mad::short_stack_fp_supported()
        || a.iter().any(|v| !(1e-30..=1e30).contains(v))
        || b.iter().any(|v| !(0.0..=1e40).contains(&v.abs()))
    {
        return Err(PyValueError::new_err("invalid point-measure inputs"));
    }
    let edges = py.detach(move || backtrack(&solve(&a, &b, prior, budget(&a, &b, prior))));
    Ok(edges.into_pyarray(py))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn compare_every_prefix_to_unpruned() {
        let mut seed = 12075578_u64;
        for trial in 0..128 {
            let mut next = || {
                seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1);
                (seed >> 32) as f64 / 4294967296.0
            };
            let a: Vec<_> = (0..256).map(|_| 0.1 + 10.0 * next()).collect();
            let b: Vec<_> = a
                .iter()
                .enumerate()
                .map(|(i, w)| {
                    let step = (i / (1 + trial % 50)) % 3;
                    (next() + step as f64 - 1.5) * w
                })
                .collect();
            let prior = 10.0 * next();
            let fast = solve(&a, &b, prior, budget(&a, &b, prior));
            assert_eq!(fast, solve(&a, &b, prior, f64::INFINITY));
        }
    }

    #[test]
    fn ties_and_full_change_buffer() {
        let a = [1.0; 8];
        let b = [0.0; 8];
        assert_eq!(solve(&a, &b, 0.0, 0.0), vec![0; 9]);
        assert_eq!(backtrack(&[0, 0, 1, 2, 3]), vec![0, 2, 3, 4]);
        assert_eq!(backtrack(&[0, 0, 1, 1, 3]), vec![0, 1, 3, 4]);
    }
}
