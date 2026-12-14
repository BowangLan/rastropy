//! Portable integrated unit tests; no hardware-only success is inferred from fallback.
use crate::cosmology_realization_fixtures::fixtures;
use crate::cosmology_realization_math::{Model, Polynomial, SAMPLES};
use crate::cosmology_realization_simd as next;
use std::collections::BTreeSet;

fn same(actual: &[f64], expected: &[f64], context: &str) {
    assert_eq!(actual.len(), expected.len(), "{context} lengths");
    for (i, (&a, &b)) in actual.iter().zip(expected).enumerate() {
        assert_eq!(a.to_bits(), b.to_bits(), "{context} row{i}: {a:?} != {b:?}");
    }
}

fn model(index: usize) -> Model {
    let fixtures = fixtures();
    let f = &fixtures[index];
    Model {
        om0: f.om0,
        ode0: f.ode0,
        ogamma0: f.ogamma0,
        neff_per_nu: f.neff_per_nu,
        n_massless_nu: f.n_massless_nu,
        nu_y: f.nu_y.to_vec(),
    }
}

fn next_random(state: &mut u64) -> u64 {
    // SplitMix64, fixed integer arithmetic: no external RNG or dependency.
    *state = state.wrapping_add(0x9e3779b97f4a7c15);
    let mut z = *state;
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
    z ^ (z >> 31)
}

fn raw_inputs() -> (Vec<f64>, Vec<f64>) {
    let threshold = 64.0 * f64::EPSILON;
    let mut points = vec![
        -0.0,
        0.0,
        f64::from_bits(1),
        f64::from_bits(f64::MIN_POSITIVE.to_bits() - 1),
        f64::MIN_POSITIVE,
        f64::from_bits(threshold.to_bits() - 1),
        threshold,
        f64::from_bits(threshold.to_bits() + 1),
        1e-12,
        0.001,
        f64::from_bits(1.0_f64.to_bits() - 1),
        1.0,
        f64::from_bits(1.0_f64.to_bits() + 1),
        3.5,
        f64::from_bits(4.0_f64.to_bits() - 1),
        4.0,
    ];
    points.extend((0..=4096).map(|i| 4.0 * (i as f64 / 4096.0)));
    points.extend((1..=1022).map(|i| 2.0_f64.powi(-i)));
    let mut state = 2026120851_u64;
    for _ in 0..2048 {
        let u = (next_random(&mut state) >> 11) as f64 / (1_u64 << 53) as f64;
        points.push(0.001 + (3.999 - 0.001) * u);
    }
    let mut left = Vec::with_capacity(points.len() * 4 + 5);
    let mut right = Vec::with_capacity(points.len() * 4 + 5);
    for z in points {
        for (a, b) in [(0.0, z), (z, 0.0), (-0.0, z), (z, -0.0)] {
            left.push(a);
            right.push(b);
        }
    }
    // Nonzero-minimum and unequal-tiny generic checks; five extra rows
    // deliberately exercise a four-row mixed block and a one-row remainder.
    for (a, b) in [
        (0.25, 3.0),
        (3.0, 0.25),
        (1.0, 1.0),
        (1.0, f64::from_bits(1.0_f64.to_bits() + 1)),
        (0.1, 4.0),
    ] {
        left.push(a);
        right.push(b);
    }
    (left, right)
}

fn check_raw(p: &Polynomial, left: &[f64], right: &[f64], context: &str) {
    let original: Vec<_> = left
        .iter()
        .zip(right)
        .map(|(&a, &b)| p.interval(a, b))
        .collect();
    let fixed = next::ZeroAnchor51::new(p);
    for allow in [false, true] {
        let (actual, count) = fixed.candidates(left, right, allow);
        same(&actual, &original, context);
        assert_eq!(count.rows, left.len());
        assert_eq!(count.vector_rows + count.scalar_rows, left.len());
        assert_eq!(count.vector_rows, 4 * count.vector_blocks);
        assert_eq!(count.avx2_detected, next::avx2_available());
        if !allow || !next::avx2_available() {
            assert_eq!(count.vector_blocks, 0);
        }
    }
}

#[test]
fn all49_basis_degrees_and_scales_compare_raw_candidates_before_fallback() {
    let (left, right) = raw_inputs();
    for degree in 0..SAMPLES {
        for sign in [-1.0, 1.0] {
            let mut c = [0.0; SAMPLES];
            c[degree] = sign;
            check_raw(
                &Polynomial::from_coefficients(c).unwrap(),
                &left,
                &right,
                "basis",
            );
        }
    }
    for exponent in [-600, 0, 600] {
        let c = std::array::from_fn(|k| {
            let sign = if k % 2 == 0 { 1.0 } else { -1.0 };
            sign * (k + 1) as f64 * 2.0_f64.powi(exponent - k as i32)
        });
        check_raw(
            &Polynomial::from_coefficients(c).unwrap(),
            &left,
            &right,
            "scaled mixed",
        );
    }
}

#[test]
fn all16_exact_physical_integrands_compare_raw_candidates() {
    let fixtures = fixtures();
    assert_eq!(fixtures.len(), 8);
    assert_eq!(crate::cosmology_realization_math::MIN_SIZE, 4096);
    let (left, right) = raw_inputs();
    for (i, fixture) in fixtures.iter().enumerate() {
        let m = model(i);
        for lookback in [false, true] {
            let p = Polynomial::fit(|z| m.integrand(z, lookback)).unwrap();
            check_raw(&p, &left, &right, fixture.name);
        }
    }
}

fn shared51(c: &next::Counts) -> [usize; 6] {
    assert_eq!(c.avx2_detected, next::avx2_available());
    [
        c.rows,
        c.equal_rows,
        c.tiny_rows,
        c.quadrature_rows,
        c.chebyshev_rows,
        c.invalid_candidate_rows,
    ]
}

fn toy_quadrature() -> ([f64; 48], [f64; 48]) {
    // Native-shaped toy data: exact fallback comparison, not an accuracy oracle.
    (
        std::array::from_fn(|i| (i as f64 + 0.5) / 24.0 - 1.0),
        [1.0 / 24.0; 48],
    )
}

#[test]
fn mixed_four_lane_blocks_keep_old_equal_tiny_generic_decisions() {
    let threshold = 64.0 * f64::EPSILON;
    let left = [
        0.0,
        4.0,
        0.0,
        -0.0,
        0.0,
        f64::from_bits(1),
        0.0,
        0.0,
        1.0,
        2.0,
        1.0,
        4.0,
    ];
    let right = [
        4.0,
        0.0,
        0.0,
        0.0,
        f64::from_bits(1),
        0.0,
        threshold,
        f64::from_bits(threshold.to_bits() + 1),
        2.0,
        1.0,
        f64::from_bits(1.0_f64.to_bits() + 1),
        f64::from_bits(4.0_f64.to_bits() - 1),
    ];
    let (nodes, weights) = toy_quadrature();
    for i in 0..8 {
        let m = model(i);
        for lookback in [false, true] {
            let p = Polynomial::fit(|z| m.integrand(z, lookback)).unwrap();
            let (old, oldc) = baseline_rows(&p, &m, &left, &right, &nodes, &weights, lookback);
            assert_eq!(oldc, [12, 2, 5, 5, 5, 0]);
            for allow in [false, true] {
                let (actual, count) =
                    next::rows(&p, &m, &left, &right, &nodes, &weights, lookback, allow);
                same(&actual, &old, "mixed block row decisions");
                assert_eq!(shared51(&count), [12, 2, 5, 5, 5, 0]);
                assert_eq!(count.vector_blocks, 0, "each block has an ineligible lane");
                assert_eq!(count.scalar_candidate_rows, 5);
                assert_eq!(count.zero_anchor_setups, 1);
            }
        }
    }
}

fn offset_inputs(n: usize, offset: usize) -> (Vec<f64>, Vec<f64>) {
    let mut left = vec![-12345.0; n + offset + 4];
    let mut right = vec![12345.0; n + offset + 4];
    for i in 0..n {
        let z = 0.001 + 3.998 * ((i as f64 + 0.5) / (n as f64 + 1.0));
        (left[offset + i], right[offset + i]) = match i % 4 {
            0 => (0.0, z),
            1 => (z, 0.0),
            2 => (-0.0, z),
            _ => (z, -0.0),
        };
    }
    (left, right)
}

#[test]
fn logical_offset_alignment_all_remainders_and_raw_negative_values() {
    let c = std::array::from_fn(|k| {
        if k % 2 == 0 {
            -(k as f64 + 1.0)
        } else {
            k as f64 + 1.0
        }
    });
    let p = Polynomial::from_coefficients(c).unwrap();
    let backing = [0.0_f64; 8];
    let residues: BTreeSet<_> = (0..4)
        .map(|i| backing[i..].as_ptr() as usize % 32)
        .collect();
    assert_eq!(
        residues.len(),
        4,
        "logical f64 offsets cover all32B alignment residues"
    );
    for n in 0..20 {
        for offset in 0..4 {
            let (left, right) = offset_inputs(n, offset);
            let before_left: Vec<_> = left.iter().map(|v| v.to_bits()).collect();
            let before_right: Vec<_> = right.iter().map(|v| v.to_bits()).collect();
            check_raw(
                &p,
                &left[offset..offset + n],
                &right[offset..offset + n],
                "offset/remainder",
            );
            assert_eq!(
                left.iter().map(|v| v.to_bits()).collect::<Vec<_>>(),
                before_left
            );
            assert_eq!(
                right.iter().map(|v| v.to_bits()).collect::<Vec<_>>(),
                before_right
            );
        }
    }
}

#[test]
fn eligible_blocks_and_invalid_candidates_preserve_final_fallback_bits_counts() {
    let (nodes, weights) = toy_quadrature();
    for i in 0..8 {
        let m = model(i);
        for lookback in [false, true] {
            let physical = Polynomial::fit(|z| m.integrand(z, lookback)).unwrap();
            let negative =
                Polynomial::from_coefficients(std::array::from_fn(
                    |k| {
                        if k == 0 {
                            -1.0
                        } else {
                            0.0
                        }
                    },
                ))
                .unwrap();
            let mut nonfinite = Polynomial::from_coefficients([0.0; SAMPLES]).unwrap();
            nonfinite.antiderivative[1] = f64::NAN;
            for (which, p) in [&physical, &negative, &nonfinite].iter().enumerate() {
                for n in 0..20 {
                    for offset in 0..4 {
                        let (left, right) = offset_inputs(n, offset);
                        let a = &left[offset..offset + n];
                        let b = &right[offset..offset + n];
                        let (old, oldc) = baseline_rows(p, &m, a, b, &nodes, &weights, lookback);
                        for allow in [false, true] {
                            let (actual, count) =
                                next::rows(p, &m, a, b, &nodes, &weights, lookback, allow);
                            same(&actual, &old, "eligible candidate final fallback");
                            assert_eq!(shared51(&count), oldc);
                            assert_eq!(count.equal_rows + count.tiny_rows, 0);
                            let blocks = if allow && next::avx2_available() && which != 2 {
                                n / 4
                            } else {
                                0
                            };
                            assert_eq!(count.vector_blocks, blocks);
                            assert_eq!(count.vector_candidate_rows, blocks * 4);
                            assert_eq!(count.scalar_candidate_rows, n - blocks * 4);
                            if which == 0 {
                                assert_eq!(count.chebyshev_rows, n);
                            } else {
                                assert_eq!(count.invalid_candidate_rows, n);
                                assert_eq!(count.quadrature_rows, n);
                            }
                        }
                    }
                }
            }
        }
    }
}

#[test]
fn runtime_feature_path_is_observed_and_can_be_disabled() {
    let m = model(2);
    let p = Polynomial::fit(|z| m.integrand(z, false)).unwrap();
    let zero = next::ZeroAnchor51::new(&p);
    let (left, right) = offset_inputs(32, 0);
    let (actual, auto) = zero.candidates(&left[..32], &right[..32], true);
    let (scalar, disabled) = zero.candidates(&left[..32], &right[..32], false);
    same(&actual, &scalar, "actualfeature/disabled");
    assert_eq!(disabled.vector_blocks, 0);
    let expected_blocks = if next::avx2_available() { 8 } else { 0 };
    assert_eq!(auto.avx2_detected, next::avx2_available());
    assert_eq!(auto.vector_blocks, expected_blocks);
    assert_eq!(auto.vector_rows, expected_blocks * 4);
    assert_eq!(auto.scalar_rows, 32 - expected_blocks * 4);
    eprintln!(
        "SIMD53_PORTABLE_TEST avx2_detected={} vector_blocks={} vector_rows={} scalar_rows={}",
        auto.avx2_detected, auto.vector_blocks, auto.vector_rows, auto.scalar_rows
    );
}

#[test]
fn coefficient_borrows_remain_separate_between_calls() {
    let p = Polynomial::from_coefficients(std::array::from_fn(|k| if k == 0 { 1.0 } else { 0.0 }))
        .unwrap();
    let q = Polynomial::from_coefficients(std::array::from_fn(|k| if k == 0 { 2.0 } else { 0.0 }))
        .unwrap();
    let one = next::ZeroAnchor51::new(&p);
    let two = next::ZeroAnchor51::new(&q);
    let (left, right) = offset_inputs(32, 0);
    let (a, _) = one.candidates(&left[..32], &right[..32], true);
    let (b, _) = two.candidates(&left[..32], &right[..32], true);
    check_raw(&p, &left[..32], &right[..32], "first call");
    check_raw(&q, &left[..32], &right[..32], "second call");
    assert_ne!(
        a.iter().map(|v| v.to_bits()).collect::<Vec<_>>(),
        b.iter().map(|v| v.to_bits()).collect::<Vec<_>>()
    );
}

// Differential control copied from the prior native polynomial row decisions.
// It calls the unchanged original Polynomial::interval, not the new evaluator.
#[allow(clippy::too_many_arguments)]
fn baseline_rows(
    p: &Polynomial,
    model: &Model,
    left: &[f64],
    right: &[f64],
    nodes: &[f64],
    weights: &[f64],
    lookback: bool,
) -> (Vec<f64>, [usize; 6]) {
    assert_eq!(left.len(), right.len());
    let mut counts = [left.len(), 0, 0, 0, 0, 0];
    let mut values = Vec::with_capacity(left.len());
    for (&a, &b) in left.iter().zip(right) {
        let value = if a == b {
            counts[1] += 1;
            0.0
        } else if crate::cosmology_realization_math::tiny_interval(a, b) {
            counts[2] += 1;
            counts[3] += 1;
            model.quadrature(a, b, nodes, weights, lookback)
        } else {
            let candidate = p.interval(a, b);
            if candidate.is_finite() && candidate.signum() == (b - a).signum() {
                counts[4] += 1;
                candidate
            } else {
                counts[5] += 1;
                counts[3] += 1;
                model.quadrature(a, b, nodes, weights, lookback)
            }
        };
        values.push(value);
    }
    (values, counts)
}
