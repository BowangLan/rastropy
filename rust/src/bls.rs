//! Fast box least squares search following Astropy 7.2.4 bls.c (BSD-3, see LICENSE).
//! Each independent period retains the original accumulation and tie order.
use numpy::{IntoPyArray, PyReadonlyArray1};
use pyo3::prelude::*;
use pyo3::types::PyTuple;

#[cfg(target_arch = "x86_64")]
mod short;
#[cfg(all(target_os = "linux", target_arch = "x86_64"))]
mod unit;

#[derive(Default)]
struct Peak {
    score: f64,
    log_like: f64,
    depth: f64,
    error: f64,
    width: usize,
    start: usize,
    found: bool,
}

#[derive(Clone, Copy, Default)]
#[repr(C)]
struct Bin {
    flux: f64,
    weight: f64,
}

impl Bin {
    #[inline]
    fn add(&mut self, point: &Bin) {
        #[cfg(target_arch = "x86_64")]
        // SAFETY: SSE2 is part of the x86-64 baseline. Both repr(C) bins
        // contain exactly two adjacent f64 values. The destination is exclusive.
        unsafe {
            use std::arch::x86_64::*;
            let ptr = (self as *mut Bin).cast::<f64>();
            let value = _mm_loadu_pd((point as *const Bin).cast::<f64>());
            _mm_storeu_pd(ptr, _mm_add_pd(_mm_loadu_pd(ptr), value));
        }
        #[cfg(not(target_arch = "x86_64"))]
        {
            self.flux += point.flux;
            self.weight += point.weight;
        }
    }
}

// For sparse light curves keep only the positions where a prefix changes.
// A zero at position zero and a sentinel at count bound the two cursors.
#[derive(Clone, Copy)]
struct Change {
    position: usize,
    bin: Bin,
}

// Bound direct indexing to about half a MiB per worker. Very long periods
// still sort occupied indices, with no allocation proportional to the period.
const MAP_LIMIT: usize = 32_768;

fn sparse_grid(wrap: usize, samples: usize, pad: usize) -> bool {
    wrap > pad && wrap >= samples * if wrap <= MAP_LIMIT { 8 } else { 32 }
}

#[derive(Default)]
struct Occupied {
    bins: Vec<Bin>,
    words: Vec<u64>,
    pages: Vec<u64>,
}

impl Occupied {
    fn bytes(count: usize) -> usize {
        count * std::mem::size_of::<Bin>()
            + (count.div_ceil(64) + count.div_ceil(4096)) * std::mem::size_of::<u64>()
    }

    fn new(count: usize) -> Self {
        Self {
            bins: vec![Bin::default(); count],
            words: vec![0; count.div_ceil(64)],
            pages: vec![0; count.div_ceil(4096)],
        }
    }

    fn collect(
        &mut self,
        ids: &[i32],
        weighted: &[Bin],
        wrap: usize,
        last: usize,
        changes: &mut Vec<Change>,
    ) -> Option<()> {
        // Bin zero is a sentinel. Accumulate duplicates in the exact
        // input order, including the first addition to positive zero.
        let mut valid = true;
        for (&id, point) in ids.iter().zip(weighted) {
            let Some(pos) = (id as u32 as usize).checked_add(1).filter(|&p| p <= last) else {
                valid = false;
                break;
            };
            if pos < wrap || pos == last {
                self.bins[pos].add(point);
                self.words[pos >> 6] |= 1u64 << (pos & 63);
                self.pages[pos >> 12] |= 1u64 << ((pos >> 6) & 63);
            }
        }
        // Emit in increasing position order. Drain even after an invalid
        // input so a later, shorter period cannot see any stale entries.
        for (page, page_bits) in self.pages.iter_mut().enumerate() {
            let mut active = std::mem::take(page_bits);
            while active != 0 {
                let index = (page << 6) + active.trailing_zeros() as usize;
                active &= active - 1;
                let mut bits = std::mem::take(&mut self.words[index]);
                while bits != 0 {
                    let position = (index << 6) + bits.trailing_zeros() as usize;
                    bits &= bits - 1;
                    changes.push(Change {
                        position,
                        bin: std::mem::take(&mut self.bins[position]),
                    });
                }
            }
        }
        valid.then_some(())
    }
}

#[derive(Default)]
struct Sparse {
    keys: Vec<u64>,
    changes: Vec<Change>,
    occupied: Occupied,
}

impl Sparse {
    fn new(samples: usize, pad: usize, count: usize) -> Self {
        Self {
            keys: Vec::with_capacity(samples),
            changes: Vec::with_capacity(samples + pad + 2),
            occupied: Occupied::new(count),
        }
    }

    fn sort(&mut self, ids: &[i32], weighted: &[Bin], wrap: usize, last: usize) -> Option<()> {
        self.keys.clear();
        for (row, &id) in ids.iter().enumerate() {
            let position = (id as u32 as usize).checked_add(1)?;
            if position > last {
                return None;
            }
            // Padding overwrites [wrap, last), but leaves last untouched.
            if position < wrap || position == last {
                // Both fields fit in 32 bits. Sort equal-bin samples in input
                // order even when the times are duplicated or out of order.
                self.keys.push(((position as u64) << 32) | row as u64);
            }
        }
        self.keys.sort_unstable();
        let changes = &mut self.changes;
        for &key in &self.keys {
            let position = (key >> 32) as usize;
            if changes.last()?.position != position {
                changes.push(Change {
                    position,
                    bin: Bin::default(),
                });
            }
            changes.last_mut()?.bin.add(&weighted[key as u32 as usize]);
        }
        Some(())
    }

    fn build(&mut self, ids: &[i32], weighted: &[Bin], wrap: usize, pad: usize) -> Option<()> {
        debug_assert!(wrap > pad);
        let last = wrap + pad;
        self.changes.clear();
        self.changes.push(Change {
            position: 0,
            bin: Bin::default(),
        });
        if last < self.occupied.bins.len() {
            self.occupied
                .collect(ids, weighted, wrap, last, &mut self.changes)?;
        } else {
            self.sort(ids, weighted, wrap, last)?;
        }
        let changes = &mut self.changes;
        let tail = if changes.last()?.position == last {
            changes.pop()
        } else {
            None
        };
        // The padding copies raw bins 1..=pad, before cumulative addition.
        for i in 1..changes.len() {
            let original = changes[i];
            if original.position > pad {
                break;
            }
            changes.push(Change {
                position: wrap + original.position - 1,
                bin: original.bin,
            });
        }
        if let Some(tail) = tail {
            changes.push(tail);
        }
        let mut sum = Bin::default();
        for item in &mut changes[1..] {
            sum.add(&item.bin);
            item.bin = sum;
        }
        changes.push(Change {
            position: last + 1,
            bin: sum,
        });
        Some(())
    }

    // For nondecreasing widths a given pair of prefix sums only needs
    // scoring at the first width that can realize it. Dense clusters of
    // samples may have quadratically many pairs. Abandon this traversal at
    // a linear budget and use the ordered two-cursor scan in that case.
    fn pairs<const LIKELIHOOD: bool>(&self, grid: &Grid, widths: &[usize]) -> Option<Peak> {
        let changes = &self.changes;
        let mut peak = Peak::default();
        let mut budget = 2 * changes.len() * widths.len();
        let max_width = *widths.last()?;
        let bound = ScoreBound::new(grid);
        let mut target = bound.coefficients::<LIKELIHOOD>(0.);
        for right in 1..changes.len() - 1 {
            let end = changes[right];
            let after = changes[right + 1].position;
            let mut k = 0;
            for left in (0..right).rev() {
                let span = end.position - changes[left + 1].position;
                if span >= max_width {
                    break;
                }
                budget = budget.checked_sub(1)?;
                let before = changes[left];
                // The score depends only on the two prefixes. Reject a
                // losing pair before looking for its first feasible width.
                let w = end.bin.weight - before.bin.weight;
                let y = end.bin.flux - before.bin.flux;
                // Only positive depths can beat a positive bound. The
                // rounding allowance also covers a residual of the wrong sign.
                let h = (w * bound.mean - y).max(0.0);
                if h * h < w * (target.0 - w * target.1) {
                    continue;
                }
                // A window (i, i+width] includes [first, end] and excludes
                // both neighbors iff span < width < after - before.
                // Spans only increase, including across skipped pairs.
                while widths[k] <= span {
                    k += 1;
                }
                let width = widths[k];
                if width < after - before.position {
                    let i = before.position.max(end.position.saturating_sub(width));
                    grid.score::<LIKELIHOOD, true>(i, width, before.bin, end.bin, &mut peak);
                    target = bound.coefficients::<LIKELIHOOD>(peak.score);
                }
            }
        }
        Some(peak)
    }

    fn scan<const LIKELIHOOD: bool>(&self, grid: &Grid, width: usize, peak: &mut Peak) {
        let changes = &self.changes;
        let mut left = 0;
        let mut right = 0;
        while changes[right + 1].position <= width {
            right += 1;
        }
        let mut i = 0;
        loop {
            // The reference tests every start i, reading prefixes at i and
            // i+width. Only their first occurrence can win a strict tie.
            if right != left {
                grid.score::<LIKELIHOOD, false>(
                    i,
                    width,
                    changes[left].bin,
                    changes[right].bin,
                    peak,
                );
            }
            let exit = changes[left + 1].position;
            let enter = changes[right + 1].position - width;
            i = exit.min(enter);
            if i == exit {
                left += 1;
            }
            if i == enter {
                right += 1;
                if right + 1 == changes.len() {
                    break;
                }
            }
        }
    }
}

struct Grid {
    bins: Vec<Bin>,
    total_flux: f64,
    total_weight: f64,
}

// In real arithmetic, a winning depth requires
// (mean*w - y)^2 >= B*w*(1 - 2*w/total_weight). Both the dense
// FMA and sparse scalar rejection tests include rounding margins.
// Only Grid::score can accept a winner. See docs/transit-search.md.
struct ScoreBound {
    mean: f64,
    slope: f64,
    correction: f64,
}

impl ScoreBound {
    fn new(grid: &Grid) -> Self {
        let mean = grid.total_flux / grid.total_weight;
        Self {
            mean,
            slope: 2.000001 / grid.total_weight,
            correction: 1e-12 * mean * mean,
        }
    }

    #[inline]
    fn coefficients<const LIKELIHOOD: bool>(&self, score: f64) -> (f64, f64) {
        let base = if LIKELIHOOD {
            2.0 * score
        } else {
            score * score
        };
        let b = if base >= 1e-100 { base.min(1e140) } else { 0.0 };
        ((1.0 - 1e-7) * b, self.slope * b + self.correction)
    }
}

impl Grid {
    #[inline]
    fn consider<const LIKELIHOOD: bool>(&self, i: usize, width: usize, peak: &mut Peak) {
        self.score::<LIKELIHOOD, false>(i, width, self.bins[i], self.bins[i + width], peak);
    }

    #[inline]
    fn score<const LIKELIHOOD: bool, const REORDERED: bool>(
        &self,
        i: usize,
        width: usize,
        start: Bin,
        end: Bin,
        peak: &mut Peak,
    ) {
        let w = end.weight - start.weight;
        let rest = self.total_weight - w;
        if w < f64::EPSILON || rest < f64::EPSILON {
            return;
        }
        let y = end.flux - start.flux;
        let inside = y / w;
        let outside = (self.total_flux - y) / rest;
        let depth = outside - inside;
        if outside < inside {
            return;
        }
        let log_like = 0.5 * w * depth * depth;
        let error = || (1.0 / w + 1.0 / rest).sqrt();
        let score = if LIKELIHOOD {
            log_like
        } else {
            depth / error()
        };
        if !peak.found
            || score > peak.score
            || (REORDERED && score == peak.score && (width, i) < (peak.width, peak.start))
        {
            *peak = Peak {
                score,
                log_like,
                depth,
                error: error(),
                width,
                start: i,
                found: true,
            };
        }
    }

    #[cfg(target_arch = "x86_64")]
    #[target_feature(enable = "avx2,fma")]
    unsafe fn scan<const LIKELIHOOD: bool>(&self, count: usize, width: usize, peak: &mut Peak) {
        use std::arch::x86_64::*;
        let n = count - width;
        let bound = ScoreBound::new(self);
        let center = _mm256_set1_pd(bound.mean);
        let threshold = |score: f64| {
            let (a, b) = bound.coefficients::<LIKELIHOOD>(score);
            (_mm256_set1_pd(a), _mm256_set1_pd(b))
        };
        let mut target = threshold(peak.score);
        let mut i = 0;
        // Two unaligned loads span four repr(C) bins at each end.
        // The caller guarantees width < count <= self.bins.len().
        let screen = |i: usize, target: (__m256d, __m256d)| {
            let p = self.bins.as_ptr();
            let a = _mm256_sub_pd(
                _mm256_loadu_pd(p.add(i + width).cast()),
                _mm256_loadu_pd(p.add(i).cast()),
            );
            let b = _mm256_sub_pd(
                _mm256_loadu_pd(p.add(i + width + 2).cast()),
                _mm256_loadu_pd(p.add(i + 2).cast()),
            );
            let y = _mm256_unpacklo_pd(a, b);
            let w = _mm256_unpackhi_pd(a, b);
            let diff = _mm256_fmsub_pd(w, center, y);
            let left = _mm256_mul_pd(diff, diff);
            let right = _mm256_mul_pd(w, _mm256_fnmadd_pd(w, target.1, target.0));
            let valid = _mm256_cmp_pd::<_CMP_GE_OQ>(w, _mm256_set1_pd(f64::EPSILON));
            _mm256_movemask_pd(_mm256_and_pd(
                valid,
                _mm256_cmp_pd::<_CMP_GE_OQ>(left, right),
            )) as u32
        };
        let visit = |i: usize, bits: u32, peak: &mut Peak| {
            // Each unpack interleaves [0,2,1,3]. Restore chronological
            // order in every nibble before visiting the surviving starts.
            let mut mask = (bits & 0x9999) | ((bits & 0x2222) << 1) | ((bits & 0x4444) >> 1);
            while mask != 0 {
                self.consider::<LIKELIHOOD>(i + mask.trailing_zeros() as usize, width, peak);
                mask &= mask - 1;
            }
        };
        // Test four groups against the incumbent on entry. A later,
        // higher incumbent can only make an already rejected score lose.
        // Packing the four masks keeps one branch per sixteen windows.
        while i + 16 <= n {
            let mut bits = 0;
            for group in 0..4 {
                bits |= screen(i + 4 * group, target) << (4 * group);
            }
            if bits != 0 {
                visit(i, bits, peak);
                target = threshold(peak.score);
            }
            i += 16;
        }
        while i + 4 <= n {
            let bits = screen(i, target);
            if bits != 0 {
                visit(i, bits, peak);
                target = threshold(peak.score);
            }
            i += 4;
        }
        for j in i..n {
            self.consider::<LIKELIHOOD>(j, width, peak);
        }
    }
}

#[cfg(target_arch = "x86_64")]
#[inline]
#[target_feature(enable = "avx2")]
unsafe fn fold(t: &[f64], period: f64, step: f64, indices: &mut [i32]) {
    use std::arch::x86_64::*;
    let p = _mm256_set1_pd(period);
    let delta = _mm256_set1_pd(step);
    // For positive d the widened reciprocals straddle the exact
    // reciprocal even after rounding. Monotonicity of binary64 rounding
    // then brackets the quotient, including in the subnormal range.
    let bracket = |d: f64| {
        const MARGIN: f64 = 1.0 / (1_u64 << 49) as f64;
        let reciprocal = 1.0 / d;
        (
            _mm256_set1_pd(reciprocal * (1.0 - MARGIN)),
            _mm256_set1_pd(reciprocal * (1.0 + MARGIN)),
        )
    };
    let (cycle_lo, cycle_hi) = bracket(period);
    let (bin_lo, bin_hi) = bracket(step);
    // Exact chunks guarantee four readable doubles and four writable i32s.
    for (times, ids) in t.chunks_exact(4).zip(indices.chunks_exact_mut(4)) {
        let x = _mm256_loadu_pd(times.as_ptr());
        let c = _mm256_floor_pd(_mm256_mul_pd(x, cycle_lo));
        let upper = _mm256_mul_pd(x, cycle_hi);
        // c is in [0, 10^13], so c + 1 is exact.
        let crossed = _mm256_cmp_pd::<_CMP_GE_OQ>(upper, _mm256_add_pd(c, _mm256_set1_pd(1.0)));
        let phase = _mm256_sub_pd(x, _mm256_mul_pd(p, c));
        let low = _mm256_cvttpd_epi32(_mm256_mul_pd(phase, bin_lo));
        let high = _mm256_cvttpd_epi32(_mm256_mul_pd(phase, bin_hi));
        let same = _mm_movemask_epi8(_mm_cmpeq_epi32(low, high));
        let bin = if (_mm256_movemask_pd(crossed) | (same ^ 0xffff)) == 0 {
            low
        } else {
            // Replay both divisions for the whole group if either decision is ambiguous.
            let cycle = _mm256_floor_pd(_mm256_div_pd(x, p));
            let phase = _mm256_sub_pd(x, _mm256_mul_pd(p, cycle));
            _mm256_cvttpd_epi32(_mm256_div_pd(phase, delta))
        };
        _mm_storeu_si128(ids.as_mut_ptr().cast(), bin);
    }
    let end = t.len() / 4 * 4;
    fold_scalar(&t[end..], period, step, &mut indices[end..]);
}

// Dense grids consume indices once. Fold two groups of four and
// immediately add their samples, preserving the order of collisions.
#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2")]
unsafe fn accumulate(
    t: &[f64],
    period: f64,
    step: f64,
    weighted: &[Bin],
    bins: &mut [Bin],
) -> Option<()> {
    const LANES: usize = 8;
    let mut indices = [0; LANES];
    for (times, values) in t.chunks_exact(LANES).zip(weighted.chunks_exact(LANES)) {
        // SAFETY: this function also requires AVX2 and lengths are equal.
        unsafe { fold(times, period, step, &mut indices) };
        for (id, v) in indices.into_iter().zip(values) {
            bins.get_mut(id as u32 as usize + 1)?.add(v);
        }
    }
    let tail = t.len() / LANES * LANES;
    fold_scalar(&t[tail..], period, step, &mut indices);
    for (id, v) in indices.into_iter().zip(&weighted[tail..]) {
        bins.get_mut(id as u32 as usize + 1)?.add(v);
    }
    Some(())
}

fn fold_scalar(t: &[f64], period: f64, step: f64, indices: &mut [i32]) {
    for (id, &x) in indices.iter_mut().zip(t) {
        *id = ((x - period * (x / period).floor()) / step) as i32;
    }
}

// No parallel reduction. Each worker gets an interleaved set of complete
// periods so a sorted list distributes both short and long periods.
fn worker_count(requested: usize, samples: usize, trials: usize, scratch: usize) -> usize {
    if requested == 1 || samples.saturating_mul(trials) < 1_000_000 {
        return 1;
    }
    let cpu = std::thread::available_parallelism().map_or(1, usize::from);
    let cap = if requested == 0 { 8 } else { requested.min(8) };
    cpu.min(cap).min(trials).min((64 << 20) / scratch).max(1)
}

#[allow(clippy::too_many_arguments)]
fn search<const LIKELIHOOD: bool>(
    t: &[f64],
    y: &[f64],
    ivar: &[f64],
    periods: &[f64],
    durations: &[f64],
    oversample: usize,
    simd: bool,
    workers: usize,
) -> Option<([Vec<f64>; 7], usize)> {
    if t.len() != y.len()
        || t.len() != ivar.len()
        || !(2..=2_000_000).contains(&t.len())
        || !(1..=100_000).contains(&periods.len())
        || !(1..=32).contains(&durations.len())
        || !(1..=64).contains(&oversample)
        || !t.iter().all(|&x| (0.0..=1e7).contains(&x))
        || !t.contains(&0.0)
        || !y.iter().all(|x| x.abs() <= 1e30)
        || !ivar.iter().all(|x| (1e-20..=1e30).contains(x))
        || !durations.iter().all(|x| (1e-6..=1e6).contains(x))
    {
        return None;
    }
    let step = durations.iter().copied().fold(f64::INFINITY, f64::min) / oversample as f64;
    let longest = durations.iter().copied().fold(0.0, f64::max);
    if !periods
        .iter()
        .all(|&p| p > longest && p / step <= 1_000_000.0)
    {
        return None;
    }
    // Small grids are cheaper to fill linearly. Decisions are independent
    // for each period, including in interleaved and parallel searches.
    let sparse = |wrap: usize| sparse_grid(wrap, t.len(), oversample);
    let mut size = 0;
    let mut map_size = 0;
    let mut any_sparse = false;
    for &p in periods {
        let wrap = (p / step).ceil() as usize;
        if sparse(wrap) {
            any_sparse = true;
            if wrap <= MAP_LIMIT {
                map_size = map_size.max(wrap + oversample + 1);
            }
        } else {
            size = size.max(wrap + oversample + 1);
        }
    }
    let mut scratch = size * std::mem::size_of::<Bin>() + t.len() * std::mem::size_of::<i32>();
    if any_sparse {
        scratch += Occupied::bytes(map_size)
            + t.len() * std::mem::size_of::<u64>()
            + (t.len() + oversample + 2) * std::mem::size_of::<Change>();
    }
    #[cfg(all(target_os = "linux", target_arch = "x86_64"))]
    let screen = if LIKELIHOOD
        && simd
        && is_x86_feature_detected!("avx2")
        && is_x86_feature_detected!("fma")
    {
        unit::Plan::new(y, ivar, size, durations.len())
    } else {
        None
    };
    #[cfg(all(target_os = "linux", target_arch = "x86_64"))]
    if let Some(plan) = screen {
        scratch += plan.bytes();
    }
    let weighted: Vec<_> = y
        .iter()
        .zip(ivar)
        .map(|(&y, &w)| Bin {
            flux: y * w,
            weight: w,
        })
        .collect();
    let total_flux = weighted.iter().fold(0., |a, v| a + v.flux);
    let total_weight = ivar.iter().fold(0., |a, v| a + v);
    let zero_flux = weighted.iter().all(|x| x.flux == 0.0);
    let workers = worker_count(workers, t.len(), periods.len(), scratch);
    let widths: Vec<_> = durations
        .iter()
        .map(|d| (d / step).round() as usize)
        .collect();
    let ordered = widths.len() > 1 && widths.windows(2).all(|w| w[0] <= w[1]);
    let run = |start: usize| -> Option<Vec<[f64; 7]>> {
        #[cfg(all(target_os = "linux", target_arch = "x86_64"))]
        if !crate::short_stack_mad::short_stack_fp_supported() {
            return None;
        }
        #[cfg(target_arch = "x86_64")]
        let vector = simd && is_x86_feature_detected!("avx2") && cfg!(target_os = "linux");
        #[cfg(not(target_arch = "x86_64"))]
        let _ = simd;
        let mut grid = Grid {
            bins: vec![Bin::default(); size],
            total_flux,
            total_weight,
        };
        #[cfg(all(target_os = "linux", target_arch = "x86_64"))]
        let mut unit = screen.map(unit::Plan::allocate);
        let mut events = if any_sparse {
            Sparse::new(t.len(), oversample, map_size)
        } else {
            Sparse::default()
        };
        // Keep the conservative worker cap above, even if this worker
        // can avoid allocating a sample-sized phase vector.
        #[cfg(not(target_arch = "x86_64"))]
        let vector = false;
        let mut ids = vec![0i32; if any_sparse || !vector { t.len() } else { 0 }];
        let mut out = Vec::with_capacity(periods.len().div_ceil(workers));
        for &p in periods.iter().skip(start).step_by(workers) {
            let wrap = (p / step).ceil() as usize;
            let count = wrap + oversample + 1;
            let mut peak = Peak::default();
            if !vector {
                fold_scalar(t, p, step, &mut ids);
            }
            if sparse(wrap) {
                #[cfg(target_arch = "x86_64")]
                if vector {
                    // SAFETY: AVX2 detected. Sparse periods always allocate ids.
                    unsafe { fold(t, p, step, &mut ids) };
                }
                if widths.iter().any(|&width| width == 0 || width >= count) {
                    return None;
                }
                let ordered_pairs = ordered && !zero_flux;
                #[cfg(target_arch = "x86_64")]
                let batch = if vector && ordered_pairs && t.len() <= short::LIMIT {
                    // SAFETY: AVX2 detected. Valid, sorted widths and nonoverlapping padding.
                    unsafe {
                        short::screen::<LIKELIHOOD>(
                            &ids, &weighted, wrap, oversample, &grid, &widths,
                        )
                    }
                } else {
                    None
                };
                #[cfg(not(target_arch = "x86_64"))]
                let batch = None;
                let selected = if batch.is_some() {
                    batch
                } else {
                    events.build(&ids, &weighted, wrap, oversample)?;
                    if ordered_pairs {
                        events.pairs::<LIKELIHOOD>(&grid, &widths)
                    } else {
                        None
                    }
                };
                if let Some(best) = selected {
                    peak = best;
                } else {
                    for &width in &widths {
                        events.scan::<LIKELIHOOD>(&grid, width, &mut peak);
                        if zero_flux && peak.found {
                            break;
                        }
                    }
                }
            } else {
                let bins = &mut grid.bins[..count];
                bins.fill(Bin::default());
                if vector {
                    #[cfg(target_arch = "x86_64")]
                    // SAFETY: AVX2 detected. weighted and t have equal lengths.
                    unsafe {
                        accumulate(t, p, step, &weighted, bins)?;
                    }
                } else {
                    for (&id, v) in ids.iter().zip(&weighted) {
                        bins.get_mut((id as u32 as usize).checked_add(1)?)?.add(v);
                    }
                }
                // The reference starts at ceil(p/step), overwriting that bin.
                // If wrap == oversample, the last read needs the first padded value.
                for j in 0..oversample {
                    bins[wrap + j] = bins[j + 1];
                }
                let mut sum = bins[0];
                for bin in &mut bins[1..] {
                    sum.flux += bin.flux;
                    sum.weight += bin.weight;
                    *bin = sum;
                }
                #[cfg(all(target_os = "linux", target_arch = "x86_64"))]
                if let Some(filter) = &mut unit {
                    // SAFETY: an admitted plan requires AVX2 and FMA. The
                    // scratch arrays accommodate every dense trial.
                    unsafe { filter.fill(&grid, count) };
                }
                'widths: for &width in &widths {
                    if width == 0 || width >= count {
                        return None;
                    }
                    if zero_flux {
                        // Every eligible score is zero. Strict ties retain the first.
                        for i in 0..count - width {
                            grid.consider::<LIKELIHOOD>(i, width, &mut peak);
                            if peak.found {
                                break 'widths;
                            }
                        }
                        continue;
                    }
                    #[cfg(all(target_os = "linux", target_arch = "x86_64"))]
                    if let Some(filter) = &unit {
                        // SAFETY: admission guarantees AVX2, FMA and unit
                        // weights. This dense trial was just filled.
                        unsafe { filter.scan(&grid, count, width, &mut peak) };
                        continue;
                    }
                    #[cfg(target_arch = "x86_64")]
                    if vector && is_x86_feature_detected!("fma") {
                        // SAFETY: AVX2 and FMA detected and width < count <= the grid length.
                        unsafe {
                            grid.scan::<LIKELIHOOD>(count, width, &mut peak);
                        }
                        continue;
                    }
                    for i in 0..count - width {
                        grid.consider::<LIKELIHOOD>(i, width, &mut peak);
                    }
                }
            }
            // Astropy leaves some result slots unspecified if there was no valid model.
            if !peak.found {
                return None;
            }
            let duration = peak.width as f64 * step;
            let phase = (peak.start as f64 * step + 0.5 * duration) % p;
            let fields = [
                peak.score,
                peak.depth,
                peak.error,
                duration,
                phase,
                peak.depth / peak.error,
                peak.log_like,
            ];
            out.push(fields);
        }
        Some(out)
    };
    let mut out = std::array::from_fn(|_| Vec::with_capacity(periods.len()));
    let mut emit = |fields: [f64; 7]| {
        for (a, v) in out.iter_mut().zip(fields) {
            a.push(v);
        }
    };
    if workers == 1 {
        for fields in run(0)? {
            emit(fields);
        }
    } else {
        let columns = std::thread::scope(|scope| {
            let mut handles = Vec::new();
            for k in 1..workers {
                let run = &run;
                handles.push(
                    std::thread::Builder::new()
                        .spawn_scoped(scope, move || run(k))
                        .ok()?,
                );
            }
            let mut results = vec![run(0)?];
            for handle in handles {
                results.push(handle.join().ok()??);
            }
            Some(results)
        })?;
        for i in 0..periods.len() {
            emit(columns[i % workers][i / workers]);
        }
    }
    Some((out, workers))
}

#[pyfunction(signature=(t,y,ivar,periods,durations,oversample,likelihood=true,workers=1,report_workers=false))]
#[allow(clippy::too_many_arguments)]
pub(crate) fn bls_likelihood<'py>(
    py: Python<'py>,
    t: PyReadonlyArray1<'py, f64>,
    y: PyReadonlyArray1<'py, f64>,
    ivar: PyReadonlyArray1<'py, f64>,
    periods: PyReadonlyArray1<'py, f64>,
    durations: PyReadonlyArray1<'py, f64>,
    oversample: usize,
    likelihood: bool,
    workers: usize,
    report_workers: bool,
) -> PyResult<Option<Bound<'py, PyTuple>>> {
    let t = crate::owned_f64(&t)?;
    let y = crate::owned_f64(&y)?;
    let w = crate::owned_f64(&ivar)?;
    let p = crate::owned_f64(&periods)?;
    let d = crate::owned_f64(&durations)?;
    let result = py.detach(move || {
        if likelihood {
            search::<true>(&t, &y, &w, &p, &d, oversample, true, workers)
        } else {
            search::<false>(&t, &y, &w, &p, &d, oversample, true, workers)
        }
    });
    result
        .map(|(arrays, used)| {
            let columns = PyTuple::new(py, arrays.map(|a| a.into_pyarray(py)))?;
            if report_workers {
                PyTuple::new(py, [columns.into_any(), used.into_pyobject(py)?.into_any()])
            } else {
                Ok(columns)
            }
        })
        .transpose()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn grid_selection_and_workspace() {
        assert!(!sparse_grid(511, 64, 10));
        assert!(sparse_grid(512, 64, 10));
        assert!(!sparse_grid(64, 2, 64));
        assert!(sparse_grid(MAP_LIMIT, 4096, 64));
        assert!(!sparse_grid(MAP_LIMIT + 1, 4096, 64));
        assert!(sparse_grid(4096 * 32, 4096, 64));
        assert_eq!(Occupied::bytes(0), 0);
        assert_eq!(Occupied::bytes(MAP_LIMIT + 65), 32833 * 16 + (514 + 9) * 8);
    }

    #[test]
    fn bitmap_matches_sort_and_clears_across_pages() {
        let mut mapped = Sparse::new(128, 64, MAP_LIMIT + 65);
        let mut ordered = Sparse::new(128, 64, 0);
        for wrap in [32768, 4096, 65, 128, 8193, 4097, 32768] {
            for pad in [64, 1, 7, 63] {
                let last = wrap + pad;
                let mut ids: Vec<_> = [
                    1,
                    2,
                    63,
                    64,
                    65,
                    127,
                    128,
                    4095,
                    4096,
                    4097,
                    8191,
                    8192,
                    8193,
                    wrap - 1,
                    wrap,
                    last - 1,
                    last,
                ]
                .into_iter()
                .filter(|&p| p <= last)
                .map(|p| p as i32 - 1)
                .collect();
                ids.reverse();
                let ids = ids.repeat(4);
                let points: Vec<_> = (0..ids.len())
                    .map(|i| Bin {
                        flux: [1e30, 1.0, -1e30, -0.0][i / (ids.len() / 4)],
                        weight: [1e30, 1., 0.25][i % 3],
                    })
                    .collect();
                let snapshot = |s: &mut Sparse| {
                    s.build(&ids, &points, wrap, pad).unwrap();
                    s.changes
                        .iter()
                        .map(|c| (c.position, c.bin.flux.to_bits(), c.bin.weight.to_bits()))
                        .collect::<Vec<_>>()
                };
                assert_eq!(snapshot(&mut mapped), snapshot(&mut ordered));
                assert!(mapped
                    .occupied
                    .bins
                    .iter()
                    .all(|v| v.flux.to_bits() == 0 && v.weight.to_bits() == 0));
                assert!(mapped
                    .occupied
                    .words
                    .iter()
                    .chain(&mapped.occupied.pages)
                    .all(|&v| v == 0));
            }
        }
    }

    #[cfg(target_arch = "x86_64")]
    #[test]
    fn bracketed_fold_matches_division_at_edges_and_tails() {
        if !is_x86_feature_detected!("avx2") {
            return;
        }
        for (period, step) in [
            (1.00000000001e-6, 1e-6 / 64.),
            (17.02349, 1. / 2880.),
            (1.0, 1e-6),
            (300., 0.005),
            (1e12, 1e6),
        ] {
            let mut t = vec![0., -0., f64::from_bits(1), f64::MIN_POSITIVE, 1e7];
            for cycle in [0., 1., 11., 1023., 1e6, 1e12] {
                for k in 0..=512 {
                    let x: f64 = cycle * period + k as f64 * step;
                    if x > 0. && x < 1e7 {
                        t.extend([
                            f64::from_bits(x.to_bits() - 1),
                            x,
                            f64::from_bits(x.to_bits() + 1),
                        ]);
                    }
                }
            }
            for start in 0..4 {
                let times = &t[start..];
                let mut scalar = vec![0; times.len()];
                let mut simd = vec![0; times.len()];
                fold_scalar(times, period, step, &mut scalar);
                // SAFETY: AVX2 checked above, equal input and output lengths.
                unsafe { fold(times, period, step, &mut simd) };
                assert_eq!(scalar, simd);
            }
        }
    }

    #[test]
    fn subnormal_squared_snr_does_not_suppress_a_better_later_lane() {
        let t: Vec<_> = (0..32).map(|i| i as f64 / 8.).collect();
        let y = [-9e-178, 1.9e-177, 0., 0., -1e-177, 0., 0., 0.].repeat(4);
        for simd in [false, true] {
            let (out, _) =
                search::<false>(&t, &y, &[9e29; 32], &[1.; 8], &[0.125], 1, simd, 1).unwrap();
            assert_eq!(out[4], [0.5625; 8]);
            assert!((out[0][0] * out[0][0]).is_subnormal());
        }
    }

    #[test]
    fn lanes_match_scalar_at_wrap_ties_and_tail() {
        compare_lanes::<true>();
        compare_lanes::<false>();
    }

    fn compare_lanes<const LIKELIHOOD: bool>() {
        let t: Vec<_> = (0..259).map(|i| i as f64 / 16.).collect();
        let w: Vec<_> = (0..259).map(|i| 1. + (i % 9) as f64).collect();
        for y in [vec![0.; 259], (0..259).map(|i| (i as f64).sin()).collect()] {
            for oversample in 1..=12 {
                let run = |v| {
                    search::<LIKELIHOOD>(
                        &t,
                        &y,
                        &w,
                        &[1., 1.001, 1.1249999999999998, 2.],
                        &[0.125, 0.25, 0.375],
                        oversample,
                        v,
                        1,
                    )
                    .unwrap()
                    .0
                };
                assert_eq!(
                    run(true).map(|x| x.into_iter().map(f64::to_bits).collect::<Vec<_>>()),
                    run(false).map(|x| x.into_iter().map(f64::to_bits).collect::<Vec<_>>())
                );
            }
        }
    }

    fn compare_changes<const LIKELIHOOD: bool>(
        ids: &[i32],
        weighted: &[Bin],
        wrap: usize,
        pad: usize,
    ) {
        let count = wrap + pad + 1;
        let mut bins = vec![Bin::default(); count];
        let mut total = Bin::default();
        for (&id, point) in ids.iter().zip(weighted) {
            bins[id as usize + 1].add(point);
            total.add(point);
        }
        for j in 0..pad {
            bins[wrap + j] = bins[j + 1];
        }
        for i in 1..count {
            let previous = bins[i - 1];
            bins[i].add(&previous);
        }
        let mut events = Sparse::new(ids.len(), pad, count);
        events.build(ids, weighted, wrap, pad).unwrap();
        for (i, bin) in bins.iter().enumerate() {
            let prefix = events
                .changes
                .iter()
                .rev()
                .find(|c| c.position <= i)
                .unwrap()
                .bin;
            assert_eq!(prefix.flux.to_bits(), bin.flux.to_bits());
            assert_eq!(prefix.weight.to_bits(), bin.weight.to_bits());
        }
        let grid = Grid {
            bins,
            total_flux: total.flux,
            total_weight: total.weight,
        };
        let state = |p: &Peak| {
            (
                p.found,
                p.start,
                p.width,
                [p.score, p.depth, p.error, p.log_like].map(f64::to_bits),
            )
        };
        for width in 1..count {
            let mut reference = Peak::default();
            let mut actual = Peak::default();
            for i in 0..count - width {
                grid.consider::<LIKELIHOOD>(i, width, &mut reference);
            }
            events.scan::<LIKELIHOOD>(&grid, width, &mut actual);
            assert_eq!(state(&reference), state(&actual));
        }
        for start in 1..count {
            let mut widths: Vec<_> = (start..count).step_by(2).collect();
            widths.push(count - 1);
            let mut reference = Peak::default();
            for &width in &widths {
                for i in 0..count - width {
                    grid.consider::<LIKELIHOOD>(i, width, &mut reference);
                }
            }
            #[cfg(target_arch = "x86_64")]
            if is_x86_feature_detected!("avx2") {
                // SAFETY: AVX2 detected. Enumerate every four-row placement.
                let batch = unsafe {
                    short::screen::<LIKELIHOOD>(ids, weighted, wrap, pad, &grid, &widths)
                };
                assert_eq!(state(&reference), state(&batch.unwrap()));
            }
            if let Some(best) = events.pairs::<LIKELIHOOD>(&grid, &widths) {
                assert_eq!(state(&reference), state(&best));
            }
        }
    }

    #[test]
    fn dense_cluster_exhausts_pair_budget() {
        let mut events = Sparse::new(100, 2, 0);
        let ids: Vec<_> = (0..100).collect();
        let samples = [Bin {
            flux: 1.0,
            weight: 1.0,
        }; 100];
        events.build(&ids, &samples, 10000, 2).unwrap();
        let grid = Grid {
            bins: vec![],
            total_flux: 100.,
            total_weight: 100.,
        };
        assert!(events.pairs::<true>(&grid, &[20, 30]).is_none());
    }

    #[test]
    fn all_four_sample_placements_match_literal_scan() {
        let points = [
            Bin {
                flux: 1e20,
                weight: 4.0,
            },
            Bin {
                flux: -1e20,
                weight: 2.0,
            },
            Bin {
                flux: -3.0,
                weight: 1.0,
            },
            Bin {
                flux: 3.0,
                weight: 1.0,
            },
        ];
        // Include positions overwritten by padding and the final unpadded slot.
        for pad in 1usize..=3 {
            let base = 4 + pad;
            for mut code in 0..base.pow(4u32) {
                let ids: [i32; 4] = std::array::from_fn(|_| {
                    let id = code % base;
                    code /= base;
                    id as i32
                });
                compare_changes::<true>(&ids, &points, 4, pad);
                compare_changes::<false>(&ids, &points, 4, pad);
            }
        }
    }

    #[test]
    fn reject_invalid_sparse_indices_and_reset_scratch() {
        let mut events = Sparse::new(3, 1, 102);
        let weighted = [Bin {
            flux: -1.0,
            weight: 2.0,
        }; 3];
        for id in [-1, 101, i32::MAX] {
            assert!(events.build(&[0, 1, id], &weighted, 100, 1).is_none());
            events.build(&[99, 99, 99], &weighted, 100, 1).unwrap();
            assert_eq!(events.changes.len(), 2);
        }
    }
}
