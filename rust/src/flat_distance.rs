//! Initial Gauss-Kronrod panel and one bisection of SciPy 1.17.1 QUADPACK, with the order
//! used by the flat matter-only and matter + Lambda models of Astropy 7.2.4.
//! Rule data and algorithm adapted from scipy/integrate/__quadpack.c.
//! Copyright (C) 2024 SciPy developers, BSD-3-Clause.
//! See src/rastropy/THIRD_PARTY_NOTICES.txt for license and disclaimer.

use numpy::{IntoPyArray, PyArray1, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::prelude::*;

const NODES: [f64; 11] = [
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

const MAX_SIZE: usize = 4_000_000;

#[derive(Clone, Copy)]
struct Model {
    matter: f64,
    omega_lambda: f64,
}

impl Model {
    #[inline]
    fn integrand_at_cube(self, cube: f64) -> f64 {
        (cube * self.matter + self.omega_lambda).powf(std::hint::black_box(-0.5))
    }

    #[inline]
    fn integrand<const ABSORPTION: bool>(self, z: f64) -> f64 {
        // Both the Cython callback and Python's float exponentiation use
        // pow. In particular, x*x*x and 1/sqrt(x) round differently.
        let t = 1.0 + z;
        let cube = t.powf(std::hint::black_box(3.0));
        let inv = self.integrand_at_cube(cube);
        if ABSORPTION {
            t.powf(std::hint::black_box(2.0)) * inv
        } else {
            inv
        }
    }

    fn panel<const ABSORPTION: bool>(self, a: f64, b: f64) -> (f64, f64, f64) {
        let center = 0.5 * (a + b);
        let half = 0.5 * (b - a);
        let mid = self.integrand::<ABSORPTION>(center);
        Self::reduce(half, mid, |i| {
            let delta = half * NODES[i];
            (
                self.integrand::<ABSORPTION>(center - delta),
                self.integrand::<ABSORPTION>(center + delta),
            )
        })
    }

    fn reduce(half: f64, mid: f64, evaluate: impl Fn(usize) -> (f64, f64)) -> (f64, f64, f64) {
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
        // Both integrands are positive on the admitted domain, so resabs == area.
        let mut error = ((high - low) * half).abs();
        if spread != 0.0 && error != 0.0 {
            error = spread * (200.0 * error / spread).powf(1.5).min(1.0);
        }
        error = error.max((50.0 * f64::EPSILON) * area);
        (area, error, spread)
    }

    fn accepted(area: f64, error: f64, spread: f64) -> bool {
        let tolerance = 1.49e-8 * area.max(1.0);
        error == 0.0 || (error < 0.999999 * tolerance && error != spread)
    }

    fn integral<const ABSORPTION: bool>(self, a: f64, b: f64) -> Option<f64> {
        let (area, error, spread) = self.panel::<ABSORPTION>(a, b);
        let tolerance = 1.49e-8 * area.max(1.0);
        if Self::accepted(area, error, spread) {
            return Some(area);
        }
        // Preserve the original branch near the tolerance boundary and
        // when the resasc equality check matters by delegating instead.
        if !ABSORPTION || error <= 1.000001 * tolerance || error == spread {
            return None;
        }
        let mid = 0.5 * (a + b);
        let (left, err_l, _) = self.panel::<true>(a, mid);
        let (right, err_r, _) = self.panel::<true>(mid, b);
        // Stay well within epsabs alone. QAGSE's global sum after the
        // first bisection is exactly the sum of the two sub-areas.
        let remaining = (error + (err_l + err_r)) - error;
        (remaining < 1.0e-8).then_some(left + right)
    }
}

fn calculate(mut z: Vec<f64>, model: Model, hubble_mpc: Option<f64>) -> Option<Vec<f64>> {
    if !crate::short_stack_mad::short_stack_fp_supported()
        || !(0.0..=1.0).contains(&model.matter)
        || model.omega_lambda != 1.0 - model.matter
        || z.is_empty()
        || z.len() > MAX_SIZE
    {
        return None;
    }
    if let Some(scale) = hubble_mpc {
        if !(1_000.0..=300_000.0).contains(&scale) || z[0].to_bits() != 0 {
            return None;
        }
        let mut last = 0.0;
        let mut distance = 0.0;
        for target in &mut z[1..] {
            let end = *target;
            if !(1e-9..=0.25).contains(&(end - last)) || end > 12.0 {
                return None;
            }
            // Do not combine the scale with the running sum. The original
            // Quantity is converted to its Mpc value once per interval.
            distance += scale * model.integral::<false>(last, end)?;
            *target = distance;
            last = end;
        }
    } else {
        // Catalogs contain repeated spectroscopic redshifts. An entry
        // belongs to this invocation only. Compare the entire word, so
        // even a hash collision never authorizes a different redshift.
        let mut slots = if z.len() >= 4096 {
            vec![(0u64, 0.0); 65_536]
        } else {
            Vec::new()
        };
        for value in &mut z {
            if value.to_bits() == 0 {
                continue;
            }
            if !(1e-9..=6.0).contains(value) {
                return None;
            }
            let bits = value.to_bits();
            let index = (bits.wrapping_mul(0x9e37_79b9_7f4a_7c15) >> 48) as usize;
            if let Some(entry) = slots.get_mut(index) {
                if entry.0 != bits {
                    *entry = (bits, model.integral::<true>(0.0, *value)?);
                }
                *value = entry.1;
            } else {
                *value = model.integral::<true>(0.0, *value)?;
            }
        }
    }
    Some(z)
}

/// One immutable grid per batch. Each panel stores the rounded cubes of
/// the same 21 nodes as Model::panel. No cosmology-dependent data is
/// retained between calls, even when the original NumPy object is reused.
struct Panel {
    half: f64,
    mid: f64,
    pairs: [(f64, f64); 10],
}

pub(crate) struct LensGrid {
    panels: Vec<Panel>,
    shared: Option<(u64, Vec<f64>)>,
}

impl LensGrid {
    pub(crate) fn new(z: &[f64], proposals: &[f64]) -> Option<Self> {
        if !crate::short_stack_mad::short_stack_fp_supported()
            || !(17..=4096).contains(&z.len())
            || z[0].to_bits() != 0
            || !z
                .windows(2)
                .all(|p| p[1] <= 12. && (1e-9..=0.25).contains(&(p[1] - p[0])))
        {
            return None;
        }
        let cube = |t: f64| (1. + t).powf(std::hint::black_box(3.0));
        let panels = z
            .windows(2)
            .map(|p| {
                let center = 0.5 * (p[0] + p[1]);
                let half = 0.5 * (p[1] - p[0]);
                Panel {
                    half,
                    mid: cube(center),
                    pairs: std::array::from_fn(|i| {
                        let delta = half * NODES[i];
                        (cube(center - delta), cube(center + delta))
                    }),
                }
            })
            .collect::<Vec<_>>();
        let mut grid = Self {
            panels,
            shared: None,
        };
        // A fixed matter fraction is common in Hubble-constant scans.
        // Only share unscaled areas. Distributing H0 over a prefix sum
        // would change the rounding of individual distances.
        let first = *proposals.get(1)?;
        if proposals.len() > 2
            && proposals
                .chunks_exact(2)
                .all(|q| q[1].to_bits() == first.to_bits())
        {
            let areas = grid.areas(first)?.collect::<Option<Vec<_>>>()?;
            grid.shared = Some((first.to_bits(), areas));
        }
        Some(grid)
    }

    fn areas(&self, matter: f64) -> Option<impl Iterator<Item = Option<f64>> + '_> {
        if !(0.0..=1.0).contains(&matter) {
            return None;
        }
        let model = Model {
            matter,
            omega_lambda: 1. - matter,
        };
        Some(self.panels.iter().map(move |p| {
            let (area, error, spread) =
                Model::reduce(p.half, model.integrand_at_cube(p.mid), |i| {
                    let (a, b) = p.pairs[i];
                    (model.integrand_at_cube(a), model.integrand_at_cube(b))
                });
            Model::accepted(area, error, spread).then_some(area)
        }))
    }

    pub(crate) fn fill(&self, h0: f64, matter: f64, out: &mut [f64]) -> Option<()> {
        let (_, scale, _) = crate::distance_scales::hubble_scales(h0)?;
        if !(1_000.0..=300_000.0).contains(&scale) || out.len() != self.panels.len() + 1 {
            return None;
        }
        out[0] = 0.0;
        let mut distance = 0.;
        if let Some((key, areas)) = &self.shared {
            if *key != matter.to_bits() {
                return None;
            }
            for (slot, area) in out[1..].iter_mut().zip(areas) {
                distance += scale * area;
                *slot = distance;
            }
        } else {
            for (slot, area) in out[1..].iter_mut().zip(self.areas(matter)?) {
                distance += scale * area?;
                *slot = distance;
            }
        }
        Some(())
    }
}

#[pyfunction]
#[pyo3(signature=(redshifts, matter, omega_lambda, hubble_mpc=None))]
pub fn flat_distance_grid<'py>(
    py: Python<'py>,
    redshifts: PyReadonlyArray1<'py, f64>,
    matter: f64,
    omega_lambda: f64,
    hubble_mpc: Option<f64>,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    if redshifts.len() > MAX_SIZE {
        return Ok(None);
    }
    let z = crate::owned_f64(&redshifts)?;
    let model = Model {
        matter,
        omega_lambda,
    };
    let values = py.detach(move || calculate(z, model, hubble_mpc));
    Ok(values.map(|v| v.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn collisions_only_replace_the_entry() {
        if !crate::short_stack_mad::short_stack_fp_supported() {
            return;
        }
        let m = Model {
            matter: 0.3,
            omega_lambda: 0.7,
        };
        let (a, b) = (1.0014_f64, 1.4659_f64);
        for x in [a, b] {
            assert_eq!(x.to_bits().wrapping_mul(0x9e37_79b9_7f4a_7c15) >> 48, 35559);
        }
        let small = calculate(vec![a, b, b, a], m, None).unwrap();
        assert_ne!(small[0], small[1]);
        let full = calculate([a, b, b, a].repeat(1024), m, None).unwrap();
        assert_eq!(full, small.repeat(1024));
    }

    #[test]
    fn panel_boundaries() {
        let m = Model {
            matter: 0.3,
            omega_lambda: 0.7,
        };
        if crate::short_stack_mad::short_stack_fp_supported() {
            let input = vec![0., 0.1, 0.2, 0.4];
            let x = calculate(input.clone(), m, Some(4000.)).unwrap();
            assert_eq!(x[0].to_bits(), 0);
            assert!(x.windows(2).all(|v| v[0] < v[1]));
            assert!(calculate(input, m, None).is_some());
        }
        for x in [f64::NAN, f64::INFINITY, -0.0, -1.0, 1e-10, 6.1] {
            assert!(calculate(vec![0., x], m, None).is_none());
        }
        for x in [0., -1., 0.26, f64::NAN] {
            assert!(calculate(vec![0., x], m, Some(4200.)).is_none());
        }
    }
}
