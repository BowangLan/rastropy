//! Ordered four-point extirpolation and packed Fourier normal equations.
//! NumPy still owns FFTs, LAPACK solves, dot products and normalization.
use numpy::{
    IntoPyArray, PyArray1, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2,
    PyUntypedArrayMethods,
};
use pyo3::{exceptions::PyValueError, prelude::*};

const MAX_BINS: usize = 1 << 20;
const MAX_TERMS: usize = 8;
const MAX_CELLS: usize = 1 << 22;
type Vector<'py> = Bound<'py, PyArray1<f64>>;

fn invalid() -> PyErr {
    PyValueError::new_err(
        "expected aligned contiguous native float64 Lomb-Scargle buffers and valid sizes",
    )
}

fn spread<const LANES: usize>(x: &[f64], values: &[f64], n: usize) -> Option<Vec<f64>> {
    let mut grid = vec![0.; n * LANES];
    let mut terms = Vec::with_capacity(x.len());
    for (&v, y) in x.iter().zip(values.chunks_exact(LANES)) {
        if !(0.0..n as f64).contains(&v)
            || (v != 0.0 && v < 1e-30)
            || y.iter().any(|e| !e.is_finite() || e.abs() > 1e100)
        {
            return None;
        }
        let k = v as usize;
        if k as f64 == v {
            for lane in 0..LANES {
                grid[k * LANES + lane] += y[lane];
            }
            continue;
        }
        let lo = k.saturating_sub(2).min(n - 4);
        let z = v - lo as f64;
        let product = ((z * (z - 1.0)) * (z - 2.0)) * (z - 3.0);
        let weights: [f64; LANES] = std::array::from_fn(|i| y[i] * product);
        terms.push((lo, v, weights));
    }
    // np.add.at applies all integer hits first, then one ordered pass per
    // descending stencil offset. Reordering duplicate hits changes low bits.
    for (offset, scale) in [(3, 6.0), (2, -2.0), (1, 2.0), (0, -6.0)] {
        for &(lo, v, y) in &terms {
            let index = lo + offset;
            let den = scale * (v - index as f64);
            if LANES == 1 {
                grid[index] += y[0] / den;
            } else {
                // NumPy complex division by a real denominator uses its
                // reciprocal, including the signed zero of the ratio.
                let inv = 1.0 / den;
                let zero = 0.0_f64.copysign(den);
                grid[2 * index] += (y[0] + y[1] * zero) * inv;
                grid[2 * index + 1] += (y[1] - y[0] * zero) * inv;
            }
        }
    }
    Some(grid)
}

#[pyfunction]
pub fn lomb_grid<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    y: PyReadonlyArray1<'py, f64>,
    bins: usize,
    complex: bool,
) -> PyResult<Option<Vector<'py>>> {
    if !(4..=1 << 23).contains(&bins)
        || !(1..=1 << 22).contains(&x.len())
        || y.len() != x.len() * if complex { 2 } else { 1 }
        || !x.is_c_contiguous()
        || !y.is_c_contiguous()
        || x.data() as usize % 8 != 0
        || y.data() as usize % 8 != 0
    {
        return Err(invalid());
    }
    let result = if complex {
        spread::<2>(x.as_slice()?, y.as_slice()?, bins)
    } else {
        spread::<1>(x.as_slice()?, y.as_slice()?, bins)
    };
    Ok(result.map(|g| g.into_pyarray(py)))
}

// Sums are stored by harmonic in rows C0,S1,C1,...,S2k,C2k,
// followed by the signal-weighted C0,S1,C1,...,Sk,Ck.
fn entry(a: usize, b: usize, row: impl Fn(usize) -> f64) -> f64 {
    let (m, n) = (a.div_ceil(2), b.div_ceil(2));
    let diff = m.abs_diff(n);
    let total = m + n;
    let sum = match (a % 2, b % 2) {
        (0, 0) => row(2 * diff) + row(2 * total),
        (1, 1) => row(2 * diff) - row(2 * total),
        _ => {
            let (sin, cos) = if a % 2 == 1 { (m, n) } else { (n, m) };
            let delta = if sin == cos {
                0.0
            } else if sin > cos {
                row(2 * diff - 1)
            } else {
                -row(2 * diff - 1)
            };
            delta + row(2 * total - 1)
        }
    };
    0.5 * sum
}

fn pack(
    sums: &[f64],
    bins: usize,
    terms: usize,
    bias: bool,
    start: usize,
    end: usize,
) -> (Vec<f64>, Vec<f64>) {
    let first = usize::from(!bias);
    let width = 2 * terms + 1 - first;
    let mut matrices = vec![0.; (end - start) * width * width];
    let mut rhs = Vec::with_capacity((end - start) * width);
    for (i, matrix) in (start..end).zip(matrices.chunks_exact_mut(width * width)) {
        let row = |r: usize| sums[r * bins + i];
        for j in 0..width {
            rhs.push(row(4 * terms + 1 + first + j));
            for k in 0..=j {
                let value = entry(j + first, k + first, row);
                matrix[j * width + k] = value;
                matrix[k * width + j] = value;
            }
        }
    }
    (matrices, rhs)
}

#[pyfunction]
pub fn lomb_systems<'py>(
    py: Python<'py>,
    sums: PyReadonlyArray2<'py, f64>,
    terms: usize,
    bias: bool,
    start: usize,
    end: usize,
) -> PyResult<(Vector<'py>, Vector<'py>)> {
    let bins = sums.shape()[1];
    if !(1..=MAX_TERMS).contains(&terms)
        || !(1..=MAX_BINS).contains(&bins)
        || sums.shape()[0] != 6 * terms + 2
        || start >= end
        || end > bins
        || (end - start) * (2 * terms + 1).pow(2) > MAX_CELLS
        || !sums.is_c_contiguous()
        || sums.data() as usize % 8 != 0
    {
        return Err(invalid());
    }
    let (a, b) = pack(sums.as_slice()?, bins, terms, bias, start, end);
    Ok((a.into_pyarray(py), b.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn repeated_grid_hits_and_edges() {
        let x = [0.0, 3.0, 1.0, 1.5, 1.5, 0.0];
        let y = [1.0, 3.0, 4.0, 5.0, 11.0, 7.0];
        assert_eq!(spread::<1>(&x, &y, 4).unwrap(), [7., 13., 9., 2.]);
        for x in [-1.0, f64::NAN, 4.0, 1e-60] {
            assert!(spread::<1>(&[x], &[1.], 4).is_none());
        }
    }

    #[test]
    fn design_products_against_direct_trigonometry() {
        for angle in [-3.1, -0.8, 0., 0.01, 0.81, 3.0] {
            let mode = |index: usize| {
                let phase = index.div_ceil(2) as f64 * angle;
                if index % 2 == 0 {
                    phase.cos()
                } else {
                    phase.sin()
                }
            };
            for a in 0..=16 {
                for b in 0..=16 {
                    let value = entry(a, b, mode);
                    assert!((value - mode(a) * mode(b)).abs() < 6e-15);
                    assert_eq!(value.to_bits(), entry(b, a, mode).to_bits());
                }
            }
        }
    }

    #[test]
    fn batch_boundaries_and_right_hand_sides() {
        for k in 1..=8 {
            let data: Vec<f64> = (0..(6 * k + 2) * 7).map(|i| i as f64).collect();
            for bias in [true, false] {
                let all = pack(&data, 7, k, bias, 0, 7);
                let first = pack(&data, 7, k, bias, 0, 3);
                let last = pack(&data, 7, k, bias, 3, 7);
                assert_eq!(all.0, [first.0, last.0].concat());
                assert_eq!(all.1, [first.1, last.1].concat());
                assert_eq!(all.1[0], data[(4 * k + 1 + usize::from(!bias)) * 7]);
            }
        }
    }
}
