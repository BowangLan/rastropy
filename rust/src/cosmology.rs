//! Flat Lambda-CDM quadrature using the same neutrino density fit as Astropy.
//! No fast-math, physical-model substitution, interpolation or result cache.
use numpy::{IntoPyArray, PyArray1, PyReadonlyArray1};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

// Exact constants from Astropy 7.2's FLRW implementation. In particular, the
// rounded inverse exponent is intentionally not recomputed as 1.0 / 1.83.
const FERMI_DIRAC: f64 = 0.22710731766;
const KOMATSU_K: f64 = 0.3173;
const KOMATSU_P: f64 = 1.83;
const KOMATSU_INVP: f64 = 0.54644808743;

struct Model {
    om0: f64,
    ode0: f64,
    ogamma0: f64,
    neff_per_nu: f64,
    n_massless_nu: usize,
    nu_y: Vec<f64>,
}

impl Model {
    fn inv_e(&self, zp1: f64) -> f64 {
        let relative = if self.neff_per_nu == 0.0 {
            0.0
        } else {
            let mut density = self.n_massless_nu as f64;
            for y in &self.nu_y {
                density += (1.0 + (KOMATSU_K * y / zp1).powf(KOMATSU_P)).powf(KOMATSU_INVP);
            }
            FERMI_DIRAC * self.neff_per_nu * density
        };
        let radiation = self.ogamma0 * (1.0 + relative);
        1.0 / (zp1 * zp1 * zp1 * (radiation * zp1 + self.om0) + self.ode0).sqrt()
    }

    fn interval(
        &self,
        left: f64,
        right: f64,
        nodes: &[f64],
        weights: &[f64],
        lookback: bool,
    ) -> f64 {
        let half = ((right - left) / (1.0 + left)).ln_1p() / 2.0;
        let start = left.ln_1p();
        let mut sum = 0.0;
        for (&node, &weight) in nodes.iter().zip(weights) {
            let zp1 = (start + half * (node + 1.0)).exp();
            let mut value = self.inv_e(zp1);
            if !lookback {
                value *= zp1;
            }
            sum += weight * value;
        }
        half * sum
    }
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn flcdm_integrals<'py>(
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
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let left = crate::owned_f64(&left)?;
    let right = crate::owned_f64(&right)?;
    let nodes = crate::owned_f64(&nodes)?;
    let weights = crate::owned_f64(&weights)?;
    let nu_y = crate::owned_f64(&nu_y)?;
    if left.len() != right.len()
        || nodes.len() != weights.len()
        || nodes.is_empty()
        || nodes.len() > 128
    {
        return Err(PyValueError::new_err("incompatible quadrature arrays"));
    }
    if !om0.is_finite()
        || !(0.1..=1.0).contains(&om0)
        || !ode0.is_finite()
        || !(0.0..=1.0).contains(&ode0)
        || !ogamma0.is_finite()
        || !(0.0..=0.1).contains(&ogamma0)
        || !neff_per_nu.is_finite()
        || !(0.0..=6.0).contains(&neff_per_nu)
        || n_massless_nu > 6
        || nu_y.len() > 6
        || left
            .iter()
            .chain(&right)
            .any(|z| !z.is_finite() || !(0.0..=4.0).contains(z))
        || nu_y
            .iter()
            .any(|y| !y.is_finite() || !(0.0..=1e6).contains(y))
        || nodes
            .iter()
            .any(|x| !x.is_finite() || !(-1.0..=1.0).contains(x))
        || weights
            .iter()
            .any(|w| !w.is_finite() || *w <= 0.0 || *w > 3.0)
    {
        return Err(PyValueError::new_err(
            "outside native FlatLambdaCDM quadrature domain",
        ));
    }
    let model = Model {
        om0,
        ode0,
        ogamma0,
        neff_per_nu,
        n_massless_nu,
        nu_y,
    };
    Ok(py
        .detach(move || {
            left.iter()
                .zip(&right)
                .map(|(&a, &b)| model.interval(a, b, &nodes, &weights, lookback))
                .collect::<Vec<_>>()
        })
        .into_pyarray(py))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn neutrino_free_density_and_zero_interval() {
        let model = Model {
            om0: 0.3,
            ode0: 0.6999,
            ogamma0: 0.0001,
            neff_per_nu: 0.0,
            n_massless_nu: 0,
            nu_y: vec![],
        };
        assert!((model.inv_e(1.0) - 1.0).abs() < 1e-15);
        assert_eq!(model.interval(2.0, 2.0, &[0.0], &[2.0], false), 0.0);
        assert_eq!(model.interval(2.0, 2.0, &[0.0], &[2.0], true), 0.0);
    }

    #[test]
    fn neutrinos_increase_expansion_rate() {
        let mut model = Model {
            om0: 0.3,
            ode0: 0.6999,
            ogamma0: 0.0001,
            neff_per_nu: 1.0,
            n_massless_nu: 2,
            nu_y: vec![],
        };
        let massless = model.inv_e(2.0);
        model.nu_y.push(300.0);
        assert!(model.inv_e(2.0) < massless);
    }
}
