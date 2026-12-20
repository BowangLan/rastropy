//! Bounded scalar FLRW integrals with matter, curvature, Lambda and optional
//! massless radiation. Keep the Cython power and QUADPACK summation order.
//! The shared rule in quadrature.rs includes the SciPy license attribution.

use numpy::{IntoPyArray, PyArray1, PyArrayDescrMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::prelude::*;

use crate::quadrature::{positive_panel, NODES};

const MAX_SIZE: usize = 8_000_000;
const COMOVING: u8 = 0;
const LOOKBACK: u8 = 1;
const ABSORPTION: u8 = 2;
const SLOTS: usize = 1 << 16;

#[derive(Clone, Copy)]
struct Model {
    matter: f64,
    dark: f64,
    curvature: f64,
    radiation: f64,
}

impl Model {
    fn valid(self) -> bool {
        (0.15..=0.5).contains(&self.matter)
            && (0.45..=0.85).contains(&self.dark)
            && (-0.15..=0.15).contains(&self.curvature)
            && (0.0..=0.001).contains(&self.radiation)
            && (self.matter + self.dark + self.curvature + self.radiation - 1.).abs() < 1e-12
    }

    #[inline]
    fn integrand<const KIND: u8>(self, z: f64) -> f64 {
        let t = 1.0 + z;
        // In the pinned Astropy extension the integer square in the
        // expansion rate compiles to a product. The Python absorption
        // integrand separately squares a Python float with pow().
        let mix = (self.radiation * t + self.matter) * t + self.curvature;
        let squared = mix * (t * t) + self.dark;
        let inv = squared.powf(std::hint::black_box(-0.5));
        match KIND {
            COMOVING => inv,
            LOOKBACK => inv / t,
            ABSORPTION => t.powf(std::hint::black_box(2.)) * inv,
            _ => unreachable!(),
        }
    }

    fn panel<const KIND: u8>(self, a: f64, b: f64) -> (f64, f64, f64) {
        let center = 0.5 * (a + b);
        let half = 0.5 * (b - a);
        let mid = self.integrand::<KIND>(center);
        positive_panel(half, mid, |i| {
            let delta = half * NODES[i];
            (
                self.integrand::<KIND>(center - delta),
                self.integrand::<KIND>(center + delta),
            )
        })
    }

    fn integrate<const KIND: u8>(self, z: f64) -> Option<f64> {
        let (area, error, spread) = self.panel::<KIND>(0., z);
        let tol = 1.49e-8 * area.max(1.);
        if error == 0. || (error < 0.999999 * tol && error != spread) {
            return Some(area);
        }
        // Only take the first bisection when it is unambiguously required.
        if error <= 1.000001 * tol || error == spread {
            return None;
        }
        let mid = 0.5 * z;
        let (left, e0, _) = self.panel::<KIND>(0., mid);
        let (right, e1, _) = self.panel::<KIND>(mid, z);
        let next = (error + (e0 + e1)) - error;
        // Stay inside epsabs even if reltol is larger. Longer integrations
        // or uncertain stopping decisions go back to the original method.
        (next < 1.0e-8).then_some(left + right)
    }
}

#[derive(Clone, Copy, Default)]
struct Entry {
    key: u64,
    value: f64,
}

#[inline]
fn start(key: u64, mask: usize) -> usize {
    ((key.wrapping_mul(0x9e37_79b9_7f4a_7c15) >> 48) as usize) & mask
}

fn evaluate<const KIND: u8>(mut data: Vec<f64>, model: Model) -> Option<Vec<f64>> {
    // This lookup is local to one model, one operation and one call.
    // Zero is reserved for empty entries. A collision can only cause
    // recomputation, since a hit compares every bit of the redshift.
    let capacity = if data.len() < 2048 {
        0
    } else {
        data.len().next_power_of_two().min(SLOTS)
    };
    let mut entries = vec![Entry::default(); capacity];
    for x in &mut data {
        let z = *x;
        if z == 0. {
            *x = 0.;
            continue;
        }
        if !(1.0e-9..=6.0).contains(&z) {
            return None;
        }
        if capacity == 0 {
            *x = model.integrate::<KIND>(z)?;
            continue;
        }
        let key = z.to_bits();
        let first = start(key, capacity - 1);
        let mut index = first;
        for n in 0..4 {
            let candidate = (first + n) & (capacity - 1);
            let slot = entries[candidate];
            if slot.key == key || slot.key == 0 {
                index = candidate;
                break;
            }
        }
        let entry = &mut entries[index];
        if entry.key != key {
            *entry = Entry {
                key,
                value: model.integrate::<KIND>(z)?,
            };
        }
        *x = entry.value;
    }
    Some(data)
}

#[pyfunction]
pub(crate) fn curved_integral_grid<'py>(
    py: Python<'py>,
    redshifts: PyReadonlyArray1<'py, f64>,
    matter: f64,
    dark: f64,
    curvature: f64,
    radiation: f64,
    kind: u8,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    let model = Model {
        matter,
        dark,
        curvature,
        radiation,
    };
    if !model.valid()
        || kind > ABSORPTION
        || !(1..=MAX_SIZE).contains(&redshifts.len())
        || !redshifts.is_c_contiguous()
        || redshifts.dtype().is_native_byteorder() != Some(true)
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    let values = crate::owned_f64(&redshifts)?;
    let out = py.detach(move || match kind {
        COMOVING => evaluate::<COMOVING>(values, model),
        LOOKBACK => evaluate::<LOOKBACK>(values, model),
        _ => evaluate::<ABSORPTION>(values, model),
    });
    Ok(out.map(|a| a.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;

    const MODEL: Model = Model {
        matter: 0.3,
        dark: 0.65,
        curvature: 0.0499146870828349,
        radiation: 8.531291716503417e-5,
    };

    #[test]
    fn fixed_examples_and_one_split() {
        assert!(MODEL.valid());
        let (area, error, _) = MODEL.panel::<COMOVING>(0., 6.);
        assert!(error > 1.49e-8 * area);
        let grid = vec![-0., 0., 1., 6.];
        let a = evaluate::<COMOVING>(grid.clone(), MODEL).unwrap();
        let b = evaluate::<LOOKBACK>(grid.clone(), MODEL).unwrap();
        let c = evaluate::<ABSORPTION>(grid, MODEL).unwrap();
        for (x, first, last) in [
            (a, 0.7601078576779898, 1.8914489421877239),
            (b, 0.5449986200033528, 0.8838388640527984),
            (c, 1.6612991237504584, 20.04669313661066),
        ] {
            assert_eq!(x[0].to_bits(), 0);
            assert_eq!(x[1].to_bits(), 0);
            assert!((x[2] - first).abs() < 1e-14);
            assert!((x[3] - last).abs() < 1e-13);
        }
    }

    #[test]
    fn overfull_slot_cluster_never_confuses_keys() {
        // Exercise eviction, including wrapping from the last slot.
        let hits: Vec<_> = (1..)
            .map(|i| i as f64 * 1e-6)
            .filter(|z| start(z.to_bits(), 2047) == 2047)
            .take(8)
            .collect();
        let z: Vec<_> = hits.iter().copied().cycle().take(2048).collect();
        let got = evaluate::<LOOKBACK>(z.clone(), MODEL).unwrap();
        for (redshift, area) in z.iter().zip(got) {
            assert_eq!(MODEL.integrate::<LOOKBACK>(*redshift), Some(area));
        }
    }

    #[test]
    fn decline_ambiguous_and_invalid_inputs() {
        assert!(MODEL.integrate::<COMOVING>(4.653042170273746).is_none());
        assert!(MODEL.integrate::<LOOKBACK>(4.75183463096455).is_none());
        for z in [1e-16, -1., 6.00001, f64::NAN, f64::INFINITY] {
            assert!(evaluate::<ABSORPTION>(vec![1., 2., z], MODEL).is_none());
        }
        assert!(!Model {
            curvature: 0.,
            ..MODEL
        }
        .valid());
        assert!(!Model {
            radiation: f64::NAN,
            ..MODEL
        }
        .valid());
    }
}
