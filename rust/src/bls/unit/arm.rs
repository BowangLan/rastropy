//! A one-sided NEON filter for the ARM64 Astropy wheels.
//! Preserve their fused fold and exact score. Only reject windows whose
//! guarded squared dip cannot tie the current best (see arm_bls/PROOF.md).
use super::{coefficient, weighted, Grid, Peak, Screen};
use std::arch::aarch64::*;

impl Screen {
    // Precondition: NEON, admitted weights, fill completed for this dense
    // period, and 0 < width < n <= both scratch capacities.
    #[target_feature(enable = "neon")]
    pub(super) unsafe fn scan_impl<const LIKELIHOOD: bool, const WEIGHTED: bool>(
        &self,
        grid: &Grid,
        n: usize,
        width: usize,
        peak: &mut Peak,
    ) {
        let total = grid.total_weight;
        let wf = vdupq_n_f32(total as f32);
        let guard = vdupq_n_f32(self.guard);
        let bounds = self.weights.unwrap_or_default();
        let floor = vdupq_n_f32(bounds.floor);
        let margin = vdupq_n_f32(bounds.margin);
        let total_lower = vdupq_n_f32(bounds.total_lower);
        let target = |score| {
            vdupq_n_f32(if WEIGHTED {
                weighted::coefficient::<LIKELIHOOD>(score, total)
            } else {
                coefficient::<LIKELIHOOD>(score, total)
            })
        };
        let mut threshold = target(peak.score);
        let d = self.dip[..n].as_ptr();
        let c = self.count[..n].as_ptr();

        // SAFETY: each caller below ensures i + 4 <= n - width, so
        // both unaligned four-element loads are within each slice.
        let mask = |i: usize, bound| {
            let delta = vsubq_f32(vld1q_f32(d.add(i + width)), vld1q_f32(d.add(i)));
            let a = vsubq_f32(vld1q_f32(c.add(i + width)), vld1q_f32(c.add(i)));
            let (a, rest) = if WEIGHTED {
                (
                    vmaxq_f32(vsubq_f32(a, margin), floor),
                    vmaxq_f32(vsubq_f32(total_lower, a), vdupq_n_f32(0.0)),
                )
            } else {
                (a, vsubq_f32(wf, a))
            };
            let q = vmulq_f32(a, rest);
            let factor = if LIKELIHOOD { vmulq_f32(q, rest) } else { q };
            let lower = if WEIGHTED {
                factor
            } else {
                vmaxq_f32(factor, vdupq_n_f32(1.0))
            };
            let right = vmulq_f32(lower, bound);
            let diff = vaddq_f32(delta, guard);
            // Keep the sign so a brightening cannot look like a large dip.
            vcgeq_f32(vmulq_f32(diff, vabsq_f32(diff)), right)
        };

        // SAFETY: the constant array supplies four u32 lanes. Give
        // every comparison its own bit, ordered by window start.
        let weights = vld1q_u32([1, 2, 4, 8].as_ptr());
        let pack = |lanes| vandq_u32(lanes, weights);
        let visit = |i: usize, mut bits: u32, best: &mut Peak| {
            while bits != 0 {
                grid.consider::<LIKELIHOOD>(i + bits.trailing_zeros() as usize, width, best);
                bits &= bits - 1;
            }
        };
        let last = n - width;
        let mut i = 0;
        while i + 16 <= last {
            let a = mask(i, threshold);
            let b = mask(i + 4, threshold);
            let c = mask(i + 8, threshold);
            let d = mask(i + 12, threshold);
            let any = vorrq_u32(vorrq_u32(a, b), vorrq_u32(c, d));
            if vmaxvq_u32(any) != 0 {
                let low = vorrq_u32(pack(a), vshlq_n_u32::<4>(pack(b)));
                let high = vorrq_u32(pack(c), vshlq_n_u32::<4>(pack(d)));
                let bits = vaddvq_u32(vorrq_u32(low, vshlq_n_u32::<8>(high)));
                let old = peak.score;
                visit(i, bits, peak);
                if peak.score > old {
                    threshold = target(peak.score);
                }
            }
            i += 16;
        }
        while i + 4 <= last {
            let bits = vaddvq_u32(pack(mask(i, threshold)));
            if bits != 0 {
                visit(i, bits, peak);
                threshold = target(peak.score);
            }
            i += 4;
        }
        for start in i..last {
            grid.consider::<LIKELIHOOD>(start, width, peak);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::bls::unit::{available, Plan};
    use crate::bls::{search, Bin};

    #[test]
    fn ordered_lanes_with_repeated_equal_and_empty_windows() {
        if !available() || !crate::timeseries_fp::supported() {
            return;
        }
        for n in [3, 4, 5, 15, 16, 17, 31, 32, 33, 64, 73] {
            for gap in 1..=4 {
                let count = n * gap + 1;
                let flux: Vec<f64> = (0..n)
                    .map(|i| if i % 3 == 2 { -2.0 } else { 1.0 })
                    .collect();
                let mut screen = Plan::new(&flux, &vec![1.; n], count, 4).unwrap().allocate();
                let mut bins = vec![Bin::default(); count];
                for i in 1..count {
                    bins[i] = bins[i - 1];
                    if i % gap == 0 {
                        bins[i].weight += 1.0;
                        bins[i].flux += flux[i / gap - 1];
                    }
                }
                let grid = Grid {
                    total_flux: bins[count - 1].flux,
                    total_weight: n as f64,
                    bins,
                };
                // SAFETY: NEON is available, the plan has room for every prefix.
                unsafe { screen.fill(&grid, count) };
                for width in 1..count {
                    for snr in [false, true] {
                        let mut literal = Peak::default();
                        let mut screened = Peak::default();
                        for i in 0..count - width {
                            if snr {
                                grid.consider::<false>(i, width, &mut literal)
                            } else {
                                grid.consider::<true>(i, width, &mut literal)
                            }
                        }
                        // SAFETY: NEON, populated unit-weight grid, legal width.
                        unsafe {
                            if snr {
                                screen.scan::<false>(&grid, count, width, &mut screened)
                            } else {
                                screen.scan::<true>(&grid, count, width, &mut screened)
                            }
                        }
                        assert_eq!(literal.found, screened.found);
                        assert_eq!(literal.start, screened.start);
                        assert_eq!(literal.score.to_bits(), screened.score.to_bits());
                    }
                }
            }
        }
    }

    #[test]
    fn interleaved_dense_and_sparse_grids_retain_fused_results() {
        if !available() || !crate::timeseries_fp::supported() {
            return;
        }
        // Both sides of the sparse split. Near-integer period ratios
        // exercise period subtraction before the prefilter sees a prefix.
        let p = [0.03, 0.5, 0.09000000000000001, 1.0, 0.11, 0.375, 1.5, 0.9];
        let widths = [0.001, 0.003, 0.006, 0.004, 0.001, 0.009];
        let mut t: Vec<_> = (0..65).map(|j| (j % 32) as f64 / 32.).collect();
        t[29] = 0.501;
        for i in 1..17 {
            let y: Vec<f64> = (0..t.len())
                .map(|j| ((j * 137 + i * 19) % 31) as f64 - 15.)
                .collect();
            let run = |enabled, likelihood| {
                let out = if likelihood {
                    search::<true, true>(&t, &y, &[1.; 65], &p, &widths, 2, enabled, 1)
                } else {
                    search::<false, true>(&t, &y, &[1.; 65], &p, &widths, 2, enabled, 1)
                };
                out.map(|(a, _)| a.map(|v| v.into_iter().map(f64::to_bits).collect::<Vec<_>>()))
            };
            for likelihood in [true, false] {
                let actual = run(true, likelihood);
                assert!(actual.is_some());
                assert_eq!(actual, run(false, likelihood));
            }
        }
    }
}
