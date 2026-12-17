//! Independent queries in SIMD lanes. Each lane adds samples in their
//! original order, with no contraction in the Gaussian or its reduction.
//!
//! The exponential's reduction and coefficients follow the N=128,
//! order-five exp of Arm Optimized Routines v24.05 (math/exp.c and
//! math/exp_data.c), Copyright (c) 2018-2023, Arm Limited, MIT.
//! See src/rastropy/THIRD_PARTY_NOTICES.txt. The table is generated
//! independently from 2^(i/128) by the accompanying decimal script.

use super::exp_table::{SCALE, TAIL};
use std::arch::x86_64::*;
use std::sync::OnceLock;

// Two vector lengths, one arithmetic schedule. The masked index is
// independent in each lane. Loads and stores only use [f64; W] locals.
macro_rules! kernel {
    ($features:literal) => {
        #[inline]
        #[target_feature(enable = $features)]
        unsafe fn exponential(x: Vector) -> Vector {
            // The scalar range-reduction here is for -512 < x <= 0. The
            // uncommon deeper tail uses the system function, including zero.
            if deep(x) {
                return slow(x);
            }
            // For |x| <= 2^-54 the reference returns one. In that range
            // k = 0 and 1 + (x + O(x*x)) rounds to one, including the tie.
            let shift = splat(6755399441055744.0);
            let biased = fma(x, splat(184.6649652337873), shift);
            let k = sub(biased, shift);
            let bits = words(biased);
            let i = and(bits, int(127));
            // SAFETY: both gather offsets are always 0..=127 in 128-element
            // i64 tables, with the hardware byte scale set to sizeof(i64).
            let scale = floats(iadd(gather(i, SCALE.as_ptr()), shl::<45>(bits)));
            let tail = floats(gather(i, TAIL.as_ptr()));
            let r = fma(k, splat(-0.005415212348111709), x);
            let r = fma(k, splat(-1.2864023111638346e-14), r);
            let r2 = mul(r, r);
            let c23 = fma(r, splat(0.16666666666665886), splat(0.49999999999996786));
            let c45 = fma(r, splat(0.008333335853059549), splat(0.0416666808410674));
            let a = fma(r2, c23, add(tail, r));
            let b = fma(mul(r2, r2), c45, a);
            fma(scale, b, scale)
        }

        #[cold]
        #[inline(never)]
        #[target_feature(enable = $features)]
        unsafe fn slow(x: Vector) -> Vector {
            // Each load or store spans exactly W doubles of a local array.
            let mut a = [0.0; W];
            store(a.as_mut_ptr(), x);
            load(a.map(f64::exp).as_ptr())
        }

        #[inline]
        #[target_feature(enable = $features)]
        pub(super) unsafe fn sum(
            p: &[f64],
            w: &[f64],
            q: &[f64],
            diag: [f64; 2],
            out: &mut [f64],
        ) -> Option<()> {
            let norm = splat((1.0 / std::f64::consts::TAU) / diag[0] / diag[1]);
            for (queries, target) in q.chunks(2 * W).zip(out.chunks_mut(W)) {
                let mut x = [queries[0]; W];
                let mut y = [queries[1]; W];
                for (j, pair) in queries.chunks_exact(2).enumerate() {
                    x[j] = pair[0];
                    y[j] = pair[1];
                }
                let x = load(x.as_ptr());
                let y = load(y.as_ptr());
                let mut sums = zero();
                for (row, &weight) in p.chunks_exact(2).zip(w) {
                    let dx = sub(splat(row[0]), x);
                    let dy = sub(splat(row[1]), y);
                    let square = add(mul(dx, dx), mul(dy, dy));
                    let terms = exponential(mul(square, splat(-0.5)));
                    let density = mul(terms, norm);
                    sums = add(sums, mul(splat(weight), density));
                }
                let mut v = [0.0; W];
                store(v.as_mut_ptr(), sums);
                for (to, value) in target.iter_mut().zip(v) {
                    if !value.is_normal() || value <= 0.0 {
                        return None;
                    }
                    *to = value;
                }
            }
            Some(())
        }

        #[target_feature(enable = $features)]
        pub(super) unsafe fn verify(batches: usize) -> bool {
            let mut seed = 0xdea9_04ae_c534_ba47_u64;
            for j in 0..batches {
                let mut input = [0.0; W];
                for (idx, x) in input.iter_mut().enumerate() {
                    seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1);
                    let fraction = (seed >> 11) as f64 / 9007199254740992.0;
                    *x = match j % 8 {
                        0 => -fraction * 512.0,
                        1 => -fraction * 0.005,
                        2 => -f64::from_bits(seed % 0x3c90_0000_0000_0001),
                        3 => {
                            // Values on either side of a table boundary.
                            let edge =
                                ((seed % 94000) as f64 + 0.5) * (std::f64::consts::LN_2 / 128.);
                            -f64::from_bits(edge.to_bits() - 1 + (idx % 3) as u64)
                        }
                        4 if j == 4 => [-0.0, -512.0, -511.99999999999994, -740.0][idx % 4],
                        _ => -fraction * 64.0,
                    };
                }
                let mut actual = [0.0; W];
                store(actual.as_mut_ptr(), exponential(load(input.as_ptr())));
                if actual
                    .iter()
                    .zip(input)
                    .any(|(a, b)| a.to_bits() != b.exp().to_bits())
                {
                    return false;
                }
            }
            true
        }
    };
}
mod four {
    use super::*;
    use std::arch::x86_64::{
        _mm256_add_epi64 as iadd, _mm256_add_pd as add, _mm256_and_si256 as and,
        _mm256_castpd_si256 as words, _mm256_castsi256_pd as floats, _mm256_fmadd_pd as fma,
        _mm256_loadu_pd as load, _mm256_mul_pd as mul, _mm256_set1_epi64x as int,
        _mm256_set1_pd as splat, _mm256_setzero_pd as zero, _mm256_slli_epi64 as shl,
        _mm256_storeu_pd as store, _mm256_sub_pd as sub,
    };
    type Vector = __m256d;
    const W: usize = 4;

    #[inline]
    #[target_feature(enable = "avx2,fma")]
    unsafe fn deep(x: Vector) -> bool {
        _mm256_movemask_pd(_mm256_cmp_pd::<_CMP_LE_OQ>(x, splat(-512.0))) != 0
    }
    #[inline]
    #[target_feature(enable = "avx2,fma")]
    unsafe fn gather(indices: __m256i, ptr: *const i64) -> __m256i {
        _mm256_i64gather_epi64::<8>(ptr, indices)
    }
    kernel!("avx2,fma");
}
#[cfg(rastropy_avx512_intrinsics)]
#[clippy::msrv = "1.89.0"]
mod eight {
    use super::*;
    use std::arch::x86_64::{
        _mm512_add_epi64 as iadd, _mm512_add_pd as add, _mm512_and_si512 as and,
        _mm512_castpd_si512 as words, _mm512_castsi512_pd as floats, _mm512_fmadd_pd as fma,
        _mm512_loadu_pd as load, _mm512_mul_pd as mul, _mm512_set1_epi64 as int,
        _mm512_set1_pd as splat, _mm512_setzero_pd as zero, _mm512_slli_epi64 as shl,
        _mm512_storeu_pd as store, _mm512_sub_pd as sub,
    };
    type Vector = __m512d;
    const W: usize = 8;

    #[inline]
    #[target_feature(enable = "avx512f")]
    unsafe fn deep(x: Vector) -> bool {
        _mm512_cmp_pd_mask::<_CMP_LE_OQ>(x, splat(-512.0)) != 0
    }
    #[inline]
    #[target_feature(enable = "avx512f")]
    unsafe fn gather(indices: __m512i, ptr: *const i64) -> __m512i {
        _mm512_i64gather_epi64::<8>(indices, ptr)
    }
    kernel!("avx512f");
}

/// The scalar libm implementation depends on both the system build and
/// CPU selection. Sample near range boundaries as well as ordinary data.
/// This check rejects incompatible implementations, but is not exhaustive.
pub(super) fn select() -> usize {
    if !crate::short_stack_mad::short_stack_fp_supported() {
        return 1;
    }
    static LANES: OnceLock<usize> = OnceLock::new();
    *LANES.get_or_init(|| {
        // SAFETY: glibc provides a process-lifetime, NUL-terminated string.
        extern "C" {
            fn gnu_get_libc_version() -> *const std::ffi::c_char;
        }
        let version = unsafe { std::ffi::CStr::from_ptr(gnu_get_libc_version()) }.to_bytes();
        if !matches!(version, b"2.39" | b"2.43")
            || !is_x86_feature_detected!("fma")
            || !is_x86_feature_detected!("avx2")
        {
            return 1;
        }
        // SAFETY: CPU and OS support checked above and before the 512-bit call.
        #[cfg(rastropy_avx512_intrinsics)]
        if is_x86_feature_detected!("avx512f") && unsafe { eight::verify(4096) } {
            return 8;
        }
        if unsafe { four::verify(8192) } {
            4
        } else {
            1
        }
    })
}

pub(super) fn density(
    width: usize,
    p: &[f64],
    w: &[f64],
    q: &[f64],
    diag: [f64; 2],
    out: &mut [f64],
) -> Option<()> {
    // SAFETY: select() returns these widths only after feature detection.
    // All memory used by the intrinsics is local or a bounded table gather.
    match width {
        #[cfg(rastropy_avx512_intrinsics)]
        8 if select() == 8 => unsafe { eight::sum(p, w, q, diag, out) },
        4 if select() == 4 => unsafe { four::sum(p, w, q, diag, out) },
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn compare_selected_exponential_to_system_over_a_million_arguments() {
        // Exercise far more values than the dispatch probe. On an unknown
        // libc or CPU the public implementation stays with ordered_sum.
        match select() {
            1 => {}
            4 => {
                // SAFETY: select checked CPU support.
                assert!(unsafe { four::verify(1 << 18) });
            }
            #[cfg(rastropy_avx512_intrinsics)]
            8 => {
                // SAFETY: select checked CPU support.
                assert!(unsafe { eight::verify(1 << 17) });
            }
            _ => unreachable!(),
        }
    }
}
