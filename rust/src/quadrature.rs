//! First 21-point Gauss-Kronrod panel for nonnegative integrands.
//! Rule data and algorithm adapted from SciPy 1.17.1 scipy/integrate/__quadpack.c.
//! Copyright (C) 2024 SciPy developers, BSD-3-Clause.
//! See src/rastropy/THIRD_PARTY_NOTICES.txt for license and disclaimer.

use numpy::{
    IntoPyArray, PyArray1, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2,
    PyUntypedArrayMethods,
};
use pyo3::prelude::*;

pub(crate) const NODES: [f64; 11] = [
    0.9956571630258081,
    0.9739065285171717,
    0.9301574913557082,
    0.8650633666889845,
    0.7808177265864169,
    0.6794095682990244,
    0.5627571346686047,
    0.4333953941292472,
    0.2943928627014602,
    0.14887433898163122,
    0.0,
];
const GAUSS: [f64; 5] = [
    0.06667134430868814,
    0.1494513491505806,
    0.21908636251598204,
    0.26926671930999635,
    0.29552422471475287,
];
const KRONROD: [f64; 11] = [
    0.011694638867371874,
    0.032558162307964725,
    0.054755896574351995,
    0.07503967481091996,
    0.0931254545836976,
    0.10938715880229764,
    0.12349197626206584,
    0.13470921731147334,
    0.14277593857706009,
    0.14773910490133849,
    0.1494455540029169,
];

pub(crate) fn positive_panel(
    half: f64,
    mid: f64,
    evaluate: impl Fn(usize) -> (f64, f64),
) -> (f64, f64, f64) {
    let mut pairs = [(0.0, 0.0); 10];
    let mut low = 0.0;
    let mut high = KRONROD[10] * mid;
    // Accumulate the embedded Gaussian rule first, then the extra
    // nodes. Keep both sums in the reference order without contraction.
    for i in [1, 3, 5, 7, 9, 0, 2, 4, 6, 8] {
        let (left, right) = evaluate(i);
        pairs[i] = (left, right);
        let total = left + right;
        high += KRONROD[i] * total;
        if i % 2 == 1 {
            low += GAUSS[i / 2] * total;
        }
    }
    let mean = high * 0.5;
    let mut spread = KRONROD[10] * (mid - mean).abs();
    for (w, (l, r)) in KRONROD.iter().zip(pairs) {
        spread += w * ((l - mean).abs() + (r - mean).abs());
    }
    spread *= half;
    let area = high * half;
    // For a nonnegative integrand, resabs == area on our admitted domain.
    let mut error = ((high - low) * half).abs();
    if spread != 0.0 && error != 0.0 {
        error = spread * (200.0 * error / spread).powf(1.5).min(1.0);
    }
    error = error.max((50.0 * f64::EPSILON) * area);
    (area, error, spread)
}

const K: usize = 21;
const SQUARE: usize = K * K;

/// Unit-width bins with integer or half-integer centers. Store the
/// midpoint followed by symmetric pairs in table order.
#[pyfunction]
pub fn gaussian_nodes<'py>(
    py: Python<'py>,
    centers: PyReadonlyArray1<'py, f64>,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    if !centers.is_c_contiguous()
        || centers.data().align_offset(8) != 0
        || !(1..=65536).contains(&centers.len())
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    let mut out = Vec::with_capacity(centers.len() * K);
    for &mid in centers.as_slice()? {
        if mid.abs() > 1e7 || (2.0 * mid).fract() != 0.0 {
            return Ok(None);
        }
        out.push(mid);
        for x in &NODES[..10] {
            let dx = 0.5 * x;
            out.extend([mid - dx, mid + dx]);
        }
    }
    Ok(Some(out.into_pyarray(py)))
}

fn unit_bin(v: &[f64]) -> Option<f64> {
    debug_assert_eq!(v.len(), K);
    let (area, error, spread) = positive_panel(0.5, v[0], |i| (v[1 + 2 * i], v[2 + 2 * i]));
    // QAGSE requires error <= tolerance and error != resasc. Stay away
    // from both boundaries. Abandon the whole image on any uncertain bin.
    (error < 0.5 * 1.49e-8 * area.max(1.0) && error < 0.5 * spread).then_some(area)
}

fn integrate(values: &[f64]) -> Option<f64> {
    // Keep the error floor active, all accumulations finite, and the
    // absolute-mass sum identical to the ordinary Kronrod sum.
    if !values.iter().all(|x| (1e-240..=1e100).contains(x)) {
        return None;
    }
    if values.len() == K {
        return unit_bin(values);
    }
    // scipy.integrate.dblquad integrates y for each x before reducing x.
    let mut inner = [0.0; K];
    for (area, samples) in inner.iter_mut().zip(values.chunks_exact(K)) {
        *area = unit_bin(samples)?;
    }
    unit_bin(&inner)
}

#[pyfunction]
pub fn gaussian_integrals<'py>(
    py: Python<'py>,
    samples: PyReadonlyArray2<'py, f64>,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    let width = samples.shape()[1];
    if !samples.is_c_contiguous()
        || samples.data().align_offset(8) != 0
        || !matches!(width, K | SQUARE)
        || !(1..=65536).contains(&samples.shape()[0])
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    let values: Option<Vec<f64>> = samples
        .as_slice()?
        .chunks_exact(width)
        .map(integrate)
        .collect();
    Ok(values.map(|v| v.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accepted_and_adaptive_panels() {
        let mut v = [1.0; K];
        for (i, &x) in NODES[..10].iter().enumerate() {
            v[1 + 2 * i] = 1.0 - x;
            v[2 + 2 * i] = 1.0 + x;
        }
        assert_eq!(integrate(&v), Some(1.0));
        v[0] = 1e4;
        assert!(integrate(&v).is_none());
        for value in [0.0, -1.0, 1e-241, 1e101, f64::INFINITY, f64::NAN] {
            v[0] = value;
            assert!(integrate(&v).is_none());
        }
    }
}
