//! Fast box least squares search following Astropy 7.2.4 bls.c (BSD-3, see LICENSE).
//! Each independent period retains the original accumulation and tie order.
use numpy::{IntoPyArray, PyReadonlyArray1};
use pyo3::prelude::*;
use pyo3::types::PyTuple;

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

struct Grid {
    bins: Vec<Bin>,
    total_flux: f64,
    total_weight: f64,
}

impl Grid {
    #[inline]
    fn consider<const LIKELIHOOD: bool>(&self, i: usize, width: usize, peak: &mut Peak) {
        let w = self.bins[i + width].weight - self.bins[i].weight;
        let rest = self.total_weight - w;
        if w < f64::EPSILON || rest < f64::EPSILON {
            return;
        }
        let y = self.bins[i + width].flux - self.bins[i].flux;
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
        if !peak.found || score > peak.score {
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
    #[target_feature(enable = "avx2")]
    unsafe fn scan<const LIKELIHOOD: bool>(&self, count: usize, width: usize, peak: &mut Peak) {
        use std::arch::x86_64::*;
        let n = count - width;
        let total = _mm256_set1_pd(self.total_flux);
        let weight = _mm256_set1_pd(self.total_weight);
        let eps = _mm256_set1_pd(f64::EPSILON);
        let zero = _mm256_setzero_pd();
        // The right side can amplify a rounded subnormal score squared
        // by up to 2e111. Do not prune anywhere near that regime, even
        // when the final products on both sides would be normal.
        let tiny = _mm256_set1_pd(1e-170);
        // A positive depth times w*rest is bounded by
        // w*max(0, total-y) + rest*max(0, -y). Never rank by this bound.
        // Use a relative safety margin, floor the left side far above
        // subnormals, and cap the right side to prevent overflow. See
        // docs/transit-search.md for the two inequalities and error bounds.
        let threshold = |score: f64| {
            let base = if LIKELIHOOD {
                2.0 * score
            } else {
                score * score
            };
            _mm256_set1_pd((1.0 - 1e-10) * base.min(1e148))
        };
        let mut target = threshold(peak.score);
        let mut i = 0;
        // Two unaligned loads span four repr(C) bins at each end.
        // The caller guarantees width < count <= self.bins.len().
        while i + 4 <= n {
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
            let rest = _mm256_sub_pd(weight, w);
            let valid = _mm256_and_pd(
                _mm256_cmp_pd::<_CMP_GE_OQ>(w, eps),
                _mm256_cmp_pd::<_CMP_GE_OQ>(rest, eps),
            );
            let upper = _mm256_sub_pd(
                _mm256_mul_pd(w, _mm256_max_pd(zero, _mm256_sub_pd(total, y))),
                _mm256_mul_pd(rest, _mm256_min_pd(zero, y)),
            );
            let left = _mm256_max_pd(tiny, _mm256_mul_pd(upper, upper));
            let factor = if LIKELIHOOD {
                rest
            } else {
                _mm256_add_pd(w, rest)
            };
            let right = _mm256_mul_pd(_mm256_mul_pd(w, target), _mm256_mul_pd(rest, factor));
            let maybe = _mm256_cmp_pd::<_CMP_GE_OQ>(left, right);
            let bits = _mm256_movemask_pd(_mm256_and_pd(maybe, valid));
            if bits != 0 {
                // Unpack interleaves 128-bit lanes as [0,2,1,3]. Undo
                // this order before testing possible winners or equal scores.
                let mut mask = (bits & 9) | ((bits & 2) << 1) | ((bits & 4) >> 1);
                while mask != 0 {
                    self.consider::<LIKELIHOOD>(i + mask.trailing_zeros() as usize, width, peak);
                    mask &= mask - 1;
                }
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
#[target_feature(enable = "avx2")]
unsafe fn fold(t: &[f64], period: f64, step: f64, indices: &mut [i32]) {
    use std::arch::x86_64::*;
    let p = _mm256_set1_pd(period);
    let delta = _mm256_set1_pd(step);
    // Exact chunks guarantee four readable doubles and four writable i32s.
    for (times, ids) in t.chunks_exact(4).zip(indices.chunks_exact_mut(4)) {
        let x = _mm256_loadu_pd(times.as_ptr());
        let cycle = _mm256_floor_pd(_mm256_div_pd(x, p));
        let phase = _mm256_sub_pd(x, _mm256_mul_pd(p, cycle));
        let bin = _mm256_cvttpd_epi32(_mm256_div_pd(phase, delta));
        _mm_storeu_si128(ids.as_mut_ptr().cast(), bin);
    }
    for i in (t.len() / 4 * 4)..t.len() {
        indices[i] = ((t[i] - period * (t[i] / period).floor()) / step) as i32;
    }
}

fn fold_scalar(t: &[f64], period: f64, step: f64, indices: &mut [i32]) {
    for (id, &x) in indices.iter_mut().zip(t) {
        *id = ((x - period * (x / period).floor()) / step) as i32;
    }
}

// No parallel reduction. Each worker gets an interleaved set of complete
// periods so a sorted list distributes both short and long periods.
fn worker_count(requested: usize, samples: usize, trials: usize, size: usize) -> usize {
    if requested == 1 || samples.saturating_mul(trials) < 1_000_000 {
        return 1;
    }
    let cpu = std::thread::available_parallelism().map_or(1, usize::from);
    let cap = if requested == 0 { 8 } else { requested.min(8) };
    let scratch = size * std::mem::size_of::<Bin>() + samples * std::mem::size_of::<i32>();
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
    let max = periods.iter().copied().fold(0.0, f64::max);
    let size = (max / step).ceil() as usize + oversample + 1;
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
    let workers = worker_count(workers, t.len(), periods.len(), size);
    let widths: Vec<_> = durations
        .iter()
        .map(|d| (d / step).round() as usize)
        .collect();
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
        let mut ids = vec![0i32; t.len()];
        let mut out = Vec::with_capacity(periods.len().div_ceil(workers));
        for &p in periods.iter().skip(start).step_by(workers) {
            let wrap = (p / step).ceil() as usize;
            let count = wrap + oversample + 1;
            let bins = &mut grid.bins[..count];
            bins.fill(Bin::default());
            #[cfg(target_arch = "x86_64")]
            if vector {
                // SAFETY: AVX2 is present and ids has exactly one slot per sample.
                unsafe {
                    fold(t, p, step, &mut ids);
                }
            } else {
                fold_scalar(t, p, step, &mut ids);
            }
            #[cfg(not(target_arch = "x86_64"))]
            fold_scalar(t, p, step, &mut ids);
            // Retain sample order even when multiple lanes land in one bin.
            for (&id, v) in ids.iter().zip(&weighted) {
                let a = bins.get_mut((id as u32 as usize).checked_add(1)?)?;
                a.add(v);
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
            let mut peak = Peak::default();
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
                #[cfg(target_arch = "x86_64")]
                if vector {
                    // SAFETY: runtime feature check and width < count <= the grid length.
                    unsafe {
                        grid.scan::<LIKELIHOOD>(count, width, &mut peak);
                    }
                    continue;
                }
                for i in 0..count - width {
                    grid.consider::<LIKELIHOOD>(i, width, &mut peak);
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
}
