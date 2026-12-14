//! Integer-only mapping/counting. No float intrinsic or arithmetic is used.
//! The caller detects CPU+OS AVX2 support and completes canonical-mask and
//! partition preflight. All segments are mapped before any float view is made.

use super::Word;

#[cfg(target_arch = "x86")]
use std::arch::x86::*;
#[cfg(target_arch = "x86_64")]
use std::arch::x86_64::*;

// Identical word-level logic to the existing scalar mapping, applied only to
// the remaining <8 u32 / <4 u64 elements of a segment.
fn tail<W: Word, const SWAP: bool, const MASKED: bool>(
    words: &mut [W],
    mask: &[u8],
) -> Option<usize> {
    let mut missing = 0;
    for (index, word) in words.iter_mut().enumerate() {
        if SWAP {
            *word = word.swap_bytes();
        }
        let is_nan = W::FORMAT.classify(word.as_u64())?;
        if is_nan || (MASKED && mask[index] != 0) {
            *word = W::ZERO;
            missing += 1;
        }
    }
    Some(missing)
}

/// Map eight u32 words at a time, retaining every source row position.
///
/// # Safety
/// Caller must have detected CPU+OS AVX2 support. Production also requires a
/// strict full partition and a canonical0/1 mask of matching length if MASKED.
/// Safe slice bounds inside this function guard each raw load/store extent.
#[target_feature(enable = "avx2")]
pub(super) unsafe fn map32<const SWAP: bool, const MASKED: bool>(
    words: &mut [u32],
    starts: &[isize],
    mask: &[u8],
    counts: &mut Vec<isize>,
) -> Option<bool> {
    // SAFETY: feature detection precedes entry. Each value block below is a
    // safe eight-u32 mutable subslice (exactly32 initialized bytes), so loadu
    // and storeu access only that block without needing32B alignment. Each
    // mask block is a safe eight-byte subslice: loadl reads EXACTLY8 bytes,
    // even though its intrinsic pointer type is __m128i. No raw bool or float
    // reference is formed. The shared mask and mutable owned words obey their
    // Rust borrows; no mutation overlaps a value load's/store's extent.
    unsafe {
        let zero = _mm256_setzero_si256();
        let sign_clear = _mm256_set1_epi32(i32::MAX);
        let min_minus_one = _mm256_set1_epi32((1e-30_f32).to_bits() as i32 - 1);
        let max_plus_one = _mm256_set1_epi32((1e30_f32).to_bits() as i32 + 1);
        let exponent = _mm256_set1_epi32(0x7f80_0000);
        let quiet_bit = _mm256_set1_epi32(0x0040_0000);
        let reverse = _mm256_setr_epi8(
            3, 2, 1, 0, 7, 6, 5, 4, 11, 10, 9, 8, 15, 14, 13, 12, 3, 2, 1, 0, 7, 6, 5, 4, 11, 10,
            9, 8, 15, 14, 13, 12,
        );
        let n = words.len();
        let mut any_missing = false;
        for (group, &start) in starts.iter().enumerate() {
            let start = start as usize;
            let stop = starts.get(group + 1).map_or(n, |&next| next as usize);
            let segment = &mut words[start..stop];
            let segment_mask = if MASKED { &mask[start..stop] } else { &[] };
            let full = segment.len() - segment.len() % 8;
            let mut missing = 0;
            for (block_index, block) in segment[..full].chunks_exact_mut(8).enumerate() {
                let mut value = _mm256_loadu_si256(block.as_ptr().cast::<__m256i>());
                if SWAP {
                    value = _mm256_shuffle_epi8(value, reverse);
                }
                let magnitude = _mm256_and_si256(value, sign_clear);
                let is_zero = _mm256_cmpeq_epi32(magnitude, zero);
                // Clearing the sign makes every lane nonnegative, so signed
                // compares implement the inclusive unsigned finite bounds.
                let in_range = _mm256_and_si256(
                    _mm256_cmpgt_epi32(magnitude, min_minus_one),
                    _mm256_cmpgt_epi32(max_plus_one, magnitude),
                );
                let is_nan = _mm256_and_si256(
                    _mm256_cmpeq_epi32(_mm256_and_si256(magnitude, exponent), exponent),
                    _mm256_cmpgt_epi32(_mm256_and_si256(magnitude, quiet_bit), zero),
                );
                let valid = _mm256_or_si256(_mm256_or_si256(is_zero, in_range), is_nan);
                if _mm256_movemask_epi8(valid) != -1 {
                    // Every raw word is classified before its mask can hide it.
                    return None;
                }
                let absent = if MASKED {
                    let offset = block_index * 8;
                    let bytes = &segment_mask[offset..offset + 8];
                    let loaded = _mm_loadl_epi64(bytes.as_ptr().cast::<__m128i>());
                    // Canonical0/1 bytes widen to word0/1, then subtraction
                    // creates exactly all-zero/all-one missingness lanes.
                    let masked = _mm256_sub_epi32(zero, _mm256_cvtepu8_epi32(loaded));
                    _mm256_or_si256(is_nan, masked)
                } else {
                    is_nan
                };
                let missing_bytes = _mm256_movemask_epi8(absent) as u32;
                missing += missing_bytes.count_ones() as usize / 4;
                _mm256_storeu_si256(
                    block.as_mut_ptr().cast::<__m256i>(),
                    _mm256_andnot_si256(absent, value),
                );
            }
            let tail_mask = if MASKED { &segment_mask[full..] } else { &[] };
            missing += tail::<u32, SWAP, MASKED>(&mut segment[full..], tail_mask)?;
            counts.push((stop - start - missing) as isize);
            any_missing |= missing != 0;
        }
        Some(any_missing)
    }
}

/// Map four u64 words at a time. Safety contract is the same as map32.
///
/// # Safety
/// Caller must detect CPU+OS AVX2 support. Production supplies a strict full
/// partition and, when MASKED, an equally sized prevalidated canonical mask.
#[target_feature(enable = "avx2")]
pub(super) unsafe fn map64<const SWAP: bool, const MASKED: bool>(
    words: &mut [u64],
    starts: &[isize],
    mask: &[u8],
    counts: &mut Vec<isize>,
) -> Option<bool> {
    // SAFETY: value blocks are safe four-u64 slices, exactly32 initialized
    // bytes, so unaligned load/store stay within their live owned allocation.
    // Mask blocks are safe four-byte slices: read_unaligned::<u32> reads only
    // those4 bytes, then cvtsi32 and integer widening operate on registers.
    // AVX2 detection and ordinary Rust shared/mutable borrow lifetimes precede
    // all accesses. No float/bool reference or floating instruction is needed.
    unsafe {
        let zero = _mm256_setzero_si256();
        let sign_clear = _mm256_set1_epi64x(i64::MAX);
        let min_minus_one = _mm256_set1_epi64x((1e-100_f64).to_bits() as i64 - 1);
        let max_plus_one = _mm256_set1_epi64x((1e100_f64).to_bits() as i64 + 1);
        let exponent = _mm256_set1_epi64x(0x7ff0_0000_0000_0000);
        let quiet_bit = _mm256_set1_epi64x(0x0008_0000_0000_0000);
        let reverse = _mm256_setr_epi8(
            7, 6, 5, 4, 3, 2, 1, 0, 15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0, 15, 14,
            13, 12, 11, 10, 9, 8,
        );
        let n = words.len();
        let mut any_missing = false;
        for (group, &start) in starts.iter().enumerate() {
            let start = start as usize;
            let stop = starts.get(group + 1).map_or(n, |&next| next as usize);
            let segment = &mut words[start..stop];
            let segment_mask = if MASKED { &mask[start..stop] } else { &[] };
            let full = segment.len() - segment.len() % 4;
            let mut missing = 0;
            for (block_index, block) in segment[..full].chunks_exact_mut(4).enumerate() {
                let mut value = _mm256_loadu_si256(block.as_ptr().cast::<__m256i>());
                if SWAP {
                    value = _mm256_shuffle_epi8(value, reverse);
                }
                let magnitude = _mm256_and_si256(value, sign_clear);
                let is_zero = _mm256_cmpeq_epi64(magnitude, zero);
                let in_range = _mm256_and_si256(
                    _mm256_cmpgt_epi64(magnitude, min_minus_one),
                    _mm256_cmpgt_epi64(max_plus_one, magnitude),
                );
                let is_nan = _mm256_and_si256(
                    _mm256_cmpeq_epi64(_mm256_and_si256(magnitude, exponent), exponent),
                    _mm256_cmpgt_epi64(_mm256_and_si256(magnitude, quiet_bit), zero),
                );
                let valid = _mm256_or_si256(_mm256_or_si256(is_zero, in_range), is_nan);
                if _mm256_movemask_epi8(valid) != -1 {
                    return None;
                }
                let absent = if MASKED {
                    let offset = block_index * 4;
                    let bytes = &segment_mask[offset..offset + 4];
                    let loaded = bytes.as_ptr().cast::<u32>().read_unaligned();
                    let widened = _mm256_cvtepu8_epi64(_mm_cvtsi32_si128(loaded as i32));
                    let masked = _mm256_sub_epi64(zero, widened);
                    _mm256_or_si256(is_nan, masked)
                } else {
                    is_nan
                };
                let missing_bytes = _mm256_movemask_epi8(absent) as u32;
                missing += missing_bytes.count_ones() as usize / 8;
                _mm256_storeu_si256(
                    block.as_mut_ptr().cast::<__m256i>(),
                    _mm256_andnot_si256(absent, value),
                );
            }
            let tail_mask = if MASKED { &segment_mask[full..] } else { &[] };
            missing += tail::<u64, SWAP, MASKED>(&mut segment[full..], tail_mask)?;
            counts.push((stop - start - missing) as isize);
            any_missing |= missing != 0;
        }
        Some(any_missing)
    }
}
