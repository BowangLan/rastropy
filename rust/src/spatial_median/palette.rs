//! Two-level sliding cumulative histograms for images with recurring levels.
//! Compression only changes the amount of work. A code without a unique
//! inverse triggers exact selection from the original reflected window.

use super::reflect;
use std::arch::x86_64::*;

const GROUPS: usize = 64; // One bit per group in the coarse selection mask.
const LEVELS: usize = GROUPS * 32;
const BINS: usize = 65536;
const STRIPE: usize = 64;
const COLLISION: u64 = u64::MAX; // Excluded by the caller's finite-pixel check.

struct Image {
    codes: Vec<u16>,
    levels: Vec<f64>,
}

fn ordered(x: f64) -> u64 {
    let b = x.to_bits();
    b ^ (((b as i64 >> 63) as u64) | (1 << 63))
}

// Sample only to choose a monotone partition and to decline continuous
// data cheaply. Every pixel, including unsampled outliers, is checked.
fn encode(src: &[f64]) -> Option<Image> {
    let mut sample: Vec<_> = src
        .iter()
        .step_by((src.len() / 4096).max(1))
        .copied()
        .map(ordered)
        .collect();
    sample.sort_unstable();
    let center = sample[sample.len() / 2];
    let size = sample.len();
    sample.dedup();
    if sample.len() * 4 > size * 3 || sample.len() < 2 {
        return None;
    }
    let mut steps: Vec<_> = sample.windows(2).map(|p| p[1] - p[0]).collect();
    let k = steps.len() / 8;
    let shift = steps.select_nth_unstable(k).1.ilog2();
    let low = (center >> shift).saturating_sub(32768);
    let mut codes = Vec::with_capacity(src.len());
    let mut counts = vec![0u32; BINS];
    let mut values = vec![0u64; BINS];
    for &v in src {
        let bucket = (ordered(v) >> shift)
            .saturating_sub(low)
            .min(u16::MAX as u64) as u16;
        codes.push(bucket);
        let i = bucket as usize;
        if counts[i] == 0 {
            values[i] = v.to_bits();
        } else if values[i] != v.to_bits() {
            values[i] = COLLISION;
        }
        counts[i] += 1;
    }

    // Each contiguous run of rare or ambiguous buckets gets one code.
    // Keep distinct runs separate so the entire mapping stays monotone.
    let used: Vec<_> = (0..BINS).filter(|&i| counts[i] > 0).collect();
    let mut lookup = vec![0u16; BINS];
    let mut levels = vec![f64::NAN; LEVELS];
    let mut cutoff = 1;
    loop {
        let mut total = 0;
        let mut last_gap = false;
        let mut uncertain = 0;
        for &i in &used {
            let gap = counts[i] < cutoff || values[i] == COLLISION;
            if gap {
                uncertain += counts[i];
            }
            if !gap || !last_gap {
                total += 1;
            }
            last_gap = gap;
            if total <= LEVELS {
                lookup[i] = (total - 1) as u16;
                levels[total - 1] = if gap {
                    f64::NAN
                } else {
                    f64::from_bits(values[i])
                };
            }
        }
        if uncertain as usize > src.len() / 12 {
            return None;
        }
        if total <= LEVELS {
            break;
        }
        // At cutoff 2^25 every bucket is rare (at most 2^24 pixels).
        cutoff *= 2;
    }
    for code in &mut codes {
        *code = lookup[*code as usize];
    }
    Some(Image { codes, levels })
}

#[inline(never)]
fn exact(src: &[f64], width: usize, y: usize, x: usize, n: usize) -> f64 {
    let mut scratch = [0.0; 225];
    let radius = (n / 2) as isize;
    for j in 0..n {
        let row = reflect((y + j) as isize - radius, src.len() / width) * width;
        let strip = &mut scratch[j * n..(j + 1) * n];
        if x >= n / 2 && x + n / 2 < width {
            let start = row + x - n / 2;
            strip.copy_from_slice(&src[start..start + n]);
        } else {
            for (i, value) in strip.iter_mut().enumerate() {
                *value = src[row + reflect((x + i) as isize - radius, width)];
            }
        }
    }
    *scratch[..n * n]
        .select_nth_unstable_by(n * n / 2, f64::total_cmp)
        .1
}

pub(super) fn apply(src: &[f64], dst: &mut [f64], width: usize, size: usize) -> Option<usize> {
    if src.len() < 131072
        || width < 48
        || src.len() / width < 32
        || !is_x86_feature_detected!("avx2")
    {
        return None;
    }
    let image = encode(src)?;
    // SAFETY: AVX2 checked at run time. All indexing uses ordinary slices.
    Some(unsafe { scan(src, dst, width, size, &image) })
}

// Counts are unsigned (225 is possible). Flip the sign bits for signed
// byte comparison. A set bit means the inclusive count exceeds rank k.
#[target_feature(enable = "avx2")]
unsafe fn greater(v: __m256i, k: u8) -> u32 {
    let signed = _mm256_xor_si256(v, _mm256_set1_epi8(i8::MIN));
    _mm256_movemask_epi8(_mm256_cmpgt_epi8(signed, _mm256_set1_epi8((k ^ 128) as i8))) as u32
}

#[target_feature(enable = "avx2")]
unsafe fn scan(src: &[f64], dst: &mut [f64], width: usize, n: usize, image: &Image) -> usize {
    let height = src.len() / width;
    let radius = (n / 2) as isize;
    let rank = (n * n / 2) as u8;
    let stride = STRIPE + n - 1;
    let zero = _mm256_setzero_si256();
    let mut coarse = vec![[zero; 2]; stride];
    // Store adjacent columns of the same group contiguously. Only the
    // group containing the median needs its fine counts summed.
    let mut fine = vec![zero; GROUPS * stride];
    let mut masks = [zero; 33];
    for (i, mask) in masks.iter_mut().enumerate() {
        let bytes: [u8; 32] = std::array::from_fn(|k| u8::from(k >= i));
        // SAFETY: __m256i represents exactly 32 bytes, with no invalid bits.
        *mask = std::mem::transmute::<[u8; 32], __m256i>(bytes);
    }
    let mut resolved = 0;
    for x0 in (0..width).step_by(STRIPE) {
        let cols = STRIPE.min(width - x0);
        let pitch = cols + n - 1;
        coarse.fill([zero; 2]);
        fine.fill(zero);
        let xs: Vec<_> = (0..pitch)
            .map(|x| reflect((x0 + x) as isize - radius, width))
            .collect();
        for yi in 0..height + n - 1 {
            let start = reflect(yi as isize - radius, height) * width;
            let old = reflect(yi as isize - radius - n as isize, height) * width;
            for x in 0..pitch {
                let code = image.codes[start + xs[x]] as usize;
                let group = code / 32;
                let f = &mut fine[group * stride + x];
                *f = _mm256_add_epi8(*f, masks[code % 32]);
                let c = &mut coarse[x];
                c[0] = _mm256_add_epi8(c[0], masks[group.min(32)]);
                c[1] = _mm256_add_epi8(c[1], masks[group.saturating_sub(32)]);
                if yi >= n {
                    let code = image.codes[old + xs[x]] as usize;
                    let group = code / 32;
                    let f = &mut fine[group * stride + x];
                    *f = _mm256_sub_epi8(*f, masks[code % 32]);
                    c[0] = _mm256_sub_epi8(c[0], masks[group.min(32)]);
                    c[1] = _mm256_sub_epi8(c[1], masks[group.saturating_sub(32)]);
                }
            }
            if yi < n - 1 {
                continue;
            }
            let y = yi - (n - 1);
            let mut window = [zero; 2];
            for c in &coarse[..n - 1] {
                for z in 0..2 {
                    window[z] = _mm256_add_epi8(window[z], c[z]);
                }
            }
            for x in 0..cols {
                for z in 0..2 {
                    if x > 0 {
                        window[z] = _mm256_sub_epi8(window[z], coarse[x - 1][z]);
                    }
                    window[z] = _mm256_add_epi8(window[z], coarse[x + n - 1][z]);
                }
                let bits =
                    greater(window[0], rank) as u64 | ((greater(window[1], rank) as u64) << 32);
                let group = bits.trailing_zeros() as usize;
                // SAFETY: Two consecutive vectors contain exactly 64 initialized bytes.
                let counts = std::mem::transmute::<[__m256i; 2], [u8; 64]>(window);
                let before = if group == 0 { 0 } else { counts[group - 1] };
                let start = group * stride + x;
                let band = &fine[start..start + n];
                let mut sum = zero;
                for &v in band {
                    sum = _mm256_add_epi8(sum, v);
                }
                let offset = greater(sum, rank - before).trailing_zeros() as usize;
                let value = image.levels[32 * group + offset];
                dst[y * width + x0 + x] = if value.is_nan() {
                    resolved += 1;
                    exact(src, width, y, x0 + x, n)
                } else {
                    value
                };
            }
        }
    }
    resolved
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn full_palette_and_final_lane() {
        if !is_x86_feature_detected!("avx2") {
            return;
        }
        let w = 137;
        let h = 35;
        let mut codes = vec![0u16; w * h];
        // A full stripe width, a short last stripe and trailing windows
        // with all 225 elements in lane 31 of the last group.
        for (i, code) in codes.iter_mut().enumerate() {
            *code = if i % w >= 112 {
                2047
            } else {
                ((i * 1427) % 2048) as u16
            };
        }
        let image = Image {
            codes,
            levels: (0..2048).map(|i| f64::from(i - 1024)).collect(),
        };
        let input: Vec<_> = image
            .codes
            .iter()
            .map(|&i| image.levels[i as usize])
            .collect();
        let mut actual = vec![0.; w * h];
        let mut expected = actual.clone();
        for n in (3..=15).step_by(2) {
            super::super::tiled(&input, &mut expected, h, w, n);
            // SAFETY: Feature check above.
            assert_eq!(unsafe { scan(&input, &mut actual, w, n, &image) }, 0);
            assert_eq!(expected, actual);
            assert_eq!(actual[w * h - 1], 1023.);
        }
    }

    #[test]
    fn unsampled_collisions_cannot_acquire_an_inverse() {
        let mut src: Vec<f64> = (0..131072).map(|i| 1000. + (i % 113) as f64).collect();
        src[1] = f64::from_bits(src[1].to_bits() + 1);
        src[2] = f64::MAX;
        src[3] = f64::MIN;
        let image = encode(&src).unwrap();
        let mut pairs: Vec<_> = src.iter().copied().zip(image.codes).collect();
        pairs.sort_unstable_by(|a, b| a.0.total_cmp(&b.0));
        assert!(pairs.windows(2).all(|p| p[0].1 <= p[1].1));
        for (v, code) in pairs {
            let d = image.levels[code as usize];
            if v == src[1] || v == 1001. {
                assert!(d.is_nan());
            }
            assert!(d.is_nan() || v.to_bits() == d.to_bits());
        }
    }

    #[test]
    fn reject_continuous_and_overloaded_inputs() {
        let mut src: Vec<f64> = (0..131072).map(f64::from).collect();
        assert!(encode(&src).is_none());
        src.fill(23.);
        assert!(encode(&src).is_none());
        // The sample misses a large population of ambiguous values.
        for (i, v) in src.iter_mut().enumerate() {
            *v = if i % 32 == 0 {
                20. + (i % 13) as f64
            } else {
                f64::from_bits(v.to_bits() + (i % 31) as u64)
            };
        }
        assert!(encode(&src).is_none());
    }
}
