//! Exact rank filters for finite CCD pixels with half-sample reflection.
//!
//! Assign each *position* of a padded tile a distinct rank, even on ties.
//! Vertical strips and square windows then become small sets of ranks.
//! Strips are disjoint by construction, so symmetric difference removes
//! and inserts complete strips without losing multiplicities.

use numpy::{PyArray2, PyArrayMethods, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

#[cfg(target_arch = "x86_64")]
mod palette;

const SIDE: usize = 32;
const AREA: usize = SIDE * SIDE;
const WORDS: usize = AREA / 64;
const MAX_PIXELS: usize = 16 * 1024 * 1024;

#[derive(Clone, Copy, Default)]
struct Ranks([u64; WORDS]);

impl Ranks {
    #[inline]
    fn toggle(&mut self, rank: usize) {
        self.0[rank / 64] ^= 1 << (rank % 64);
    }

    #[inline(always)]
    fn slide(&mut self, old: &Self, new: &Self) {
        for i in 0..WORDS {
            self.0[i] ^= old.0[i] ^ new.0[i];
        }
    }

    #[inline(always)]
    fn select(&self, mut k: u32) -> usize {
        for (i, &word) in self.0.iter().enumerate() {
            let count = word.count_ones();
            if k < count {
                return 64 * i + select_bit(word, k);
            }
            k -= count;
        }
        unreachable!("rank must occur in a complete window")
    }
}

#[inline(always)]
fn select_bit(mut word: u64, mut k: u32) -> usize {
    let mut offset = 0;
    for shift in [32, 16, 8, 4, 2, 1] {
        let low = (word & ((1 << shift) - 1)).count_ones();
        if k >= low {
            word >>= shift;
            offset += shift;
            k -= low;
        }
    }
    offset
}

// The validated dimensions fit in isize, including the period and halo.
fn reflect(i: isize, n: usize) -> usize {
    let period = 2 * n;
    let j = i.rem_euclid(period as isize) as usize;
    j.min(period - 1 - j)
}

const INDEX_MASK: u64 = (AREA - 1) as u64;

#[inline]
fn key(value: f64, pos: usize) -> u64 {
    // Flip the sign bit for positives, complement all bits for negatives.
    // The bottom ten bits temporarily identify the padded position.
    let bits = value.to_bits();
    let flip = ((bits as i64 >> 63) as u64) | (1 << 63);
    ((bits ^ flip) & !INDEX_MASK) | pos as u64
}

#[inline]
fn position(entry: u64) -> usize {
    (entry & INDEX_MASK) as usize
}

fn assign(values: &[f64; AREA], order: &mut [u64], ranks: &mut [u16; AREA]) {
    order.sort_unstable();
    let mut previous = f64::NEG_INFINITY;
    let mut inversion = false;
    for (r, &entry) in order.iter().enumerate() {
        let pos = position(entry);
        ranks[pos] = r as u16;
        // Full precision is authoritative even if two values differ by
        // just one discarded bit. Equal pixels still have distinct ranks.
        inversion |= previous > values[pos];
        previous = values[pos];
    }
    if inversion {
        order.sort_unstable_by(|&a, &b| values[position(a)].total_cmp(&values[position(b)]));
        for (r, &entry) in order.iter().enumerate() {
            ranks[position(entry)] = r as u16;
        }
    }
}

fn filter(src: &[f64], dst: &mut [f64], height: usize, width: usize, size: usize) {
    #[cfg(target_arch = "x86_64")]
    if is_x86_feature_detected!("avx2") && is_x86_feature_detected!("popcnt") {
        // SAFETY: Both features are available. Only integer bitset
        // operations and population counts need the extra instructions.
        return unsafe { accelerated(src, dst, height, width, size) };
    }
    tiled(src, dst, height, width, size);
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2,popcnt")]
unsafe fn accelerated(src: &[f64], dst: &mut [f64], height: usize, width: usize, size: usize) {
    tiled(src, dst, height, width, size);
}

#[inline(always)]
fn tiled(src: &[f64], dst: &mut [f64], height: usize, width: usize, size: usize) {
    let halo = size - 1;
    let radius = (size / 2) as isize;
    let rank = (size * size / 2) as u32;
    let step = SIDE - halo;
    let mut values = [0.0; AREA];
    let mut order = [0u64; AREA];
    let mut ranks = [0u16; AREA];
    let mut xs = [0; SIDE];
    for y0 in (0..height).step_by(step) {
        let rows = step.min(height - y0);
        for x0 in (0..width).step_by(step) {
            let cols = step.min(width - x0);
            let pitch = cols + halo;
            let n = pitch * (rows + halo);
            for (x, col) in xs[..pitch].iter_mut().enumerate() {
                *col = reflect((x0 + x) as isize - radius, width);
            }
            for y in 0..rows + halo {
                let start = reflect((y0 + y) as isize - radius, height) * width;
                for x in 0..pitch {
                    let i = y * pitch + x;
                    values[i] = src[start + xs[x]];
                    order[i] = key(values[i], i);
                }
            }
            assign(&values, &mut order[..n], &mut ranks);

            let mut strips = [Ranks::default(); SIDE];
            for y in 0..size {
                for x in 0..pitch {
                    strips[x].toggle(ranks[y * pitch + x] as usize);
                }
            }
            for y in 0..rows {
                if y != 0 {
                    let leave = (y - 1) * pitch;
                    let enter = leave + size * pitch;
                    for x in 0..pitch {
                        strips[x].toggle(ranks[leave + x] as usize);
                        strips[x].toggle(ranks[enter + x] as usize);
                    }
                }
                let start = (y0 + y) * width + x0;
                let mut window = Ranks::default();
                for col in &strips[..size] {
                    window.slide(&Ranks::default(), col);
                }
                for x in 0..cols {
                    if x > 0 {
                        window.slide(&strips[x - 1], &strips[x + halo]);
                    }
                    dst[start + x] = values[position(order[window.select(rank)])];
                }
            }
        }
    }
}

#[pyfunction]
pub fn reflected_median<'py>(
    py: Python<'py>,
    image: PyReadonlyArray2<'py, f64>,
    size: usize,
) -> PyResult<Option<Bound<'py, PyArray2<f64>>>> {
    Ok(reflected_median_info(py, image, size)?.map(|(data, _)| data))
}

type Filtered<'py> = (Bound<'py, PyArray2<f64>>, Option<usize>);

/// None in the second field denotes the existing general rank filter.
/// Some(k) counts palette windows resolved on the original data.
#[pyfunction]
pub fn reflected_median_info<'py>(
    py: Python<'py>,
    image: PyReadonlyArray2<'py, f64>,
    size: usize,
) -> PyResult<Option<Filtered<'py>>> {
    if !matches!(size, 3 | 5 | 7 | 9 | 11 | 13 | 15)
        || image.is_empty()
        || image.len() > MAX_PIXELS
        || !image.is_c_contiguous()
        || image.data().align_offset(std::mem::align_of::<f64>()) != 0
    {
        return Err(PyValueError::new_err("unsupported spatial median layout"));
    }
    let input = image.as_slice()?;
    // Exceptional values and unequal representations of a zero tie are
    // delegated. Use integer classification even on a flush-to-zero CPU.
    if input.iter().any(|v| {
        let bits = v.to_bits();
        let exponent = (bits >> 52) & 2047;
        exponent == 2047 || (exponent == 0 && bits != 0)
    }) {
        return Ok(None);
    }
    let (h, w) = (image.shape()[0], image.shape()[1]);
    let result = PyArray2::<f64>::zeros(py, [h, w], false);
    let mut output = result.readwrite();
    let dst = output.as_slice_mut()?;
    #[cfg(target_arch = "x86_64")]
    let resolved = palette::apply(input, dst, w, size);
    #[cfg(not(target_arch = "x86_64"))]
    let resolved = None;
    if resolved.is_none() {
        filter(input, dst, h, w, size);
    }
    drop(output);
    Ok(Some((result, resolved)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn repair_collisions_of_both_signs() {
        let mut values = [0.0; AREA];
        let mut order = [0; AREA];
        let mut ranks = [0; AREA];
        for n in [1, 9, 63, 64, 65, 319, 1023, AREA] {
            for i in 0..n {
                // Hundreds of distinct doubles share the same packed prefix.
                let v = f64::from_bits(1.0f64.to_bits() + (n - 1 - i) as u64);
                values[i] = if i % 2 == 0 { v } else { -v };
                order[i] = key(values[i], i);
                assert_eq!(position(order[i]), i);
            }
            let mut expected = values;
            expected[..n].sort_unstable_by(f64::total_cmp);
            assign(&values, &mut order[..n], &mut ranks);
            for r in 0..n {
                let p = position(order[r]);
                assert_eq!(ranks[p] as usize, r);
                assert_eq!(values[p].to_bits(), expected[r].to_bits());
            }
        }
    }

    #[test]
    fn both_traversals_at_tile_edges() {
        let (h, w) = (63, 81);
        let mut image = vec![0.0; h * w];
        for (i, x) in image.iter_mut().enumerate() {
            *x = match i % 4 {
                0 => f64::from_bits(1.0f64.to_bits() + (i % 1024) as u64),
                1 => f64::MIN,
                2 => f64::MAX,
                _ => -f64::MIN_POSITIVE,
            };
        }
        let mut portable = vec![0.0; h * w];
        let mut dispatched = portable.clone();
        for size in (3..=15).step_by(2) {
            tiled(&image, &mut portable, h, w, size);
            filter(&image, &mut dispatched, h, w, size);
            assert_eq!(portable, dispatched);
        }
    }

    #[test]
    fn bit_order() {
        for word in [u64::MAX, 1 << 63, 1, 0x8000_0001_0102_1e07] {
            for (k, i) in (0..64).filter(|i| word & (1u64 << i) != 0).enumerate() {
                assert_eq!(select_bit(word, k as u32), i);
            }
        }
    }

    #[test]
    fn repeated_reflections() {
        let xs: Vec<_> = (-6..10).map(|i| reflect(i, 3)).collect();
        assert_eq!(xs, [0, 1, 2, 2, 1, 0, 0, 1, 2, 2, 1, 0, 0, 1, 2, 2]);
    }

    #[test]
    fn exhaustive_binary_images() {
        for i in 0u32..512 {
            let src: Vec<f64> = (0..9).map(|j| f64::from((i >> j) & 1)).collect();
            for side in [3, 5, 7, 9, 11, 13, 15] {
                let mut dst = [0.0; 9];
                filter(&src, &mut dst, 3, 3, side);
                let pad = side as isize / 2;
                for (j, &v) in dst.iter().enumerate() {
                    let outside = |mut x: isize| {
                        while !(0..3).contains(&x) {
                            x = if x < 0 { -x - 1 } else { 5 - x };
                        }
                        x as usize
                    };
                    let mut ones = 0;
                    for y in -pad..=pad {
                        for x in -pad..=pad {
                            ones += src
                                [3 * outside((j / 3) as isize + y) + outside((j % 3) as isize + x)]
                                as usize;
                        }
                    }
                    assert_eq!(v as usize, usize::from(2 * ones > side * side));
                }
            }
        }
    }
}
