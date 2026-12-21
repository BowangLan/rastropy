//! AVX2 sorting and sparse window screening for short irregular light curves.
//! The key's low byte stores the input row. Padding keys sort after all data.
use super::{Bin, Grid, Peak, ScoreBound};
use std::arch::x86_64::*;

pub(super) const LIMIT: usize = 256;

#[target_feature(enable = "avx2")]
#[inline]
unsafe fn reverse(x: __m256i) -> __m256i {
    _mm256_permutevar8x32_epi32(x, _mm256_setr_epi32(7, 6, 5, 4, 3, 2, 1, 0))
}

// Compare opposite sides of each subsequence and keep the minima first.
#[target_feature(enable = "avx2")]
#[inline]
unsafe fn split<const HIGH: i32>(x: __m256i, y: __m256i) -> __m256i {
    _mm256_blend_epi32::<HIGH>(_mm256_min_epi32(x, y), _mm256_max_epi32(x, y))
}

#[target_feature(enable = "avx2")]
#[inline]
unsafe fn pairs(x: __m256i) -> __m256i {
    split::<0xaa>(x, _mm256_shuffle_epi32::<0xb1>(x))
}

#[target_feature(enable = "avx2")]
#[inline]
unsafe fn fours(x: __m256i) -> __m256i {
    pairs(split::<0xcc>(x, _mm256_shuffle_epi32::<0x4e>(x)))
}

#[target_feature(enable = "avx2")]
#[inline]
unsafe fn sort_eight(x: __m256i) -> __m256i {
    let x = pairs(x);
    let x = pairs(split::<0xcc>(x, _mm256_shuffle_epi32::<0x1b>(x)));
    fours(split::<0xf0>(x, reverse(x)))
}

// Merge two ascending halves. Mirror the second half for the first split,
// then halve the distance down to the last three within-register splits.
#[target_feature(enable = "avx2")]
#[inline]
unsafe fn merge<const N: usize>(v: &mut [__m256i]) {
    for i in 0..N / 2 {
        let a = v[i];
        let b = reverse(v[N - i - 1]);
        v[i] = _mm256_min_epi32(a, b);
        v[N - i - 1] = reverse(_mm256_max_epi32(a, b));
    }
    let mut d = N / 4;
    while d > 0 {
        for block in v.chunks_exact_mut(2 * d) {
            let (lo, hi) = block.split_at_mut(d);
            for (x, y) in lo.iter_mut().zip(hi) {
                let a = *x;
                *x = _mm256_min_epi32(a, *y);
                *y = _mm256_max_epi32(a, *y);
            }
        }
        d /= 2;
    }
    for x in v {
        *x = fours(split::<0xf0>(*x, _mm256_permute2x128_si256::<1>(*x, *x)));
    }
}

#[target_feature(enable = "avx2")]
unsafe fn sort(keys: &mut [i32; LIMIT], count: usize) {
    // SAFETY: the two arrays occupy 1024 bytes, all bit patterns are valid,
    // and transmuting a value requires no extra alignment on the source.
    let mut data = std::mem::transmute::<[i32; LIMIT], [__m256i; 32]>(*keys);
    let v = &mut data[..count.next_power_of_two().max(8) / 8];
    for x in &mut *v {
        *x = sort_eight(*x);
    }
    for chunk in v.chunks_exact_mut(2) {
        merge::<2>(chunk);
    }
    for chunk in v.chunks_exact_mut(4) {
        merge::<4>(chunk);
    }
    for chunk in v.chunks_exact_mut(8) {
        merge::<8>(chunk);
    }
    for chunk in v.chunks_exact_mut(16) {
        merge::<16>(chunk);
    }
    for chunk in v.chunks_exact_mut(32) {
        merge::<32>(chunk);
    }
    *keys = std::mem::transmute::<[__m256i; 32], [i32; LIMIT]>(data);
}

// Three leading slots let the earliest group walk back four lanes.
// The original zero prefix has a real bin but no possible first sample.
// Three trailing slots make the last partial group readable.
const PAD: usize = 3;
const CAPACITY: usize = LIMIT + 64 + 2 + 2 * PAD;

// SAFETY: caller checks AVX2. Only the exact scalar objective can win.
#[target_feature(enable = "avx2")]
pub(super) unsafe fn screen<const LIKELIHOOD: bool>(
    ids: &[i32],
    weighted: &[Bin],
    wrap: usize,
    pad: usize,
    grid: &Grid,
    widths: &[usize],
) -> Option<Peak> {
    // At most one change per row, pad copies, one zero and one sentinel.
    // Each grid position fits in 20 bits. The sentinel for missing starts
    // is smaller than every possible end position minus the largest width.
    debug_assert!(ids.len() <= LIMIT && pad <= 64 && wrap > pad && wrap <= 1_000_000);
    let mut peak = Peak::default();
    let max_width = *widths.last()? as i32;
    debug_assert!((1..=1_000_064).contains(&max_width));
    let bound = ScoreBound::new(grid);
    let mut target = bound.coefficients::<LIKELIHOOD>(0.);
    let mut positions = [0i32; CAPACITY];
    let mut flux = [0.; CAPACITY];
    let mut weight = [0.; CAPACITY];
    let last = wrap + pad;
    let mut keys = [i32::MAX; LIMIT];
    for (row, (&id, key)) in ids.iter().zip(&mut keys).enumerate() {
        let pos = id as u32 as usize + 1;
        if pos > last {
            return None;
        }
        *key = ((pos << 8) | row) as i32;
    }
    sort(&mut keys, ids.len());
    let keys = &keys[..ids.len()];
    let mut n = 0;
    let mut sum = Bin::default();
    let mut emit = |position: usize, bin: &Bin| {
        sum.add(bin);
        n += 1;
        positions[PAD + n] = position as i32;
        flux[PAD + n] = sum.flux;
        weight[PAD + n] = sum.weight;
    };
    // Combine equal positions in input order before adding to the prefix.
    // Replay the first pad raw bins after the interior. The final position
    // survives the forward padding copy, even on a partially filled grid.
    let mut cursor = 0;
    let mut tail = None;
    let mut copies = [Bin::default(); 64];
    let mut offsets = [0; 64];
    let mut count = 0;
    while cursor < keys.len() {
        let key = keys[cursor] as usize;
        let position = key >> 8;
        let mut bin = Bin::default();
        bin.add(&weighted[key & 255]);
        cursor += 1;
        while cursor < keys.len() && keys[cursor] as usize >> 8 == position {
            bin.add(&weighted[keys[cursor] as usize & 255]);
            cursor += 1;
        }
        if position < wrap {
            emit(position, &bin);
            if position <= pad {
                copies[count] = bin;
                offsets[count] = wrap + position - 1;
                count += 1;
            }
        } else if position == last {
            tail = Some(bin);
        }
    }
    for i in 0..count {
        emit(offsets[i], &copies[i]);
    }
    if let Some(bin) = tail {
        emit(last, &bin);
    }
    positions[PAD + n + 1] = (last + 1) as i32;
    // A cluster can generate quadratically many pairs. On exhaustion the
    // caller restarts from the unchanged phase ids with a fresh peak.
    let mut budget = (n + 2) * widths.len();
    positions[..=PAD].fill(-2_000_000);
    for right in (1..=n).step_by(4) {
        // Each lane has a fixed end. Move its start to earlier samples.
        // All loads start at 0..=PAD+n, with three more initialized lanes.
        let j = right + PAD;
        let lim = _mm_sub_epi32(
            _mm_loadu_si128(positions.as_ptr().add(j).cast()),
            _mm_set1_epi32(max_width),
        );
        let ew = _mm256_loadu_pd(weight.as_ptr().add(j));
        let ey = _mm256_loadu_pd(flux.as_ptr().add(j));
        let valid = (1i32 << (n + 1 - right).min(4)) - 1;
        for k in (0..j).rev() {
            let first = _mm_loadu_si128(positions.as_ptr().add(k + 1).cast());
            let ok = _mm_cmpgt_epi32(first, lim);
            let bits = _mm_movemask_ps(_mm_castsi128_ps(ok)) & valid;
            // Spans only grow. The first two iterations can run without
            // an early-exit branch. Sentinel and tail lanes never survive.
            if j - k > 2 && bits == 0 {
                break;
            }
            budget = budget.checked_sub(1)?;
            let w = _mm256_sub_pd(ew, _mm256_loadu_pd(weight.as_ptr().add(k)));
            let y = _mm256_sub_pd(ey, _mm256_loadu_pd(flux.as_ptr().add(k)));
            let diff = _mm256_sub_pd(_mm256_mul_pd(w, _mm256_set1_pd(bound.mean)), y);
            let h = _mm256_max_pd(diff, _mm256_setzero_pd());
            let lhs = _mm256_mul_pd(h, h);
            let rhs = _mm256_mul_pd(
                w,
                _mm256_sub_pd(
                    _mm256_set1_pd(target.0),
                    _mm256_mul_pd(w, _mm256_set1_pd(target.1)),
                ),
            );
            let mut live = _mm256_movemask_pd(_mm256_cmp_pd::<_CMP_GE_OQ>(lhs, rhs)) & bits;
            while live != 0 {
                let lane = live.trailing_zeros() as usize;
                live &= live - 1;
                let r = j + lane;
                let l = k + lane;
                let bin = |i: usize| Bin {
                    flux: flux[i],
                    weight: weight[i],
                };
                let before = positions[l].max(0) as usize;
                let end = positions[r] as usize;
                let span = end - positions[l + 1] as usize;
                let mut q = 0;
                while widths[q] <= span {
                    q += 1;
                }
                let width = widths[q];
                if width < positions[r + 1] as usize - before {
                    let i = before.max(end.saturating_sub(width));
                    grid.score::<LIKELIHOOD, true>(i, width, bin(l), bin(r), &mut peak);
                    target = bound.coefficients::<LIKELIHOOD>(peak.score);
                }
            }
        }
    }
    Some(peak)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::bls::Sparse;

    #[test]
    fn all_network_lengths_collisions_and_sentinels() {
        if !is_x86_feature_detected!("avx2") {
            return;
        }
        let mut state = 17u32;
        for n in 1..=LIMIT {
            for top in [1, 2, 3, 11, 256, 1_000_064] {
                let mut keys = [i32::MAX; LIMIT];
                for (row, x) in keys[..n].iter_mut().enumerate() {
                    state = state.wrapping_mul(1664525).wrapping_add(1013904223);
                    *x = (((1 + state % top) << 8) | row as u32) as i32;
                }
                for reverse in [false, true] {
                    if reverse {
                        keys[..n].reverse();
                    }
                    let mut expected = keys;
                    expected.sort_unstable();
                    // SAFETY: AVX2 detected.
                    unsafe { sort(&mut keys, n) };
                    assert_eq!(keys, expected, "n={n} top={top} reverse={reverse}");
                }
            }
        }
    }

    fn compare<const LIKELIHOOD: bool>(n: usize, pad: usize, wrap: usize) {
        let mut ids: Vec<_> = (0..n).map(|k| ((k * 113) % wrap) as i32).collect();
        for (id, pos) in
            ids.iter_mut()
                .zip([1, pad, wrap - 1, wrap, wrap + pad - 1, wrap + pad, 1, 1])
        {
            *id = (pos - 1) as i32;
        }
        let points: Vec<_> = (0..n)
            .map(|k| Bin {
                weight: 1. + (k % 3) as f64,
                flux: [1e20, -3., 1., -1., 0., -2., -1e20, -1.][k % 8],
            })
            .collect();
        let grid = Grid {
            bins: vec![],
            total_flux: points.iter().map(|p| p.flux).sum(),
            total_weight: points.iter().map(|p| p.weight).sum(),
        };
        let mut sparse = Sparse::new(n, pad, 0);
        sparse.build::<false>(&ids, &points, wrap, pad).unwrap();
        let widths = [1, 1, 2, 4, 16, 32, 64, 80];
        let mut expected = Peak::default();
        for width in widths {
            sparse.scan::<LIKELIHOOD>(&grid, width, &mut expected);
        }
        // SAFETY: AVX2 detected by caller. Grid is sparse with disjoint padding.
        let got =
            unsafe { screen::<LIKELIHOOD>(&ids, &points, wrap, pad, &grid, &widths) }.unwrap();
        let state = |p: Peak| {
            (
                p.found,
                p.start,
                p.width,
                [p.score, p.depth, p.error, p.log_like].map(f64::to_bits),
            )
        };
        assert_eq!(state(expected), state(got));
    }

    #[test]
    fn tails_padding_duplicates_and_cancellation() {
        if !is_x86_feature_detected!("avx2") {
            return;
        }
        for n in 8..=LIMIT {
            for pad in [1, 10, 64] {
                compare::<true>(n, pad, 32_768);
                compare::<false>(n, pad, 1_000_000);
            }
        }
    }

    #[test]
    fn exhausted_budget_rejects_partial_peak_and_invalid_positions() {
        if !is_x86_feature_detected!("avx2") {
            return;
        }
        let grid = Grid {
            bins: vec![],
            total_flux: 0.,
            total_weight: 256.,
        };
        let points = [Bin {
            weight: 1.,
            flux: -1.,
        }; LIMIT];
        let mut ids: Vec<_> = (0..256).collect();
        for id in [0, -1, 1_000_064, i32::MAX] {
            ids[0] = id;
            // SAFETY: AVX2 detected.
            let peak = unsafe { screen::<true>(&ids, &points, 1_000_000, 64, &grid, &[512, 1024]) };
            assert!(peak.is_none());
        }
    }
}
