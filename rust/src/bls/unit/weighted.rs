//! Conservative limits for dense weighted BLS windows.
//!
//! Rounding a prefix weight to f32 can either increase or decrease a
//! subsequent difference. Underestimate both weights in the rejection
//! threshold and overestimate the signed dip. See weighted_bls/PROOF.md.
//! The prefixes, eligibility test, score and winner always use f64.
use super::{Plan, LIMIT};

#[derive(Clone, Copy, Default)]
pub(super) struct Bounds {
    /// Subtract this much from an approximate window weight.
    pub(super) margin: f32,
    /// Replace the outside weight by max(total_lower - inside, 0).
    pub(super) total_lower: f32,
    /// Every nonempty bin contributes at least this much weight.
    pub(super) floor: f32,
}

impl Plan {
    // Called after validation. total is the exact same f64 sum that
    // Grid::score uses, including its rounding and accumulation order.
    pub(in crate::bls) fn for_grid(
        y: &[f64],
        weights: &[f64],
        total: f64,
        size: usize,
        widths: usize,
    ) -> Option<Self> {
        if let Some(plan) = Self::new(y, weights, size, widths) {
            return Some(plan);
        }
        if !(1..=LIMIT).contains(&size) || y.len() > LIMIT || widths < 4 {
            return None;
        }
        let max = y.iter().map(|v| v.abs()).fold(0.0, f64::max);
        let min = weights.iter().copied().fold(f64::INFINITY, f64::min);
        if !(1.0 / 65_536.0..=4096.0).contains(&max)
            || !(1.0..=67_108_864.0).contains(&total)
            || min < total / 262_144.0
        {
            return None;
        }
        let margin = total / 524_288.0;
        Some(Self {
            capacity: size,
            guard: (4e-6 * max * total) as f32,
            weights: Some(Bounds {
                margin: margin as f32,
                total_lower: (total - margin) as f32,
                floor: (min * 0.5) as f32,
            }),
        })
    }
}

// If a and r are the true in- and out-of-window weights, a winner's
// signed dip squared is at least coefficient * a * r [* r for L].
// A smaller coefficient can only cause extra exact checks. Cap large
// values and admit tiny incumbents without a positive threshold.
#[inline]
pub(super) fn coefficient<const LIKELIHOOD: bool>(best: f64, total: f64) -> f32 {
    let bound = if LIKELIHOOD {
        (2.0 * best) / (total * total)
    } else {
        (best * best) / total
    };
    const MIN_BOUND: f64 = 1.0 / ((1_u128 << 100) as f64);
    const MAX_BOUND: f64 = (1_u64 << 36) as f64;
    if bound < MIN_BOUND {
        0.0
    } else {
        (bound * (1.0 - 1.0 / 4096.0)).min(MAX_BOUND) as f32
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::bls::{search, Bin, Grid, Peak};

    fn supported() -> bool {
        super::super::available() && crate::timeseries_fp::supported()
    }

    #[test]
    fn exact_admission_boundaries() {
        let plan = |amp: f64, lo: f64, hi: f64, n: usize, widths: usize| {
            Plan::for_grid(&[amp, -amp], &[lo, hi], lo + hi, n, widths)
        };
        let min_amp: f64 = 1. / 65536.;
        let max_amp: f64 = 4096.;
        for amp in [min_amp, max_amp] {
            for (lo, hi) in [(0.25, 0.75), (1., 262143.), (256., 67108608.)] {
                let p = plan(amp, lo, hi, LIMIT, 4).unwrap();
                let bounds = p.weights.unwrap();
                assert_eq!(p.bytes(), LIMIT * 8);
                assert!(p.guard.is_normal());
                assert_eq!(bounds.floor, (lo / 2.) as f32);
                assert!(bounds.margin > 0.);
                assert!((bounds.total_lower as f64) < lo + hi);
            }
        }
        for amp in [
            0.0,
            f64::from_bits(min_amp.to_bits() - 1),
            f64::from_bits(max_amp.to_bits() + 1),
        ] {
            assert!(plan(amp, 2., 2., 32, 8).is_none());
        }
        for (lo, hi) in [(0.25, 0.74), (1., 262144.), (257., 67108608.)] {
            assert!(plan(1., lo, hi, 32, 4).is_none());
        }
        for (n, widths) in [(0, 4), (32, 3), (LIMIT + 1, 4)] {
            assert!(plan(1., 2., 3., n, widths).is_none());
        }
        assert!(plan(1., 1., 1., 32, 4).unwrap().weights.is_none());
        assert!(Plan::for_grid(
            &[1.; LIMIT + 1],
            &[2.; LIMIT + 1],
            ((LIMIT + 1) * 2) as f64,
            80,
            4
        )
        .is_none());
        assert_eq!(coefficient::<true>(1e-100, 1.), 0.);
        assert_eq!(coefficient::<false>(1e-100, 1.), 0.);
        assert_eq!(coefficient::<true>(1e100, 1.), 68_719_476_736.);
        assert_eq!(coefficient::<false>(1e100, 1.), 68_719_476_736.);
    }

    fn same(a: &Peak, b: &Peak) {
        let state = |p: &Peak| {
            (
                p.found,
                p.start,
                p.width,
                [p.score, p.log_like, p.depth, p.error].map(f64::to_bits),
            )
        };
        assert_eq!(state(a), state(b));
    }

    // Score every possible winner in the first two groups and the tail,
    // including an incumbent exactly one f64 ulp to either side.
    fn tails<const L: bool>() {
        for n in 2..=75 {
            for dip in 0..n {
                let mut y = vec![0.75; n];
                y[dip] = -0.75;
                let w: Vec<_> = (0..n)
                    .map(|j| [0.987654321, 1.0, 1.23456789, 1234.5][j % 4])
                    .collect();
                let mut bins = vec![Bin::default(); n + 1];
                for j in 0..n {
                    bins[j + 1] = Bin {
                        flux: bins[j].flux + y[j] * w[j],
                        weight: bins[j].weight + w[j],
                    };
                }
                let grid = Grid {
                    total_flux: bins[n].flux,
                    total_weight: bins[n].weight,
                    bins,
                };
                let plan = Plan::for_grid(&y, &w, grid.total_weight, n + 1, 4).unwrap();
                assert!(plan.weights.is_some());
                let mut screen = plan.allocate();
                // SAFETY: features and environment checked, initialized grid fits the plan.
                unsafe { screen.fill(&grid, n + 1) };
                let mut exact = Peak::default();
                for j in 0..n {
                    grid.consider::<L>(j, 1, &mut exact)
                }
                assert!(exact.found);
                assert_eq!(exact.start, dip);
                let v = exact.score.to_bits();
                for bits in [0, v - 1, v, v + 1] {
                    let prior = || Peak {
                        score: f64::from_bits(bits),
                        found: bits > 0,
                        width: 2,
                        start: 1,
                        ..Peak::default()
                    };
                    let (mut a, mut b) = (prior(), prior());
                    for j in 0..n {
                        grid.consider::<L>(j, 1, &mut a)
                    }
                    // SAFETY: same checked plan as the fill above.
                    unsafe { screen.scan::<L>(&grid, n + 1, 1, &mut b) };
                    same(&a, &b);
                }
            }
        }
    }

    #[test]
    fn every_lane_and_equal_incumbents() {
        if supported() {
            tails::<true>();
            tails::<false>();
        }
    }

    // The total and a prefix containing every sample can differ after
    // summation in different orders. In particular f32 can report zero
    // outside weight while f64 has a positive, eligible residual.
    fn near_total<const L: bool>() {
        let n = 32;
        let y: Vec<_> = (0..n)
            .map(|j| {
                if j == 0 {
                    -0.9
                } else if j < 16 {
                    12.
                } else {
                    -12.
                }
            })
            .collect();
        let mut w = vec![1.; n];
        w[0] = 1.0 - f64::EPSILON * 42.0;
        let total = w.iter().fold(0.0, |a, b| a + b);
        let total_flux = y.iter().zip(&w).fold(0.0, |a, (v, w)| a + v * w);
        let count = 2 * n + 1;
        let mut bins = vec![Bin::default(); count];
        // Reverse phase order. Beyond the last occupied bin leave a full
        // vector of empty positions so width n takes the SIMD branch.
        for i in 0..n {
            let j = n - i - 1;
            bins[i + 1] = Bin {
                weight: bins[i].weight + w[j],
                flux: bins[i].flux + y[j] * w[j],
            };
        }
        let end = bins[n];
        bins[n + 1..].fill(end);
        assert_eq!(total - end.weight, 16. * f64::EPSILON);
        assert_eq!(total as f32, end.weight as f32);
        let grid = Grid {
            total_weight: total,
            total_flux,
            bins,
        };
        let mut first = Peak::default();
        grid.consider::<L>(0, n, &mut first);
        assert!(first.found && first.depth > 4.);
        let mut screen = Plan::for_grid(&y, &w, total, count, 4).unwrap().allocate();
        // SAFETY: features checked and prefixes inside the admitted bounds.
        unsafe { screen.fill(&grid, count) };
        for width in 1..=n {
            let prior = || Peak {
                found: true,
                score: first.score / 2.,
                ..Peak::default()
            };
            let (mut a, mut b) = (prior(), prior());
            for j in 0..count - width {
                grid.consider::<L>(j, width, &mut a)
            }
            // SAFETY: width < count and this screen has just been filled.
            unsafe { screen.scan::<L>(&grid, count, width, &mut b) };
            same(&a, &b);
        }
    }

    #[test]
    fn residual_disappearing_in_binary32() {
        if supported() {
            near_total::<true>();
            near_total::<false>();
        }
    }

    #[test]
    fn weighted_cancellation_padding_and_tied_durations() {
        if !supported() {
            return;
        }
        check_orders::<true>();
        check_orders::<false>();
    }

    fn check_orders<const L: bool>() {
        for n in [32, 65, 317, 1024, 8192] {
            let t: Vec<_> = (0..n).map(|i| ((i * 977) % 4093) as f64 / 1024.).collect();
            for amp in [1. / 65536., 0.5, 4096.] {
                let next = f64::from_bits(f64::to_bits(amp) - 1);
                let weights: Vec<_> = (0..n).map(|i| [1.0, 2.0, 3.7, 5.0][i % 4]).collect();
                for values in [
                    [amp, next, amp, next],
                    [0., -amp, amp, -next],
                    [amp, amp, amp, amp],
                ] {
                    let y: Vec<_> = (0..n).map(|i| values[i % 4]).collect();
                    let periods = [
                        f64::from_bits(1.0f64.to_bits() + 1),
                        1.01,
                        2.,
                        2.,
                        4.1,
                        7.,
                        7.2,
                        7.9,
                    ];
                    let durations = [0.125, 1., 0.25, 0.125];
                    let run = |simd| {
                        search::<L, { cfg!(target_arch = "aarch64") }>(
                            &t, &y, &weights, &periods, &durations, 4, simd, 1,
                        )
                        .map(|(v, _)| {
                            v.map(|a| a.into_iter().map(f64::to_bits).collect::<Vec<_>>())
                        })
                    };
                    assert_eq!(run(true), run(false));
                }
            }
        }
    }
}
