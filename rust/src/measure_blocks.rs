//! Gaussian point-measure Bayesian Blocks. The reverse scan preserves
//! NumPy's summation order (docs/benchmarks/development293/PROOF.md).
//! If it still scans long suffixes, try a certified forward solution.

mod functional;

use numpy::{IntoPyArray, PyArray1, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::{exceptions::PyValueError, prelude::*};

const MAX: usize = 2_000_000;

fn budget(a: &[f64], b: &[f64], prior: f64) -> f64 {
    let n = a.len() as f64;
    let energy: f64 = a.iter().zip(b).map(|(w, y)| y * y / w).sum();
    128.0 * f64::EPSILON * n * (1.0 + n * prior + energy)
}

fn solve<const ADAPT: bool>(a: &[f64], b: &[f64], prior: f64, guard: f64) -> Vec<usize> {
    let n = a.len();
    let mut best = vec![0.0; n + 1];
    let mut last = vec![0; n + 1];
    let mut scores = vec![0.0; n];
    let mut first = 0;
    let mut try_forward = ADAPT && n >= 1024 && prior > 0.0;
    for end in 1..=n {
        // A short active suffix is already cheap. Try the more expensive
        // per-start bounds at most once, with at least half the fit left.
        if try_forward && end - first >= 384 && end <= n / 2 {
            try_forward = false;
            if let Some(proposal) = functional::solve(a, b, prior) {
                return proposal.last;
            }
            // No state was shared with the attempt. Continue at this end.
        }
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

// Short, time-ordered Gaussian fits with one uncertainty per visit.
// Keep the GIL and reject before the first write. The guarded Python
// caller handles other layouts and unsorted or repeated times as usual.
#[pyfunction]
pub fn bayesian_visits<'py>(
    py: Python<'py>,
    times: &Bound<'py, PyArray1<f64>>,
    values: &Bound<'py, PyArray1<f64>>,
    errors: &Bound<'py, PyArray1<f64>>,
    prior: f64,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    let n = times.len();
    if !(2..=256).contains(&n)
        || !(0.0..=1000.0).contains(&prior)
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    let dst = values.data() as usize;
    let bytes = n * std::mem::size_of::<f64>();
    for arr in [times, errors, values] {
        if arr.len() != n
            || !arr.is_c_contiguous()
            || !arr.dtype().is(numpy::dtype::<f64>(py))
            || arr.data().align_offset(std::mem::align_of::<f64>()) != 0
        {
            return Ok(None);
        }
    }
    // Explicit address checks cover distinct ndarray owners exposing
    // overlapping memory. The two read-only inputs may share storage.
    if [times, errors]
        .iter()
        .any(|arr| dst.abs_diff(arr.data() as usize) < bytes)
    {
        return Ok(None);
    }
    let result = {
        let (Ok(t), Ok(s), Ok(mut x)) = (
            times.try_readonly(),
            errors.try_readonly(),
            values.try_readwrite(),
        ) else {
            return Ok(None);
        };
        let (t, s, x) = (t.as_slice()?, s.as_slice()?, x.as_slice_mut()?);
        if t.iter().any(|v| !(-1e100..=1e100).contains(v))
            || t.windows(2).any(|v| v[1] <= v[0])
            || x.iter().any(|v| !(-1e12..=1e12).contains(v))
            || s.iter().any(|v| !(1e-12..=1e12).contains(v))
        {
            return Ok(None);
        }
        let mut a = Vec::with_capacity(n);
        let mut b = Vec::with_capacity(n);
        for (value, error) in x.iter_mut().zip(s) {
            // Astropy 7.2.4 validates x with an observable in-place
            // addition. A negative zero becomes positive here.
            *value += 0.0;
            let variance = error * error;
            a.push(1.0 / variance);
            b.push(*value / variance);
        }
        let last = solve::<false>(&a, &b, prior, budget(&a, &b, prior));
        backtrack(&last)
            .into_iter()
            .map(|index| match index as usize {
                0 => t[0],
                i if i == n => t[n - 1],
                i => 0.5 * (t[i] + t[i - 1]),
            })
            .collect::<Vec<_>>()
    };
    // Astropy's advanced indexing produces a writable NumPy-owned array.
    Ok(Some(PyArray1::from_slice(py, &result)))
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
    let edges = py.detach(move || backtrack(&solve::<true>(&a, &b, prior, budget(&a, &b, prior))));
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
            let fast = solve::<false>(&a, &b, prior, budget(&a, &b, prior));
            assert_eq!(fast, solve::<false>(&a, &b, prior, f64::INFINITY));
        }
    }

    #[test]
    fn ties_and_full_change_buffer() {
        let a = [1.0; 8];
        let b = [0.0; 8];
        assert_eq!(solve::<false>(&a, &b, 0.0, 0.0), vec![0; 9]);
        assert_eq!(backtrack(&[0, 0, 1, 2, 3]), vec![0, 2, 3, 4]);
        assert_eq!(backtrack(&[0, 0, 1, 1, 3]), vec![0, 1, 3, 4]);
    }
}
