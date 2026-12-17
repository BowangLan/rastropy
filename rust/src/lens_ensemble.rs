//! Independent, ordered flat-cosmology proposals. No Python callbacks or
//! random draws occur here. Unavailable workers decline the entire batch.
use crate::lensing_kde::{ordered_sum, valid_samples};
use numpy::{
    IntoPyArray, PyArray1, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2,
    PyUntypedArrayMethods,
};
use pyo3::{exceptions::PyValueError, prelude::*};

#[cfg(all(target_arch = "x86_64", target_os = "linux", target_env = "gnu"))]
mod exp_table;
#[cfg(all(target_arch = "x86_64", target_os = "linux", target_env = "gnu"))]
mod lanes;

const MAX_PROPOSALS: usize = 1024;
const MAX_LENSES: usize = 32;
pub(crate) const MAX_WORKERS: usize = 8;
type Output<'py> = PyResult<Option<Bound<'py, PyArray1<f64>>>>;

/// One bounded pool per Python scope, separate from any application pool.
/// The calling thread handles chunk zero even in parallel mode.
#[pyclass(frozen, module = "rastropy._native")]
pub struct LensWorkers {
    count: usize,
    #[pyo3(get)]
    density_lanes: usize,
    pid: u32,
    pool: Option<rayon_core::ThreadPool>,
}

#[pymethods]
impl LensWorkers {
    #[new]
    fn new(count: usize) -> PyResult<Self> {
        if !(1..=MAX_WORKERS).contains(&count) {
            return Err(PyValueError::new_err("workers must be in 1..=8"));
        }
        let pool = if count == 1 {
            None
        } else {
            Some(
                rayon_core::ThreadPoolBuilder::new()
                    .num_threads(count - 1)
                    .build()
                    .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))?,
            )
        };
        #[cfg(not(all(target_arch = "x86_64", target_os = "linux", target_env = "gnu")))]
        let density_lanes = 1;
        #[cfg(all(target_arch = "x86_64", target_os = "linux", target_env = "gnu"))]
        let density_lanes = lanes::select();
        Ok(Self {
            count,
            density_lanes,
            pid: std::process::id(),
            pool,
        })
    }
}

// Disjoint rows go to different workers. A row never gets split across
// threads, so every integral, prefix sum and density keeps its own order.
fn map_rows(
    n: usize,
    width: usize,
    workers: &LensWorkers,
    fill: impl Fn(usize, &mut [f64]) -> Option<()> + Sync,
) -> Option<Vec<f64>> {
    map_chunks(n, width, workers, |start, chunk| {
        for (j, row) in chunk.chunks_exact_mut(width).enumerate() {
            fill(start + j, row)?;
        }
        Some(())
    })
}

fn map_chunks(
    n: usize,
    width: usize,
    workers: &LensWorkers,
    fill: impl Fn(usize, &mut [f64]) -> Option<()> + Sync,
) -> Option<Vec<f64>> {
    if !(1..=MAX_PROPOSALS).contains(&n) || workers.pid != std::process::id() {
        return None;
    }
    let mut out = vec![0.; width * n];
    let rows = n.div_ceil(workers.count);
    let run = |i: usize, chunk: &mut [f64]| {
        if !crate::short_stack_mad::short_stack_fp_supported() {
            return None;
        }
        fill(i * rows, chunk)
    };
    if n <= rows {
        run(0, &mut out)?;
    } else {
        let mut completed = [false; MAX_WORKERS];
        let chunks = n.div_ceil(rows);
        workers.pool.as_ref()?.in_place_scope(|scope| {
            let mut parts = out.chunks_mut(rows * width).zip(completed.iter_mut());
            let (first, done) = parts.next().expect("positive proposal count");
            for (j, (chunk, ok)) in parts.enumerate() {
                scope.spawn(move |_| *ok = run(j + 1, chunk).is_some());
            }
            *done = run(0, first).is_some();
        });
        if !completed[..chunks].iter().all(|&ok| ok) {
            return None;
        }
    }
    Some(out)
}

/// Return, in proposal order, the complete distance grid followed by
/// (delay, deflector, source luminosity, pivot luminosity) for every lens.
#[pyfunction]
pub fn ensemble_grids<'py>(
    py: Python<'py>,
    knots: PyReadonlyArray1<'py, f64>,
    params: PyReadonlyArray2<'py, f64>,
    lenses: PyReadonlyArray2<'py, f64>,
    workers: &LensWorkers,
) -> Output<'py> {
    let n = params.shape()[0];
    let m = lenses.shape()[0];
    if !(17..=4096).contains(&knots.len())
        || !(1..=MAX_PROPOSALS).contains(&n)
        || !(1..=MAX_LENSES).contains(&m)
        || params.shape()[1] != 2
        || lenses.shape()[1] != 3
        || !knots.is_c_contiguous()
        || !params.is_c_contiguous()
        || !lenses.is_c_contiguous()
    {
        return Ok(None);
    }
    let x = crate::owned_f64(&knots)?;
    let proposals = crate::owned_f64(&params)?;
    let zs = crate::owned_f64(&lenses)?;
    if !zs
        .chunks_exact(3)
        .all(|z| z[0] > 0. && z[1] > z[0] && z[2] > 0.)
    {
        return Ok(None);
    }
    let Some(plan) = crate::flat_distance::LensGrid::new(&x, &proposals) else {
        return Ok(None);
    };
    let result = map_rows(n, x.len() + m * 4, workers, |i, row| {
        let (grid, predictions) = row.split_at_mut(x.len());
        plan.fill(proposals[2 * i], proposals[2 * i + 1], grid)?;
        for (z, p) in zs.chunks_exact(3).zip(predictions.chunks_exact_mut(4)) {
            let (delay, d, lum, pivot) =
                crate::distance_scales::predict(&x, grid, z[0], z[1], z[2])?;
            p.copy_from_slice(&[delay, d, lum, pivot]);
        }
        Some(())
    });
    Ok(result.map(|v| v.into_pyarray(py)))
}

/// Queries have each been whitened with SciPy's single-column solve.
/// Borrow immutable inputs while retaining the GIL through the last join.
#[pyfunction]
pub fn ensemble_density<'py>(
    py: Python<'py>,
    points: PyReadonlyArray2<'py, f64>,
    weights: PyReadonlyArray1<'py, f64>,
    queries: PyReadonlyArray2<'py, f64>,
    diag: [f64; 2],
    workers: &LensWorkers,
) -> Output<'py> {
    let n = queries.shape()[0];
    if !(1..=MAX_PROPOSALS).contains(&n)
        || queries.shape()[1] != 2
        || !(128..=(1 << 22)).contains(&weights.len())
        || n * weights.len() > 1 << 28
        || points.shape() != [weights.len(), 2]
        || !points.is_c_contiguous()
        || !weights.is_c_contiguous()
        || !queries.is_c_contiguous()
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    if [points.data(), weights.data(), queries.data()]
        .iter()
        .any(|p| p.align_offset(std::mem::align_of::<f64>()) != 0)
    {
        return Err(PyValueError::new_err("native arrays must be aligned"));
    }
    let p = points.as_slice()?;
    let w = weights.as_slice()?;
    let q = queries.as_slice()?;
    if !valid_samples(p, w, diag) || !q.iter().all(|v| v.abs() <= 1e60) {
        return Ok(None);
    }
    let result = map_chunks(n, 1, workers, |start, chunk| {
        let queries = &q[2 * start..2 * (start + chunk.len())];
        #[cfg(all(target_arch = "x86_64", target_os = "linux", target_env = "gnu"))]
        if workers.density_lanes > 1 && chunk.len() >= 3 {
            return lanes::density(workers.density_lanes, p, w, queries, diag, chunk);
        }
        for (xy, v) in queries.chunks_exact(2).zip(chunk) {
            *v = ordered_sum::<true>(p, w, [xy[0], xy[1]], diag)?;
        }
        Some(())
    });
    Ok(result.map(|v| v.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn worker_boundaries_and_rejection() {
        if !crate::short_stack_mad::short_stack_fp_supported() {
            return;
        }
        for count in 1..=8 {
            let w = &LensWorkers::new(count).unwrap();
            for n in [1, 3, 17, 50, 101, 1024] {
                let out = map_rows(n, 3, w, |i, row| {
                    row.fill(i as f64);
                    Some(())
                })
                .unwrap();
                assert!(out.iter().enumerate().all(|(i, &v)| v == (i / 3) as f64));
                assert!(map_rows(n, 1, w, |i, _| (i != n - 1).then_some(())).is_none());
            }
        }
        let one = LensWorkers::new(1).unwrap();
        for n in [0, 1025] {
            assert!(map_rows(n, 3, &one, |_, _| Some(())).is_none());
        }
    }
}
