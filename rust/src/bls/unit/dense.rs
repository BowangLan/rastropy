//! Fuse the two dense prefix passes. All per-bin arithmetic is still binary64.
use super::{Grid, Peak, Screen};
use crate::bls::Bin;
use std::arch::x86_64::*;

// Each unaligned load/store below operates on one whole repr(C) Bin.
const _: () = assert!(std::mem::size_of::<Bin>() == 2 * std::mem::size_of::<f64>());

impl Screen {
    // Requires AVX2 and FMA, a populated, padded grid and 0 < width < n.
    #[target_feature(enable = "avx2,fma")]
    pub(in crate::bls) unsafe fn combined<const LIKE: bool>(
        &mut self,
        grid: &mut Grid,
        n: usize,
        widths: &[usize],
        peak: &mut Peak,
    ) {
        self.prefix(grid, n);
        #[cfg(rastropy_avx512_intrinsics)]
        if self.wide {
            // Preserve the existing CPU and weight check for each wide scan.
            for &width in widths {
                self.scan::<LIKE>(grid, n, width, peak);
            }
            return;
        }
        // Specialize and set up the bounds once for all durations. Do not sort or
        // drop duplicate widths. The first tied duration wins in the reference.
        let widths = widths.iter().copied();
        match self.weights {
            None => self.scan_impl::<LIKE, false>(grid, n, widths, peak),
            Some(_) => self.scan_impl::<LIKE, true>(grid, n, widths, peak),
        }
    }

    #[target_feature(enable = "avx2,fma")]
    unsafe fn prefix(&mut self, grid: &mut Grid, n: usize) {
        let mean = grid.total_flux / grid.total_weight;
        let bins = &mut grid.bins[..n];
        let dip = &mut self.dip[..n];
        let count = &mut self.count[..n];
        // The original prefix starts with bin zero as it is, including signed zero.
        let head = bins[0];
        dip[0] = mean.mul_add(head.weight, -head.flux) as f32;
        count[0] = head.weight as f32;
        let base = bins.as_mut_ptr();
        let mut sum = _mm_loadu_pd(base.cast());
        let mut i = 1;
        while i + 4 <= n {
            // SAFETY: each index i..i+4 is in all three independent slices. The two
            // lanes are flux and weight. The four adds remain a serial dependency
            // chain for each quantity, including empty bins and repeated padding.
            let a = _mm_add_pd(sum, _mm_loadu_pd(base.add(i).cast()));
            let b = _mm_add_pd(a, _mm_loadu_pd(base.add(i + 1).cast()));
            let c = _mm_add_pd(b, _mm_loadu_pd(base.add(i + 2).cast()));
            let d = _mm_add_pd(c, _mm_loadu_pd(base.add(i + 3).cast()));
            _mm_storeu_pd(base.add(i).cast(), a);
            _mm_storeu_pd(base.add(i + 1).cast(), b);
            _mm_storeu_pd(base.add(i + 2).cast(), c);
            _mm_storeu_pd(base.add(i + 3).cast(), d);
            sum = d;
            // Each 128-bit half of unpack acts independently. Joining (a,c)
            // and (b,d) produces [a,b,c,d] for both flux and weight.
            let ac = _mm256_insertf128_pd::<1>(_mm256_castpd128_pd256(a), c);
            let bd = _mm256_insertf128_pd::<1>(_mm256_castpd128_pd256(b), d);
            let flux = _mm256_unpacklo_pd(ac, bd);
            let weight = _mm256_unpackhi_pd(ac, bd);
            let delta = _mm256_fmsub_pd(_mm256_set1_pd(mean), weight, flux);
            _mm_storeu_ps(dip.as_mut_ptr().add(i), _mm256_cvtpd_ps(delta));
            _mm_storeu_ps(count.as_mut_ptr().add(i), _mm256_cvtpd_ps(weight));
            i += 4;
        }
        for j in i..n {
            sum = _mm_add_pd(sum, _mm_loadu_pd(base.add(j).cast()));
            _mm_storeu_pd(base.add(j).cast(), sum);
            let p = *base.add(j);
            dip[j] = mean.mul_add(p.weight, -p.flux) as f32;
            count[j] = p.weight as f32;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::bls::unit::{available, Plan};

    fn bits(v: &Bin) -> [u64; 2] {
        [v.flux.to_bits(), v.weight.to_bits()]
    }

    fn state(p: &Peak) -> (bool, usize, usize, [u64; 4]) {
        let values = [p.score, p.log_like, p.depth, p.error].map(f64::to_bits);
        (p.found, p.start, p.width, values)
    }

    /// Unsummed bins with cancellation, signed zeros and empty phase bins.
    fn histogram(n: usize, seed: usize, weighted: bool) -> (Vec<Bin>, Vec<f64>, Vec<f64>) {
        let mut bins = vec![Bin::default(); n];
        let (mut y, mut w) = (vec![], vec![]);
        for (i, bin) in bins.iter_mut().enumerate().skip(1) {
            let k = (i * 37 + seed * 11) % 101;
            if k % 5 == 0 {
                continue;
            }
            let weight = if weighted {
                0.8 + (k % 13) as f64 / 3.0
            } else {
                1.0
            };
            let value = [-3.7, 1e-10, 3.5, -0.0, 0.1, 1.0, -1.0, 1e-17][(k + seed) % 8];
            y.push(value);
            w.push(weight);
            bin.add(&Bin::sample::<false>(value, weight));
        }
        (bins, y, w)
    }

    /// Compare against the scalar prefix sum and the separate fill and scans.
    fn compare<const LIKE: bool>(n: usize, seed: usize, weighted: bool) -> bool {
        let (raw, y, w) = histogram(n, seed, weighted);
        let total_weight: f64 = w.iter().sum();
        // Repeats and a decreasing width keep the first tied duration observable.
        let widths = [1, n / 2, 3, 1, n - 1];
        let Some(plan) = Plan::for_grid(&y, &w, total_weight, n, widths.len()) else {
            return false;
        };
        assert_eq!(plan.weights.is_some(), weighted);
        let grid = |bins| Grid {
            total_flux: y.iter().sum(),
            total_weight,
            bins,
        };
        let mut summed = raw.clone();
        let mut sum = summed[0];
        for bin in &mut summed[1..] {
            sum.flux += bin.flux;
            sum.weight += bin.weight;
            *bin = sum;
        }
        let expected = grid(summed);
        let mut actual = grid(raw);
        let (mut old, mut new) = (plan.allocate(), plan.allocate());
        let (mut a, mut b, mut exact) = (Peak::default(), Peak::default(), Peak::default());
        // SAFETY: the caller checked AVX2 and FMA. 0 < width < n for each width
        // and both plans admitted n bins.
        unsafe {
            old.fill(&expected, n);
            for &width in &widths {
                old.scan::<LIKE>(&expected, n, width, &mut a);
                for i in 0..n - width {
                    expected.consider::<LIKE>(i, width, &mut exact);
                }
            }
            new.combined::<LIKE>(&mut actual, n, &widths, &mut b);
        }
        for (x, y) in expected.bins.iter().zip(&actual.bins) {
            assert_eq!(bits(x), bits(y), "{n} {seed}");
        }
        for i in 0..n {
            assert_eq!(old.dip[i].to_bits(), new.dip[i].to_bits(), "{n} {seed} {i}");
            assert_eq!(old.count[i].to_bits(), new.count[i].to_bits());
        }
        assert_eq!(state(&exact), state(&a));
        assert_eq!(state(&exact), state(&b));
        true
    }

    #[test]
    fn fused_prefix_and_scans_match_separate_passes_at_every_tail() {
        if !(available() && crate::timeseries_fp::supported()) {
            return;
        }
        let mut cases = 0;
        for n in (8..=74).chain([129, 255, 1024, 4097, 8192]) {
            for seed in 0..8 {
                for weighted in [false, true] {
                    cases += usize::from(compare::<true>(n, seed, weighted));
                    cases += usize::from(compare::<false>(n, seed, weighted));
                }
            }
        }
        // A plan may decline a grid. Do not let every case go untested.
        assert!(cases > 2000, "{cases}");
    }
}
