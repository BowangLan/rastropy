//! Canonical per-call zero-anchor extension through6; no native/Python ABI.
//! Canonical/48-node <=4 rows call the unmodified0.11 base implementation literally.
use crate::baseline_math::{supported_key, Model, Polynomial, PHYSICS_KEYS, SAMPLES};
use crate::{baseline_simd, fixtures53};

#[derive(Debug, PartialEq, Eq)]
pub enum Error {
    Shape,
    Quadrature,
    EndpointDomain,
    NonzeroHighAnchor,
    NoncanonicalPhysics,
    BaseFit,
    TailFit,
}

#[derive(Debug)]
pub struct Counts {
    pub rows: usize,
    pub base_samples: usize,
    pub tail_samples: usize,
    pub masked_high_rows: usize,
    pub accepted_tail_rows: usize,
    pub invalid_tail_rows: usize,
    pub base_masked_call: baseline_simd::Counts,
}

fn same(a: f64, b: f64) -> bool {
    a.to_bits() == b.to_bits()
}

fn canonical(model: &Model, key: &[f64]) -> bool {
    if !supported_key(key, model.om0) {
        return false;
    }
    fixtures53::fixtures()
        .into_iter()
        .zip(PHYSICS_KEYS)
        .any(|(f, k)| {
            k.iter().zip(key).all(|(&a, &b)| same(a, b))
                && same(model.om0, f.om0)
                && same(model.ode0, f.ode0)
                && same(model.ogamma0, f.ogamma0)
                && same(model.neff_per_nu, f.neff_per_nu)
                && model.n_massless_nu == f.n_massless_nu
                && model.nu_y.len() == f.nu_y.len()
                && model.nu_y.iter().zip(&f.nu_y).all(|(&a, &b)| same(a, b))
        })
}

/// Real-arithmetic substitution t=2(z-4); its0.5 Jacobian occurs exactly once.
pub fn fit_tail(function: impl Fn(f64) -> f64) -> Option<Polynomial> {
    Polynomial::fit(|t| 0.5 * function(4.0 + t / 2.0))
}

/// A positive C4 must not mask a nonfinite or wrong-sign new tail contribution.
pub fn forward_candidate(c4: f64, tail: &Polynomial, z: f64) -> Option<f64> {
    if !z.is_finite() || !(4.0 < z && z <= 6.0) || !c4.is_finite() || c4 <= 0.0 {
        return None;
    }
    let j = tail.interval(0.0, 2.0 * (z - 4.0));
    if !j.is_finite() || j <= 0.0 {
        return None;
    }
    let total = c4 + j;
    if !total.is_finite() || total <= 0.0 {
        return None;
    }
    Some(total)
}

/// Pure prototype policy: existing <=4 intervals, plus zero-anchored <=6.
/// Shape, quadrature, endpoint, anchor and exact-physics failures are ordered.
/// New high-z nonzero-left intervals, including equal(5,5), are unsupported.
#[allow(clippy::too_many_arguments)]
pub fn rows(
    model: &Model,
    key: &[f64],
    left: &[f64],
    right: &[f64],
    nodes: &[f64],
    weights: &[f64],
    lookback: bool,
    allow_avx2: bool,
) -> Result<(Vec<f64>, Counts), Error> {
    if left.len() != right.len() || nodes.len() != weights.len() || nodes.len() != 48 {
        return Err(Error::Shape);
    }
    if nodes
        .iter()
        .any(|v| !v.is_finite() || !(-1.0..=1.0).contains(v))
        || weights
            .iter()
            .any(|v| !v.is_finite() || *v <= 0.0 || *v > 3.0)
    {
        return Err(Error::Quadrature);
    }
    if left
        .iter()
        .chain(right)
        .any(|z| !z.is_finite() || !(0.0..=6.0).contains(z))
    {
        return Err(Error::EndpointDomain);
    }
    if left
        .iter()
        .zip(right)
        .any(|(&a, &b)| a.max(b) > 4.0 && a != 0.0 && b != 0.0)
    {
        return Err(Error::NonzeroHighAnchor);
    }
    if !canonical(model, key) {
        return Err(Error::NoncanonicalPhysics);
    }
    let base = Polynomial::fit(|z| model.integrand(z, lookback)).ok_or(Error::BaseFit)?;
    let high: Vec<_> = left
        .iter()
        .zip(right)
        .enumerate()
        .filter_map(|(i, (&a, &b))| (a.max(b) > 4.0).then_some(i))
        .collect();
    // Scratch copies preserve every low row's original lane position. Equal-zero
    // placeholders force only mixed four-lane blocks to the unchanged scalar path.
    // These placeholder counters are disclosed, never public-call instrumentation.
    let scratch = if high.is_empty() {
        None
    } else {
        let mut a = left.to_vec();
        let mut b = right.to_vec();
        for &i in &high {
            a[i] = 0.0;
            b[i] = 0.0;
        }
        Some((a, b))
    };
    let (base_left, base_right) = scratch
        .as_ref()
        .map_or((left, right), |(a, b)| (a.as_slice(), b.as_slice()));
    let (mut output, base_count) = baseline_simd::rows(
        &base, model, base_left, base_right, nodes, weights, lookback, allow_avx2,
    );
    let mut count = Counts {
        rows: left.len(),
        base_samples: SAMPLES,
        tail_samples: 0,
        masked_high_rows: high.len(),
        accepted_tail_rows: 0,
        invalid_tail_rows: 0,
        base_masked_call: base_count,
    };
    if !high.is_empty() {
        let tail = fit_tail(|z| model.integrand(z, lookback)).ok_or(Error::TailFit)?;
        count.tail_samples = SAMPLES;
        let c4 = base.interval(0.0, 4.0);
        for i in high {
            let (a, b) = (left[i], right[i]);
            if let Some(forward) = forward_candidate(c4, &tail, a.max(b)) {
                output[i] = if a == 0.0 { forward } else { -forward };
                count.accepted_tail_rows += 1;
            } else {
                output[i] = model.quadrature(a, b, nodes, weights, lookback);
                count.invalid_tail_rows += 1;
            }
        }
    }
    Ok((output, count))
}
