//! Necessary condition for an equal or better unweighted likelihood.
//!
//! Only the accelerator's rejection test uses f32. Time, frequency, bin
//! assignment and the exact score are unchanged. See the error budget and
//! strict tie argument in docs/benchmarks/bls_screen/PROOF.md.
use super::{Grid, Peak};
use std::arch::x86_64::*;

const LIMIT: usize = 8192;

#[derive(Clone, Copy)]
pub(super) struct Plan {
    capacity: usize,
    guard: f32,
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
        }
    }
}

pub(super) struct Screen {
    dip: Vec<f32>,
    count: Vec<f32>,
    guard: f32,
}

impl Screen {
    // The worker calls this once per dense trial after accumulating the
    // original binary64 prefixes in their original order.
    #[target_feature(enable = "avx2,fma")]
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

    // Precondition: unit weights, fill completed for this grid, AVX2 + FMA.
    #[target_feature(enable = "avx2,fma")]
    pub(super) unsafe fn scan(&self, grid: &Grid, n: usize, width: usize, peak: &mut Peak) {
        let w = grid.total_weight;
        let wf = _mm256_set1_ps(w as f32);
        let guard = _mm256_set1_ps(self.guard);
        let scale = (std::f64::consts::SQRT_2 * 0.999) / w;
        let target = |score: f64| {
            _mm256_set1_ps(if score < 1e-32 {
                0.0
            } else {
                (score.sqrt() * scale) as f32
            })
        };
        let mut b = target(peak.score);
        // Slicing makes capacity checks explicit before any vector loads.
        let d = self.dip[..n].as_ptr();
        let c = self.count[..n].as_ptr();
        // SAFETY: starts i through i+7 and their ends are inside the
        // slices above. Every call below has i + 8 <= n - width.
        let screen = |i: usize, b: __m256| {
            let delta = _mm256_sub_ps(_mm256_loadu_ps(d.add(i + width)), _mm256_loadu_ps(d.add(i)));
            let a = _mm256_sub_ps(_mm256_loadu_ps(c.add(i + width)), _mm256_loadu_ps(c.add(i)));
            let diff = _mm256_add_ps(delta, guard);
            let rest = _mm256_sub_ps(wf, a);
            // Avoid a reciprocal of zero. The exact scorer rejects empty
            // or overfull windows even if they survive the test.
            let positive = _mm256_max_ps(a, _mm256_set1_ps(1.0));
            let left = _mm256_mul_ps(diff, _mm256_rsqrt_ps(positive));
            let right = _mm256_mul_ps(rest, b);
            _mm256_movemask_ps(_mm256_cmp_ps::<_CMP_GE_OQ>(left, right)) as u32
        };
        let visit = |i: usize, mut bits: u32, peak: &mut Peak| {
            while bits != 0 {
                grid.consider::<true>(i + bits.trailing_zeros() as usize, width, peak);
                bits &= bits - 1;
            }
        };
        let mut i = 0;
        let last = n - width;
        while i + 32 <= last {
            let mut bits = 0;
            for j in 0..4 {
                bits |= screen(i + 8 * j, b) << (8 * j);
            }
            if bits != 0 {
                let old = peak.score;
                visit(i, bits, peak);
                if peak.score > old {
                    b = target(peak.score);
                }
            }
            i += 32;
        }
        while i + 8 <= last {
            let bits = screen(i, b);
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
            visit(at, screen(at, b) & keep, peak);
        } else {
            for j in i..last {
                grid.consider::<true>(j, width, peak);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::bls::{search, Bin};

    fn supported() -> bool {
        is_x86_feature_detected!("avx2")
            && is_x86_feature_detected!("fma")
            && crate::short_stack_mad::short_stack_fp_supported()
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

    #[test]
    fn check_processor_error_on_every_possible_positive_count() {
        if !supported() {
            return;
        }
        // 3N covers the full prefix even when the padding reads a copy.
        for i in (1..=3 * LIMIT).step_by(8) {
            let a = std::array::from_fn::<_, 8, _>(|k| (i + k) as f32);
            let mut b = [0f32; 8];
            // SAFETY: AVX2 checked above and both buffers have eight lanes.
            unsafe {
                _mm256_storeu_ps(b.as_mut_ptr(), _mm256_rsqrt_ps(_mm256_loadu_ps(a.as_ptr())));
            }
            for (x, inv) in a.into_iter().zip(b) {
                let error = (inv as f64) * (x as f64).sqrt() - 1.0;
                assert!(error.abs() <= 1.5 / 4096., "count {x} error {error}");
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
                    grid.consider::<true>(i, 1, &mut exact);
                }
                if n == 1 {
                    assert!(!exact.found);
                } else {
                    assert_eq!(exact.start, winner);
                }
                for value in [
                    0.,
                    1e-33,
                    1e-32,
                    2. - f64::EPSILON,
                    2.,
                    2. + 2. * f64::EPSILON,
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
                        grid.consider::<true>(i, 1, &mut a);
                    }
                    // SAFETY: supported features and populated unit-weight prefixes.
                    unsafe {
                        screen.fill(&grid, count);
                        screen.scan(&grid, count, 1, &mut b);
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
                            search::<true, false>(&t, &y, &w, &p, &d, pad, simd, 1).map(|(a, _)| {
                                a.map(|v| v.into_iter().map(f64::to_bits).collect::<Vec<_>>())
                            })
                        };
                        assert_eq!(
                            run(true),
                            run(false),
                            "n={n} scale={center} case={signal} pad={pad}"
                        );
                    }
                }
            }
        }
    }
}
