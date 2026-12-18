//! Ordered square blocks for Gammapy's Covariance. Mutate only after all
//! indices, array layouts and the *entire* numeric comparison have passed.
use numpy::{PyArray2, PyArrayMethods, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const LIMIT: usize = 1024;

fn square(a: &Bound<'_, PyArray2<f64>>) -> PyResult<Option<usize>> {
    if a.data().align_offset(std::mem::align_of::<f64>()) != 0 {
        return Err(PyValueError::new_err("matrices must be aligned"));
    }
    let n = a.shape()[0];
    Ok(((1..=LIMIT).contains(&n) && n == a.shape()[1] && a.is_c_contiguous()).then_some(n))
}

fn indices_valid(idx: &[usize], n: usize) -> bool {
    if idx.is_empty() || idx.len() > n {
        return false;
    }
    let mut seen = [false; LIMIT];
    for &i in idx {
        if i >= n || seen[i] {
            return false;
        }
        seen[i] = true;
    }
    true
}

#[pyfunction]
pub fn covariance_extract<'py>(
    py: Python<'py>,
    parent: PyReadonlyArray2<'py, f64>,
    idx: Vec<usize>,
) -> PyResult<Option<Bound<'py, PyArray2<f64>>>> {
    let Some(n) = square(&parent)? else {
        return Ok(None);
    };
    if !indices_valid(&idx, n) {
        return Ok(None);
    }
    let from = parent.as_slice()?;
    let size = idx.len();
    let out = PyArray2::<f64>::zeros(py, [size, size], false);
    {
        let mut write = out.try_readwrite()?;
        let to = write.as_slice_mut()?;
        for (r, &i) in idx.iter().enumerate() {
            for (c, &j) in idx.iter().enumerate() {
                to[r * size + c] = from[i * n + j];
            }
        }
    }
    Ok(Some(out))
}

fn replace(parent: &mut [f64], block: &[f64], idx: &[usize], n: usize) -> bool {
    let size = idx.len();
    let mut close = true;
    for (r, &i) in idx.iter().enumerate() {
        for (c, &j) in idx.iter().enumerate() {
            let old = parent[i * n + j];
            let new = block[r * size + c];
            // Inspect bits before doing arithmetic, including for signaling NaNs.
            if !crate::uncertainty::admissible::<false>(&[old, new], 450) {
                return false;
            }
            // Default NumPy allclose(old, new) is asymmetric.
            close &= (old - new).abs() <= 1e-8 + 1e-5 * new.abs();
        }
    }
    if !close {
        for &i in idx {
            parent[i * n..(i + 1) * n].fill(0.);
        }
        for row in parent.chunks_exact_mut(n) {
            for &j in idx {
                row[j] = 0.;
            }
        }
    }
    // A close block is still replaced. All of its correlations survive.
    for (r, &i) in idx.iter().enumerate() {
        for (c, &j) in idx.iter().enumerate() {
            parent[i * n + j] = block[r * size + c];
        }
    }
    true
}

#[pyfunction]
pub fn covariance_update(
    parent: &Bound<'_, PyArray2<f64>>,
    block: PyReadonlyArray2<'_, f64>,
    idx: Vec<usize>,
) -> PyResult<bool> {
    let (Some(n), Some(k)) = (square(parent)?, square(&block)?) else {
        return Ok(false);
    };
    if !crate::short_stack_mad::short_stack_fp_supported()
        || idx.len() != k
        || !indices_valid(&idx, n)
    {
        return Ok(false);
    }
    // Separate base objects can still alias an external allocation.
    let a = parent.data() as usize;
    let b = block.data() as usize;
    if a < b.saturating_add(k * k * 8) && b < a.saturating_add(n * n * 8) {
        return Ok(false);
    }
    let Ok(mut dest) = parent.try_readwrite() else {
        return Ok(false);
    };
    Ok(replace(dest.as_slice_mut()?, block.as_slice()?, &idx, n))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ordered_block_clears_both_directions_only_on_change() {
        let mut x = [1., 2., 3., 4., 5., 6., 7., 8., 9.];
        let near = [9.000001, 7., 3., 1.];
        assert!(replace(&mut x, &near, &[2, 0], 3));
        assert_eq!(x, [1., 2., 3., 4., 5., 6., 7., 8., near[0]]);
        assert!(replace(&mut x, &[3., 2., 1., -0.], &[2, 0], 3));
        assert_eq!(x, [-0., 0., 1., 0., 5., 0., 2., 0., 3.]);
        assert_eq!(x[0].to_bits(), (-0.0f64).to_bits());
    }

    #[test]
    fn late_failure_leaves_the_whole_parent_untouched() {
        let mut x = [1.; 9];
        for bad in [f64::NAN, f64::INFINITY, f64::MAX, f64::from_bits(1)] {
            assert!(!replace(&mut x, &[9., 2., 3., bad], &[2, 0], 3));
            assert_eq!(x, [1.; 9]);
        }
        assert!(!indices_valid(&[0, 0], 3));
        assert!(!indices_valid(&[3], 3));
        assert!(indices_valid(&[1023, 0], 1024));
    }
}
