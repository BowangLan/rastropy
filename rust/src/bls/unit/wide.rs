//! AVX-512F implementation for the guarded, weighted dense BLS path.
//! The fold and the scoring arithmetic use binary64. The rejection step
//! uses the signed-square bound shared with the ARM64 implementation.
use super::{coefficient, weighted, Grid, Peak, Screen};
use crate::bls::{fold_scalar, Bin};
use std::arch::x86_64::*;

// Plan::allocate admits only the weighted screen. The folding function
// also needs AVX2, and the screen retains the existing FMA precondition.
// The measurement build adds a counter without changing this decision.
pub(super) fn available() -> bool {
    super::available() && is_x86_feature_detected!("avx512f")
}

impl Screen {
    // Precondition: admitted weights, fill for this trial, 0 < width < n,
    // AVX-512F available. Only the cheap rejection step is vectorized.
    #[target_feature(enable = "avx512f")]
    pub(super) unsafe fn scan_wide<const LIKELIHOOD: bool, const WEIGHTED: bool>(
        &self,
        grid: &Grid,
        n: usize,
        width: usize,
        peak: &mut Peak,
    ) {
        let total = grid.total_weight;
        let wf = _mm512_set1_ps(total as f32);
        let guard = _mm512_set1_ps(self.guard);
        let bounds = self.weights.unwrap_or_default();
        let floor = _mm512_set1_ps(bounds.floor);
        let margin = _mm512_set1_ps(bounds.margin);
        let lower = _mm512_set1_ps(bounds.total_lower);
        let target = |score| {
            _mm512_set1_ps(if WEIGHTED {
                weighted::coefficient::<LIKELIHOOD>(score, total)
            } else {
                coefficient::<LIKELIHOOD>(score, total)
            })
        };
        let d = self.dip[..n].as_ptr();
        let c = self.count[..n].as_ptr();
        // SAFETY: every call has i + 16 <= n - width. Even the
        // rightmost unaligned 16-element load fits the checked slice.
        let mask = |i: usize, bound| {
            let delta = _mm512_sub_ps(_mm512_loadu_ps(d.add(i + width)), _mm512_loadu_ps(d.add(i)));
            let a = _mm512_sub_ps(_mm512_loadu_ps(c.add(i + width)), _mm512_loadu_ps(c.add(i)));
            let (inside, outside) = if WEIGHTED {
                (
                    _mm512_max_ps(_mm512_sub_ps(a, margin), floor),
                    _mm512_max_ps(_mm512_sub_ps(lower, a), _mm512_setzero_ps()),
                )
            } else {
                (a, _mm512_sub_ps(wf, a))
            };
            let q = _mm512_mul_ps(inside, outside);
            let factor = if LIKELIHOOD {
                _mm512_mul_ps(q, outside)
            } else {
                q
            };
            let factor = if WEIGHTED {
                factor
            } else {
                _mm512_max_ps(factor, _mm512_set1_ps(1.))
            };
            let diff = _mm512_add_ps(delta, guard);
            let left = _mm512_mul_ps(diff, _mm512_abs_ps(diff));
            let right = _mm512_mul_ps(factor, bound);
            u32::from(_mm512_cmp_ps_mask::<_CMP_GE_OQ>(left, right))
        };
        let visit = |i: usize, mut bits: u32, best: &mut Peak| {
            while bits != 0 {
                grid.consider::<LIKELIHOOD>(i + bits.trailing_zeros() as usize, width, best);
                bits &= bits - 1;
            }
        };
        let last = n - width;
        let mut i = 0;
        let mut threshold = target(peak.score);
        while i + 32 <= last {
            let bits = mask(i, threshold) | (mask(i + 16, threshold) << 16);
            if bits != 0 {
                let old = peak.score;
                visit(i, bits, peak);
                if peak.score > old {
                    threshold = target(peak.score);
                }
            }
            i += 32;
        }
        if i + 16 <= last {
            let bits = mask(i, threshold);
            if bits != 0 {
                visit(i, bits, peak);
                threshold = target(peak.score);
            }
            i += 16;
        }
        if i < last && last >= 16 {
            // Reuse a full vector ending exactly at last. Discard previously
            // visited starts. The low surviving bit now corresponds to i.
            let at = last - 16;
            visit(i, mask(at, threshold) >> (i - at), peak);
        } else {
            for j in i..last {
                grid.consider::<LIKELIHOOD>(j, width, peak);
            }
        }
    }
}

// The reciprocal bracket covers the two divisions in a phase fold.
// Preserve the separate rounded period product and subtraction used on x86.
#[target_feature(enable = "avx512f,avx2")]
pub(in crate::bls) unsafe fn accumulate(
    times: &[f64],
    period: f64,
    step: f64,
    weighted: &[Bin],
    bins: &mut [Bin],
) -> Option<()> {
    const W: usize = 8;
    let p = _mm512_set1_pd(period);
    let delta = _mm512_set1_pd(step);
    let bracket = |d: f64| {
        let v = 1.0 / d;
        const MARGIN: f64 = 1.0 / (1_u64 << 49) as f64;
        (
            _mm512_set1_pd(v * (1.0 - MARGIN)),
            _mm512_set1_pd(v * (1.0 + MARGIN)),
        )
    };
    let (low, high) = bracket(period);
    let (bin_low, bin_high) = bracket(step);
    let floor = |x| _mm512_roundscale_pd::<_MM_FROUND_TO_NEG_INF>(x);
    let mut indices = [0_i32; W];
    let (groups, tail) = times.as_chunks::<W>();
    let (samples, rest) = weighted.as_chunks::<W>();
    for (x, values) in groups.iter().zip(samples) {
        // SAFETY: x and indices have exactly eight elements. Unaligned
        // loads and stores do not impose any additional alignment requirement.
        let x = _mm512_loadu_pd(x.as_ptr());
        let c = floor(_mm512_mul_pd(x, low));
        let crossed = _mm512_cmp_pd_mask::<_CMP_GE_OQ>(
            _mm512_mul_pd(x, high),
            _mm512_add_pd(c, _mm512_set1_pd(1.0)),
        );
        let phase = _mm512_sub_pd(x, _mm512_mul_pd(p, c));
        let a = _mm512_cvttpd_epi32(_mm512_mul_pd(phase, bin_low));
        let b = _mm512_cvttpd_epi32(_mm512_mul_pd(phase, bin_high));
        let same = _mm256_movemask_epi8(_mm256_cmpeq_epi32(a, b));
        let ids = if crossed == 0 && same == -1 {
            a
        } else {
            // Replay the entire group for a cycle or bin ambiguity.
            let exact = floor(_mm512_div_pd(x, p));
            let phase = _mm512_sub_pd(x, _mm512_mul_pd(p, exact));
            _mm512_cvttpd_epi32(_mm512_div_pd(phase, delta))
        };
        _mm256_storeu_si256(indices.as_mut_ptr().cast(), ids);
        for (id, sample) in indices.into_iter().zip(values) {
            bins.get_mut(id as u32 as usize + 1)?.add(sample);
        }
    }
    // Fewer than eight samples remain. Preserve the input order, including
    // repeated times that land in a bin accumulated by an earlier vector.
    fold_scalar::<false>(tail, period, step, &mut indices);
    for (id, sample) in indices.into_iter().zip(rest) {
        bins.get_mut(id as u32 as usize + 1)?.add(sample);
    }
    Some(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::bls::unit::Plan;
    use crate::bls::{accumulate as add_narrow, search};

    fn hardware() -> bool {
        let ok = available() && crate::timeseries_fp::supported();
        if std::env::var_os("RASTROPY_REQUIRE_BLS_AVX512").is_some() {
            assert!(ok, "qualification requires physical AVX-512F support");
        }
        ok
    }

    fn bits(v: &Bin) -> [u64; 2] {
        [v.flux.to_bits(), v.weight.to_bits()]
    }

    #[test]
    fn weighted_dispatch_only() {
        let capable = available();
        let y = [1.0; 64];
        for base in [1.0, 1.0 + f64::EPSILON, 0.25, 100.0] {
            for index in [None, Some(0), Some(1), Some(63)] {
                let mut w = [base; 64];
                if let Some(i) = index {
                    w.fill(1.0);
                    w[i] = base;
                }
                let plan = Plan::for_grid(&y, &w, w.iter().sum(), 256, 4).unwrap();
                let expected = base != 1.0;
                assert_eq!(plan.weights.is_some(), expected);
                assert_eq!(plan.allocate().wide, expected && capable);
            }
        }
        let mut w = [2.0; 64];
        w[63] = 1.0e-8;
        assert!(Plan::for_grid(&y, &w, w.iter().sum(), 256, 4).is_none());
        assert!(Plan::for_grid(&y, &[2.0; 64], 128.0, 256, 3).is_none());
        assert!(Plan::for_grid(&y, &[2.0; 64], 128.0, 8193, 4).is_none());
    }

    #[test]
    fn exact_bins_at_ulp_neighbors_cycles_and_all_tails() {
        if !hardware() {
            return;
        }
        for (p, step) in [
            (1.00000000001e-6, 1e-6 / 64.0),
            (0.004, 0.00005),
            (0.042707752997, 0.00005),
            (0.1, 0.00005),
            (8.0, 1. / 1023.0),
            (3e8, 1e6),
        ] {
            let n = f64::ceil(p / step) as usize + 65;
            let mut times = vec![0., -0., f64::from_bits(1), f64::MIN_POSITIVE, 1e7];
            for k in [0., 1., 77., 4096., 1e7, 1e12] {
                for j in 0..=160 {
                    let t = k * p + j as f64 * step;
                    if t > 0. && t < 1e7 {
                        times.extend([
                            f64::from_bits(t.to_bits() - 1),
                            t,
                            f64::from_bits(t.to_bits() + 1),
                        ]);
                    }
                }
            }
            // Distinct values, cancellations, and collisions across groups.
            let values: Vec<_> = (0..times.len())
                .map(|i| Bin {
                    weight: 1. + (i as f64).sqrt(),
                    flux: [-1e8, 1e-10, 1e8, -2.5, -0., 3.7, 1e-17][i % 7],
                })
                .collect();
            for start in 0..8 {
                let t = &times[start..];
                let w = &values[start..];
                let mut ids = vec![0; t.len()];
                fold_scalar::<false>(t, p, step, &mut ids);
                let mut expected = vec![Bin::default(); n];
                for (&id, value) in ids.iter().zip(w) {
                    expected[1 + id as usize].add(value);
                }
                let mut narrow = vec![Bin::default(); n];
                let mut wide = vec![Bin::default(); n];
                // SAFETY: hardware checked. Matching validated lengths and steps.
                unsafe {
                    add_narrow(t, p, step, w, &mut narrow).unwrap();
                    accumulate(t, p, step, w, &mut wide).unwrap();
                }
                for (index, bin) in expected.iter().enumerate() {
                    assert_eq!(bits(bin), bits(&narrow[index]));
                    assert_eq!(bits(bin), bits(&wide[index]));
                }
            }
        }
    }

    fn check<const LIKE: bool>(n: usize, weighted: bool) {
        let mut w = vec![1.0; n];
        if weighted {
            for (i, v) in w.iter_mut().enumerate() {
                *v = 0.8 + (i % 13) as f64 / 3.0;
            }
        }
        let total_weight = w.iter().sum();
        let mut bins = vec![Bin::default(); n + 1];
        let mut y = vec![1.; n];
        for winner in 0..n {
            y[winner] = -1.;
            let plan = Plan::for_grid(&y, &w, total_weight, n + 1, 4).unwrap();
            assert_eq!(plan.weights.is_some(), weighted);
            let mut screen = plan.allocate();
            assert_eq!(screen.wide, weighted);
            for i in 0..n {
                bins[i + 1] = bins[i];
                bins[i + 1].add(&Bin::sample::<false>(y[i], w[i]));
            }
            let grid = Grid {
                total_weight,
                total_flux: bins[n].flux,
                bins,
            };
            let mut a = Peak::default();
            let mut b = Peak::default();
            let mut c = Peak::default();
            // SAFETY: the test has checked both vector features. Use
            // the same populated grid for all three scans.
            unsafe { screen.fill(&grid, n + 1) };
            for width in [1, n / 2, 3, 1, n - 1] {
                for i in 0..=n - width {
                    grid.consider::<LIKE>(i, width, &mut a);
                }
                unsafe {
                    screen.wide = false;
                    screen.scan::<LIKE>(&grid, n + 1, width, &mut b);
                    screen.wide = true;
                    screen.scan::<LIKE>(&grid, n + 1, width, &mut c);
                }
                for got in [&b, &c] {
                    assert_eq!(
                        (a.found, a.start, a.width),
                        (got.found, got.start, got.width)
                    );
                    let values =
                        |v: &Peak| [v.score, v.log_like, v.depth, v.error].map(f64::to_bits);
                    assert_eq!(values(&a), values(got));
                }
            }
            bins = grid.bins;
            y[winner] = 1.;
        }
    }

    #[test]
    fn every_start_in_full_masks_and_overlapping_tails() {
        if !hardware() {
            return;
        }
        for n in 3..=97 {
            for weighted in [false, true] {
                check::<true>(n, weighted);
                check::<false>(n, weighted);
            }
        }
    }

    #[test]
    fn period_order_collisions_and_worker_boundaries() {
        if !hardware() {
            return;
        }
        let periods: Vec<f64> = (0..2041)
            .map(|i| [0.004, 0.0074, 0.039, 0.42, 0.041, 0.012][i % 6])
            .collect();
        let durations = [0.0009, 0.0005, 0.002, 0.0005, 0.0017, 0.0006];
        for n in [231, 240, 257, 491] {
            // 491 × 2041 passes the million-item threshold on multicore hosts.
            let periods = &periods[..if n == 491 { 2041 } else { 173 }];
            let t: Vec<f64> = (0..n).map(|i| ((i * 53) % 181) as f64 * 0.01).collect();
            let y: Vec<f64> = (0..n).map(|i| ((i * 17) % 59) as f64 / 31.0 - 1.).collect();
            for w in [
                vec![1.; n],
                (0..n).map(|i| 1. + (i % 19) as f64 / 10.).collect(),
            ] {
                for like in [true, false] {
                    let run = |vector, workers| {
                        let (out, _) = if like {
                            search::<true, false>(
                                &t, &y, &w, periods, &durations, 10, vector, workers,
                            )
                        } else {
                            search::<false, false>(
                                &t, &y, &w, periods, &durations, 10, vector, workers,
                            )
                        }
                        .unwrap();
                        out.map(|v| v.into_iter().map(f64::to_bits).collect::<Vec<_>>())
                    };
                    let scalar = run(false, 1);
                    assert_eq!(run(true, 1), scalar);
                    assert_eq!(run(true, 3), scalar);
                }
            }
        }
    }
}
