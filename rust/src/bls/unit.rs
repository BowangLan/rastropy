//! Necessary conditions for a tie or improvement with either BLS objective.
//!
//! Only the accelerator's rejection test uses f32. Time, frequency, bin
//! assignment and the exact score are unchanged. See the error budget and
//! strict tie arguments in docs/benchmarks/{bls_screen,snr_screen,weighted_bls}/PROOF.md.
use super::{Grid, Peak};
#[cfg(target_arch = "x86_64")]
use std::arch::x86_64::*;

#[cfg(target_arch = "aarch64")]
mod arm;
#[cfg(all(target_arch = "x86_64", any(test, rastropy_bls_dense_trial)))]
mod dense;
mod weighted;
#[cfg(all(target_arch = "x86_64", rastropy_avx512_intrinsics))]
#[clippy::msrv = "1.89.0"]
pub(super) mod wide;

pub(super) fn available() -> bool {
    #[cfg(target_arch = "x86_64")]
    {
        is_x86_feature_detected!("avx2") && is_x86_feature_detected!("fma")
    }
    #[cfg(target_arch = "aarch64")]
    {
        std::arch::is_aarch64_feature_detected!("neon")
    }
}

const LIMIT: usize = 8192;

#[derive(Clone, Copy)]
pub(super) struct Plan {
    capacity: usize,
    guard: f32,
    weights: Option<weighted::Bounds>,
}

impl Plan {
    pub(super) fn new(y: &[f64], weights: &[f64], size: usize, widths: usize) -> Option<Self> {
        if !(1..=LIMIT).contains(&size)
            || y.len() > LIMIT
            || widths < 4
            || weights.iter().any(|&w| w != 1.0)
        {
            return None;
        }
        let max = y.iter().map(|v| v.abs()).fold(0.0, f64::max);
        if !(1e-8..=1e8).contains(&max) {
            return None;
        }
        Some(Self {
            capacity: size,
            guard: (4e-6 * max * y.len() as f64) as f32,
            weights: None,
        })
    }

    pub(super) fn bytes(self) -> usize {
        2 * self.capacity * std::mem::size_of::<f32>()
    }

    pub(super) fn allocate(self) -> Screen {
        Screen {
            dip: vec![0.0; self.capacity],
            count: vec![0.0; self.capacity],
            guard: self.guard,
            weights: self.weights,
            #[cfg(all(target_arch = "x86_64", rastropy_avx512_intrinsics))]
            // Only the weighted filter benefited on complete grids.
            // Folding and every duration must use the same selection.
            wide: self.weights.is_some() && wide::available(),
        }
    }
}

pub(super) struct Screen {
    dip: Vec<f32>,
    count: Vec<f32>,
    guard: f32,
    weights: Option<weighted::Bounds>,
    #[cfg(all(target_arch = "x86_64", rastropy_avx512_intrinsics))]
    pub(super) wide: bool,
}

// With a = inside count, r = N - a, depth D and guarded dip F,
// F >= D*a*r/N. A possible tie needs F² >= 2*best*a*r²/N² for
// likelihood, or F² >= best²*a*r/N for SNR, up to rounding.
// Avoid reciprocal-root estimates. A power-of-two margin covers the
// few rounded products. Tiny best scores need no positive threshold.
#[cfg(any(target_arch = "aarch64", rastropy_avx512_intrinsics))]
#[inline]
fn coefficient<const LIKELIHOOD: bool>(score: f64, total: f64) -> f32 {
    let value = if LIKELIHOOD {
        2.0 * score
    } else {
        score * score
    };
    if value < 1.0e-26 {
        return 0.0;
    }
    let denominator = if LIKELIHOOD { total * total } else { total };
    ((value / denominator) * (1.0 - 1.0 / 4096.0)) as f32
}

impl Screen {
    // Specialize once per width. The original unit-weight loop needs no
    // floating-point margins for the counts or branches on the weight mode.
    pub(super) unsafe fn scan<const LIKELIHOOD: bool>(
        &self,
        grid: &Grid,
        n: usize,
        width: usize,
        peak: &mut Peak,
    ) {
        // SAFETY: the caller requires the corresponding CPU features, a
        // populated dense trial, and 0 < width < n within both capacities.
        #[cfg(all(target_arch = "x86_64", rastropy_avx512_intrinsics))]
        if self.wide {
            // The worker also checked AVX-512F when it allocated this screen.
            return match self.weights {
                None => self.scan_wide::<LIKELIHOOD, false>(grid, n, width, peak),
                Some(_) => self.scan_wide::<LIKELIHOOD, true>(grid, n, width, peak),
            };
        }
        #[cfg(target_arch = "x86_64")]
        let width = std::iter::once(width);
        match self.weights {
            None => self.scan_impl::<LIKELIHOOD, false>(grid, n, width, peak),
            Some(_) => self.scan_impl::<LIKELIHOOD, true>(grid, n, width, peak),
        }
    }

    // The worker calls this once per dense trial after accumulating the
    // original binary64 prefixes in their original order.
    #[cfg_attr(target_arch = "x86_64", target_feature(enable = "avx2,fma"))]
    #[cfg_attr(target_arch = "aarch64", target_feature(enable = "neon"))]
    pub(super) unsafe fn fill(&mut self, grid: &Grid, n: usize) {
        let mean = grid.total_flux / grid.total_weight;
        for ((dip, count), p) in self.dip[..n]
            .iter_mut()
            .zip(&mut self.count[..n])
            .zip(&grid.bins[..n])
        {
            *dip = mean.mul_add(p.weight, -p.flux) as f32;
            *count = p.weight as f32;
        }
    }

    // Precondition: admitted weights, fill completed for this grid, AVX2 + FMA.
    #[cfg(target_arch = "x86_64")]
    #[target_feature(enable = "avx2,fma")]
    unsafe fn scan_impl<const LIKELIHOOD: bool, const WEIGHTED: bool>(
        &self,
        grid: &Grid,
        n: usize,
        widths: impl Iterator<Item = usize>,
        peak: &mut Peak,
    ) {
        let w = grid.total_weight;
        let wf = _mm256_set1_ps(w as f32);
        let guard = _mm256_set1_ps(self.guard);
        let bounds = self.weights.unwrap_or_default();
        let floor = _mm256_set1_ps(bounds.floor);
        let margin = _mm256_set1_ps(bounds.margin);
        let total_lower = _mm256_set1_ps(bounds.total_lower);
        let scale = if LIKELIHOOD {
            (std::f64::consts::SQRT_2 * 0.999) / w
        } else {
            0.999 / w.sqrt()
        };
        let target = |score: f64| {
            _mm256_set1_ps(if WEIGHTED {
                weighted::coefficient::<LIKELIHOOD>(score, w)
            } else if score < 1e-32 {
                0.0
            } else if LIKELIHOOD {
                (score.sqrt() * scale) as f32
            } else {
                (score * scale) as f32
            })
        };
        // Slicing makes capacity checks explicit before any vector loads.
        let d = self.dip[..n].as_ptr();
        let c = self.count[..n].as_ptr();
        for width in widths {
            // The masked or scalar tail of the previous width may have improved the peak.
            let mut b = target(peak.score);
            // SAFETY: starts i through i+7 and their ends are inside the
            // slices above. Every call below has i + 8 <= n - width.
            let screen = |i: usize, b: __m256| {
                let delta =
                    _mm256_sub_ps(_mm256_loadu_ps(d.add(i + width)), _mm256_loadu_ps(d.add(i)));
                let a = _mm256_sub_ps(_mm256_loadu_ps(c.add(i + width)), _mm256_loadu_ps(c.add(i)));
                let diff = _mm256_add_ps(delta, guard);
                if WEIGHTED {
                    let inside = _mm256_max_ps(_mm256_sub_ps(a, margin), floor);
                    let outside = _mm256_max_ps(_mm256_sub_ps(total_lower, a), _mm256_setzero_ps());
                    let q = _mm256_mul_ps(inside, outside);
                    let factor = if LIKELIHOOD {
                        _mm256_mul_ps(q, outside)
                    } else {
                        q
                    };
                    let abs = _mm256_andnot_ps(_mm256_set1_ps(-0.0), diff);
                    let left = _mm256_mul_ps(diff, abs);
                    return _mm256_cmp_ps::<_CMP_GE_OQ>(left, _mm256_mul_ps(factor, b));
                }
                let rest = _mm256_sub_ps(wf, a);
                // For a valid window a * rest <= N²/4 <= 2^24, so this
                // product of integer counts is exact in f32. With the SNR
                // objective the guarded dip divided by sqrt(a * rest)
                // bounds the score divided by sqrt(N) from above, before
                // the rsqrt approximation. The target includes its margin.
                let count = if LIKELIHOOD {
                    a
                } else {
                    _mm256_mul_ps(a, rest)
                };
                // Avoid invalid reciprocal roots on empty or overfull
                // windows. The binary64 scorer rejects them independently.
                let positive = _mm256_max_ps(count, _mm256_set1_ps(1.0));
                let left = _mm256_mul_ps(diff, _mm256_rsqrt_ps(positive));
                let right = if LIKELIHOOD {
                    _mm256_mul_ps(rest, b)
                } else {
                    b
                };
                _mm256_cmp_ps::<_CMP_GE_OQ>(left, right)
            };
            let visit = |i: usize, mut bits: u32, peak: &mut Peak| {
                while bits != 0 {
                    grid.consider::<LIKELIHOOD>(i + bits.trailing_zeros() as usize, width, peak);
                    bits &= bits - 1;
                }
            };
            let mut i = 0;
            let last = n - width;
            while i + 32 <= last {
                // Most groups contain no candidate. Check one combined mask
                // before transferring individual masks to scalar registers.
                let a0 = screen(i, b);
                let a1 = screen(i + 8, b);
                let a2 = screen(i + 16, b);
                let a3 = screen(i + 24, b);
                let any = _mm256_or_ps(_mm256_or_ps(a0, a1), _mm256_or_ps(a2, a3));
                if _mm256_movemask_ps(any) != 0 {
                    let bits = _mm256_movemask_ps(a0) as u32
                        | ((_mm256_movemask_ps(a1) as u32) << 8)
                        | ((_mm256_movemask_ps(a2) as u32) << 16)
                        | ((_mm256_movemask_ps(a3) as u32) << 24);
                    let old = peak.score;
                    visit(i, bits, peak);
                    if peak.score > old {
                        b = target(peak.score);
                    }
                }
                i += 32;
            }
            while i + 8 <= last {
                let bits = _mm256_movemask_ps(screen(i, b)) as u32;
                if bits != 0 {
                    let old = peak.score;
                    visit(i, bits, peak);
                    if peak.score > old {
                        b = target(peak.score);
                    }
                }
                i += 8;
            }
            if i < last && last >= 8 {
                // Reuse the last full vector, ignoring starts already scored.
                let at = last - 8;
                let keep = 255u32 << (i - at);
                visit(at, _mm256_movemask_ps(screen(at, b)) as u32 & keep, peak);
            } else {
                for j in i..last {
                    grid.consider::<LIKELIHOOD>(j, width, peak);
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::bls::{search, Bin};

    fn supported() -> bool {
        available() && crate::timeseries_fp::supported()
    }

    #[cfg(any(target_arch = "aarch64", rastropy_avx512_intrinsics))]
    #[test]
    fn small_thresholds_counts_and_both_score_bounds() {
        assert_eq!(coefficient::<true>(1e-28, 8192.0), 0.0);
        assert_eq!(coefficient::<false>(1e-14, 8192.0), 0.0);
        for n in [2, 3, 17, 144, 1025, 8191, 8192] {
            for inside in 1..n {
                let (w, r) = (inside as f64, (n - inside) as f64);
                let q = w * r;
                let total = n as f64;
                assert_eq!(((w as f32) * (r as f32)) as f64, q);
                for depth in [0.0, 1e-165, 1e-28, 1e-14, 1e-10, 0.5, 2.0, 1.2e13] {
                    let minimum = (depth * q / total + 2e-14) as f32;
                    let power = 0.5 * w * depth * depth;
                    let snr = depth / (1. / w + 1. / r).sqrt();
                    let cut_l = coefficient::<true>(power, total) * ((q as f32) * (r as f32));
                    let cut_s = coefficient::<false>(snr, total) * (q as f32);
                    for cut in [cut_l, cut_s] {
                        assert!(cut == 0.0 || cut.is_normal());
                        assert!(cut <= minimum * minimum);
                    }
                }
            }
        }
    }

    #[test]
    fn plan_bounds_and_storage() {
        for max in [1e-8, 1.0, 1e8] {
            let plan = Plan::new(&[-max; LIMIT], &[1.; LIMIT], LIMIT, 4).unwrap();
            assert_eq!(plan.bytes(), LIMIT * 8);
            assert!(plan.guard.is_normal());
        }
        for (n, m, amp, unit, widths) in [
            (LIMIT + 1, LIMIT, 1., 1., 4),
            (LIMIT, LIMIT + 1, 1., 1., 4),
            (32, 0, 1., 1., 4),
            (32, 200, 0., 1., 4),
            (32, 200, 1e-9, 1., 4),
            (32, 200, 1.1e8, 1., 4),
            (32, 200, 1., 1. + f64::EPSILON, 4),
            (32, 200, 1., 1., 3),
        ] {
            assert!(Plan::new(&vec![amp; n], &vec![unit; n], m, widths).is_none());
        }
    }

    #[cfg(target_arch = "x86_64")]
    #[test]
    fn check_processor_error_on_all_counts_and_count_products() {
        if !supported() {
            return;
        }
        // This includes 3N, every valid w * (N - w), and the clamp to 1.
        let maximum = LIMIT * LIMIT / 4;
        assert_eq!(maximum, 1 << 24);
        let tolerance = 1.5_f64 / 4096.;
        let lower = (1. - tolerance).powi(2);
        let upper = (1. + tolerance).powi(2);
        for i in (1..=maximum).step_by(8) {
            let a = std::array::from_fn::<_, 8, _>(|k| (i + k) as f32);
            let mut b = [0f32; 8];
            // SAFETY: AVX2 checked above and both buffers have eight lanes.
            unsafe {
                _mm256_storeu_ps(b.as_mut_ptr(), _mm256_rsqrt_ps(_mm256_loadu_ps(a.as_ptr())));
            }
            for (x, inv) in a.into_iter().zip(b) {
                // The square of a binary32 number is exact in binary64.
                // Both squared limits are dyadic and exactly representable.
                // Strict comparisons leave room for the final multiplication.
                let square = f64::from(inv) * f64::from(inv) * f64::from(x);
                assert!(inv > 0.0 && lower < square && square < upper, "{x} {inv}");
            }
        }
    }

    fn equal(a: &Peak, b: &Peak) {
        assert_eq!(a.found, b.found);
        assert_eq!((a.start, a.width), (b.start, b.width));
        let bits = |p: &Peak| [p.score, p.log_like, p.depth, p.error].map(f64::to_bits);
        assert_eq!(bits(a), bits(b));
    }

    #[test]
    fn each_tail_lane_and_score_boundary_preserves_first_winner() {
        if !supported() {
            return;
        }
        compare_tails::<true>();
        compare_tails::<false>();
    }

    fn compare_tails<const LIKELIHOOD: bool>() {
        for count in 2..=74 {
            let n = count - 1;
            for winner in 0..n {
                let mut flux = vec![1.; n];
                flux[winner] = -1.;
                let plan = Plan::new(&flux, &vec![1.; n], count, 4).unwrap();
                let mut screen = plan.allocate();
                let mut bins = vec![Bin::default(); count];
                for (i, y) in flux.into_iter().enumerate() {
                    bins[i + 1] = Bin {
                        flux: bins[i].flux + y,
                        weight: (i + 1) as f64,
                    };
                }
                let grid = Grid {
                    total_flux: bins[n].flux,
                    total_weight: n as f64,
                    bins,
                };
                let mut exact = Peak::default();
                for i in 0..n {
                    grid.consider::<LIKELIHOOD>(i, 1, &mut exact);
                }
                if n == 1 {
                    assert!(!exact.found);
                } else {
                    assert_eq!(exact.start, winner);
                }
                let top = exact.score.to_bits();
                for value in [
                    0.,
                    1e-33,
                    1e-32,
                    f64::from_bits(top.saturating_sub(1)),
                    exact.score,
                    f64::from_bits(top + 1),
                ] {
                    let prior = || Peak {
                        score: value,
                        found: value > 0.,
                        width: 111,
                        start: 112,
                        ..Peak::default()
                    };
                    let (mut a, mut b) = (prior(), prior());
                    for i in 0..n {
                        grid.consider::<LIKELIHOOD>(i, 1, &mut a);
                    }
                    // SAFETY: supported features and populated unit-weight prefixes.
                    unsafe {
                        screen.fill(&grid, count);
                        screen.scan::<LIKELIHOOD>(&grid, count, 1, &mut b);
                    }
                    equal(&a, &b);
                }
            }
        }
    }

    #[test]
    fn assert_exact_for_cancellation_empty_bins_and_forward_padding() {
        if !supported() {
            return;
        }
        compare_padding::<true>();
        compare_padding::<false>();
    }

    fn compare_padding<const LIKELIHOOD: bool>() {
        for n in [32, 33, 67, 194, 513, 1024, 8192] {
            let t: Vec<_> = (0..n).map(|j| ((j * 97) % 4099) as f64 / 4096.).collect();
            let w = vec![1.; n];
            for center in [1e-8_f64, 1., 1e8] {
                let down = f64::from_bits(center.to_bits() - 1);
                let make = |mode| {
                    (0..n)
                        .map(|i| match mode {
                            0 => center,
                            1 if i % 9 == 0 => down,
                            1 => center,
                            2 if i == n / 2 => center,
                            2 if i == n / 2 + 1 => -center,
                            2 => f64::from_bits((i % 7) as u64),
                            _ => [-center, -down, center, down, 0.][i % 5],
                        })
                        .collect::<Vec<_>>()
                };
                for signal in 0..4 {
                    let y = make(signal);
                    for pad in [1, 2, 8, 13, 64] {
                        let p = [
                            0.25000000000000006,
                            0.26,
                            0.375,
                            0.5,
                            0.99,
                            1.,
                            1.0000000000000002,
                            1.,
                        ];
                        let d = [0.25, 0.1, 0.125, 0.125, 0.24999];
                        let run = |simd| {
                            const FUSED: bool = cfg!(target_arch = "aarch64");
                            search::<LIKELIHOOD, FUSED>(&t, &y, &w, &p, &d, pad, simd, 1).map(
                                |(a, _)| {
                                    a.map(|v| v.into_iter().map(f64::to_bits).collect::<Vec<_>>())
                                },
                            )
                        };
                        assert_eq!(
                            run(true),
                            run(false),
                            "likelihood={LIKELIHOOD} n={n} scale={center} case={signal} pad={pad}"
                        );
                    }
                }
            }
        }
    }
}
