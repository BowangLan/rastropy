//! Reduce independent leave-one-out rows in parallel lanes. Keep the same
//! eight running totals, binary tree, and scalar tail as NumPy within a row.
//! No reassociation between omission indices or fused multiply-adds.

use std::arch::x86_64::*;

pub(super) fn width() -> usize {
    #[cfg(rastropy_avx512_intrinsics)]
    if is_x86_feature_detected!("avx512f") {
        return 8;
    }
    if is_x86_feature_detected!("avx") {
        4
    } else {
        1
    }
}

pub(super) fn compute(input: &[f64], sums: &mut [f64]) -> bool {
    // SAFETY: width checks CPU and OS support for the selected vector type.
    match width() {
        #[cfg(rastropy_avx512_intrinsics)]
        8 => unsafe { eight::run(input, sums) },
        4 => unsafe { four::run(input, sums) },
        _ => return false,
    }
    true
}

macro_rules! kernel {
    ($feature:literal,$w:literal) => {
        // For consecutive omissions i..i+W, only slots i..i+W-1
        // differ across lanes. All source accesses use slice indexing.
        #[inline]
        #[target_feature(enable = $feature)]
        unsafe fn slot(x: &[f64], i: usize, j: usize) -> Vector {
            if j < i {
                return splat(x[j]);
            }
            if j >= i + $w - 1 {
                return splat(x[j + 1]);
            }
            let values: [f64; $w] = std::array::from_fn(|k| x[j + usize::from(j >= i + k)]);
            // SAFETY: this unaligned load reads exactly the local array.
            load(values.as_ptr())
        }

        #[inline]
        #[target_feature(enable = $feature)]
        unsafe fn square(x: Vector, mean: Vector) -> Vector {
            let d = sub(x, mean);
            mul(d, d)
        }

        // A variable subtree has n+1 inputs. Fixed siblings have n, and
        // their contiguous slices need no omission tests at all.
        #[target_feature(enable = $feature)]
        unsafe fn partial<const VARIABLE: bool>(x: &[f64], i: usize, mean: Vector) -> Vector {
            let n = x.len() - usize::from(VARIABLE);
            if n > 128 {
                let mid = n / 16 * 8;
                if !VARIABLE {
                    return add(
                        partial::<false>(&x[..mid], 0, mean),
                        partial::<false>(&x[mid..], 0, mean),
                    );
                }
                // Both i and mid are multiples of the lane count, so a
                // group can never straddle the shortened row's split.
                if i < mid {
                    return add(
                        partial::<true>(&x[..=mid], i, mean),
                        partial::<false>(&x[mid + 1..], 0, mean),
                    );
                }
                return add(
                    partial::<false>(&x[..mid], 0, mean),
                    partial::<true>(&x[mid..], i - mid, mean),
                );
            }
            // In the admitted domain all squared values are nonnegative
            // and finite. Adding the first square to +0 preserves its bits.
            let mut a = [splat(0.); 8];
            let stop = n / 8 * 8;
            if VARIABLE {
                for j in 0..stop {
                    a[j % 8] = add(a[j % 8], square(slot(x, i, j), mean));
                }
            } else {
                for row in x.chunks_exact(8) {
                    for j in 0..8 {
                        a[j] = add(a[j], square(splat(row[j]), mean));
                    }
                }
            }
            let mut total = add(
                add(add(a[0], a[1]), add(a[2], a[3])),
                add(add(a[4], a[5]), add(a[6], a[7])),
            );
            for j in stop..n {
                let value = if VARIABLE { slot(x, i, j) } else { splat(x[j]) };
                total = add(total, square(value, mean));
            }
            total
        }

        #[target_feature(enable = $feature)]
        pub(super) unsafe fn run(x: &[f64], sums: &mut [f64]) {
            debug_assert_eq!(x.len(), sums.len());
            let divisor = splat((x.len() - 1) as f64);
            for (packet, out) in sums.chunks_mut($w).enumerate() {
                // Pad the final packet privately. No lane reads another
                // lane and only actual omissions are written to the output.
                let mut local = [0.; $w];
                local[..out.len()].copy_from_slice(out);
                // SAFETY: load and store use the full local array, even
                // when out is shorter than the register.
                let means = divide(load(local.as_ptr()), divisor);
                let sum = partial::<true>(x, packet * $w, means);
                store(local.as_mut_ptr(), divide(sum, divisor));
                out.copy_from_slice(&local[..out.len()]);
            }
        }
    };
}

mod four {
    use super::{
        __m256d as Vector, _mm256_add_pd as add, _mm256_div_pd as divide, _mm256_loadu_pd as load,
        _mm256_mul_pd as mul, _mm256_set1_pd as splat, _mm256_storeu_pd as store,
        _mm256_sub_pd as sub,
    };
    kernel!("avx", 4);
}

#[cfg(rastropy_avx512_intrinsics)]
#[clippy::msrv = "1.89.0"]
mod eight {
    use super::{
        __m512d as Vector, _mm512_add_pd as add, _mm512_div_pd as divide, _mm512_loadu_pd as load,
        _mm512_mul_pd as mul, _mm512_set1_pd as splat, _mm512_storeu_pd as store,
        _mm512_sub_pd as sub,
    };
    kernel!("avx512f", 8);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_lane_matches_materialized_variance() {
        // Always exercise AVX when present, even on AVX-512 machines.
        type Kernel = unsafe fn(&[f64], &mut [f64]);
        let mut routines: Vec<(usize, Kernel)> = Vec::new();
        if is_x86_feature_detected!("avx") {
            routines.push((4, four::run));
        }
        #[cfg(rastropy_avx512_intrinsics)]
        if is_x86_feature_detected!("avx512f") {
            routines.push((8, eight::run));
        }
        assert_eq!(width(), routines.last().map_or(1, |r| r.0));
        if routines.is_empty() {
            return;
        }
        for n in (2..=33)
            .chain(123..=140)
            .chain(250..=265)
            .chain(508..=525)
            .chain(1022..=1033)
        {
            let values: Vec<_> = (0..n)
                .map(|j| {
                    let t = (j % 29) as f64;
                    match n % 4 {
                        0 => [1e70, t, -1e70, -0., -1., 3.5][j % 6],
                        1 => 1e10 + t * 2e-6,
                        2 => (t - 11.) * 1e-161,
                        _ => (t - 9.) / (1. + j as f64),
                    }
                })
                .collect();
            let mut sums = Vec::new();
            let mut expected = Vec::new();
            for omitted in 0..n {
                let mut row = values.clone();
                row.remove(omitted);
                let sum = crate::pairwise_sum(&row) + 0.;
                sums.push(sum);
                let mean = sum / row.len() as f64;
                let var = crate::variance(&row, mean, 0, &mut Vec::new(), false);
                expected.push(var.to_bits());
            }
            for &(w, run) in &routines {
                let mut got = sums.clone();
                // SAFETY: registered only on hosts supporting the required ISA.
                unsafe { run(&values, &mut got) };
                for (i, v) in got.iter().enumerate() {
                    assert_eq!(v.to_bits(), expected[i], "width={w} n={n} deletion={i}");
                }
            }
        }
    }
}
