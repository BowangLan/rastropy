//! Private PyO3 adapter; no public package hook is installed by importing this.
use crate::cosmology_realization_math::{supported_key, Model, Polynomial, MIN_SIZE, SAMPLES};
use crate::cosmology_realization_simd::{self, Counts};
use numpy::{IntoPyArray, PyArray1, PyReadonlyArray1};
use pyo3::{exceptions::PyValueError, prelude::*, types::PyDict};

fn owned(array: &PyReadonlyArray1<'_, f64>) -> PyResult<Vec<f64>> {
    use numpy::PyArrayMethods;
    if array.data().align_offset(std::mem::align_of::<f64>()) != 0 {
        return Err(PyValueError::new_err("native arrays must be aligned"));
    }
    Ok(array.as_slice()?.to_vec())
}

fn model_valid(model: &Model) -> bool {
    model.om0.is_finite()
        && (0.1..=1.0).contains(&model.om0)
        && model.ode0.is_finite()
        && (0.0..=1.0).contains(&model.ode0)
        && model.ogamma0.is_finite()
        && (0.0..=0.1).contains(&model.ogamma0)
        && model.neff_per_nu.is_finite()
        && (0.0..=6.0).contains(&model.neff_per_nu)
        && model.n_massless_nu <= 6
        && model.nu_y.len() <= 6
        && model
            .nu_y
            .iter()
            .all(|v| v.is_finite() && (0.0..=1e6).contains(v))
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn flcdm_realization_integrals<'py>(
    py: Python<'py>,
    left: PyReadonlyArray1<'py, f64>,
    right: PyReadonlyArray1<'py, f64>,
    om0: f64,
    ode0: f64,
    ogamma0: f64,
    neff_per_nu: f64,
    n_massless_nu: usize,
    nu_y: PyReadonlyArray1<'py, f64>,
    nodes: PyReadonlyArray1<'py, f64>,
    weights: PyReadonlyArray1<'py, f64>,
    lookback: bool,
    physics_key: Vec<f64>,
    allow_chebyshev: bool,
) -> PyResult<(Bound<'py, PyArray1<f64>>, Bound<'py, PyDict>)> {
    let left = owned(&left)?;
    let right = owned(&right)?;
    let nodes = owned(&nodes)?;
    let weights = owned(&weights)?;
    let model = Model {
        om0,
        ode0,
        ogamma0,
        neff_per_nu,
        n_massless_nu,
        nu_y: owned(&nu_y)?,
    };
    if left.len() != right.len()
        || nodes.len() != weights.len()
        || nodes.is_empty()
        || nodes.len() > 128
    {
        return Err(PyValueError::new_err("incompatible quadrature arrays"));
    }
    if !model_valid(&model)
        || left
            .iter()
            .chain(&right)
            .any(|z| !z.is_finite() || !(0.0..=4.0).contains(z))
        || nodes
            .iter()
            .any(|v| !v.is_finite() || !(-1.0..=1.0).contains(v))
        || weights
            .iter()
            .any(|v| !v.is_finite() || *v <= 0.0 || *v > 3.0)
    {
        return Err(PyValueError::new_err(
            "outside native FlatLambdaCDM quadrature domain",
        ));
    }
    let key_ok = supported_key(&physics_key, om0);
    let eligible = allow_chebyshev && key_ok && left.len() >= MIN_SIZE && nodes.len() == 48;
    let (values, counters, setup_failed, simd_detection_attempted) = py.detach(move || {
        let polynomial = if eligible {
            Polynomial::fit(|z| model.integrand(z, lookback))
        } else {
            None
        };
        let setup_failed = eligible && polynomial.is_none();
        if let Some(p) = &polynomial {
            let (values, counters) = cosmology_realization_simd::rows(
                p, &model, &left, &right, &nodes, &weights, lookback, true,
            );
            return (values, counters, setup_failed, true);
        }
        let mut values = Vec::with_capacity(left.len());
        let mut counters = Counts {
            rows: left.len(),
            ..Counts::default()
        };
        for (&a, &b) in left.iter().zip(&right) {
            let value = if a == b {
                counters.equal_rows += 1;
                0.0
            } else {
                counters.quadrature_rows += 1;
                model.quadrature(a, b, &nodes, &weights, lookback)
            };
            values.push(value);
        }
        (values, counters, setup_failed, false)
    });
    let counts = PyDict::new(py);
    counts.set_item("rows", counters.rows)?;
    counts.set_item("supported_physics_key", key_ok)?;
    counts.set_item("setup_attempts", usize::from(eligible))?;
    counts.set_item(
        "setup_integrand_samples",
        if eligible { SAMPLES } else { 0 },
    )?;
    counts.set_item(
        "transform_terms",
        if eligible { SAMPLES * SAMPLES } else { 0 },
    )?;
    counts.set_item("setup_failed", setup_failed)?;
    counts.set_item("chebyshev_rows", counters.chebyshev_rows)?;
    counts.set_item("quadrature_rows", counters.quadrature_rows)?;
    counts.set_item("equal_rows", counters.equal_rows)?;
    counts.set_item("tiny_interval_rows", counters.tiny_rows)?;
    counts.set_item(
        "nonfinite_or_wrong_sign_rows",
        counters.invalid_candidate_rows,
    )?;
    counts.set_item("zero_anchor_setups", counters.zero_anchor_setups)?;
    counts.set_item("simd_detection_attempted", simd_detection_attempted)?;
    counts.set_item("avx2_detected", counters.avx2_detected)?;
    counts.set_item("simd_vector_blocks", counters.vector_blocks)?;
    counts.set_item("simd_candidate_rows", counters.vector_candidate_rows)?;
    counts.set_item("scalar_candidate_rows", counters.scalar_candidate_rows)?;
    Ok((values.into_pyarray(py), counts))
}
