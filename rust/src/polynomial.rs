//! Single-pass Jacobians for the unbounded parameter axis of 1D
//! polynomial fits. Match the individual binary64 operations in Astropy.
//! Weights must never feed back into a subsequent recurrence step.
use numpy::{PyArray2, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const MAX_ENTRIES: usize = 1 << 25;
const CHEBYSHEV: u8 = 0;
const POLYNOMIAL: u8 = 1;
const LEGENDRE: u8 = 2;
const HERMITE: u8 = 3;

fn validate<'a>(a: &'a PyReadonlyArray1<'_, f64>) -> PyResult<&'a [f64]> {
    if !a.is_c_contiguous() || a.data().align_offset(std::mem::align_of::<f64>()) != 0 {
        return Err(PyValueError::new_err("expected aligned contiguous doubles"));
    }
    Ok(a.as_slice()?)
}

fn bounded(xs: &[f64]) -> bool {
    // Integer comparison also rejects signaling NaNs and flushed subnormals.
    xs.iter().all(|v| {
        let magnitude = v.to_bits() & (u64::MAX >> 1);
        magnitude == 0 || (1e-16_f64.to_bits()..=1e6_f64.to_bits()).contains(&magnitude)
    })
}

#[inline]
fn term<const KIND: u8>(j: usize, x: f64, older: f64, last: f64) -> f64 {
    let k = j as f64;
    match KIND {
        CHEBYSHEV => last * (2.0 * x) - older,
        POLYNOMIAL => last * x,
        LEGENDRE => (last * x * (2.0 * k - 1.0) - older * (k - 1.0)) / k,
        HERMITE => (2.0 * x) * last - (2.0 * (k - 1.0)) * older,
        _ => unreachable!(),
    }
}

fn write<const KIND: u8>(xs: &[f64], weights: Option<&[f64]>, cols: usize, out: &mut [f64]) {
    if let Some(w) = weights {
        // Astropy's vector-weight branch produces a view of a C-order
        // (coefficients, samples) array. Fill its owner before transposing.
        for (i, (&x, &weight)) in xs.iter().zip(w).enumerate() {
            let mut prev = 1.0;
            let mut cur = if KIND == HERMITE { 2.0 * x } else { x };
            out[i] = weight;
            out[i + xs.len()] = weight * cur;
            for j in 2..cols {
                (prev, cur) = (cur, term::<KIND>(j, x, prev, cur));
                out[i + j * xs.len()] = weight * cur;
            }
        }
    } else if KIND == CHEBYSHEV && cols == 4 {
        // Cubic continuum fits are the default in Specutils.
        for (&x, row) in xs.iter().zip(out.chunks_exact_mut(4)) {
            let second = term::<KIND>(2, x, 1.0, x);
            row.copy_from_slice(&[1.0, x, second, term::<KIND>(3, x, x, second)]);
        }
    } else {
        for (&x, row) in xs.iter().zip(out.chunks_exact_mut(cols)) {
            row[0] = 1.0;
            row[1] = if KIND == HERMITE { 2.0 * x } else { x };
            for j in 2..cols {
                row[j] = term::<KIND>(j, x, row[j - 2], row[j - 1]);
            }
        }
    }
}

#[pyfunction(signature = (x, kind, degree, weights=None))]
pub fn polynomial_jacobian<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    kind: u8,
    degree: usize,
    weights: Option<PyReadonlyArray1<'py, f64>>,
) -> PyResult<Option<Bound<'py, PyArray2<f64>>>> {
    if kind > HERMITE
        || !(1..=16).contains(&degree)
        || x.is_empty()
        || x.len() > MAX_ENTRIES / (degree + 1)
    {
        return Err(PyValueError::new_err("unsupported polynomial Jacobian"));
    }
    let xs = validate(&x)?;
    let ws = weights.as_ref().map(validate).transpose()?;
    if ws.is_some_and(|w| w.len() != xs.len()) {
        return Err(PyValueError::new_err("inconsistent weight length"));
    }
    if !bounded(xs) || ws.is_some_and(|w| !bounded(w)) {
        return Ok(None);
    }
    let cols = degree + 1;
    let shape = if ws.is_some() {
        [cols, xs.len()]
    } else {
        [xs.len(), cols]
    };
    let output = PyArray2::<f64>::zeros(py, shape, false);
    {
        let mut buffer = output.readwrite();
        let dst = buffer.as_slice_mut()?;
        match kind {
            CHEBYSHEV => write::<CHEBYSHEV>(xs, ws, cols, dst),
            POLYNOMIAL => write::<POLYNOMIAL>(xs, ws, cols, dst),
            LEGENDRE => write::<LEGENDRE>(xs, ws, cols, dst),
            HERMITE => write::<HERMITE>(xs, ws, cols, dst),
            _ => unreachable!(),
        }
    }
    Ok(Some(output))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bounds_in_bits() {
        assert!(bounded(&[-1e6, -1e-16, -0.0, 0.0, 1e-16, 1e6]));
        for bits in [
            1,
            1e-16_f64.to_bits() - 1,
            1e6_f64.to_bits() + 1,
            f64::INFINITY.to_bits(),
            f64::INFINITY.to_bits() + 1,
        ] {
            for sign in [0, 1 << 63] {
                assert!(!bounded(&[f64::from_bits(bits | sign)]));
            }
        }
    }

    #[test]
    fn cubic_at_two() {
        for (run, expected) in [
            (
                write::<CHEBYSHEV> as fn(&[f64], Option<&[f64]>, usize, &mut [f64]),
                [1., 2., 7., 26.],
            ),
            (write::<POLYNOMIAL>, [1., 2., 4., 8.]),
            (write::<LEGENDRE>, [1., 2., 5.5, 17.]),
            (write::<HERMITE>, [1., 4., 14., 40.]),
        ] {
            let mut y = [0.; 4];
            run(&[2.], None, 4, &mut y);
            assert_eq!(y, expected);
            let mut z = [0.; 8];
            run(&[2., 2.], Some(&[-3., 0.]), 4, &mut z);
            for (i, v) in expected.iter().enumerate() {
                assert_eq!(z[i * 2], -3. * v);
                assert_eq!(z[i * 2 + 1], 0.);
            }
        }
    }
}
