//! Exact rank filters for finite CCD pixels with half-sample reflection.
//!
//! Assign each *position* of a padded tile a distinct rank, even on ties.
//! Vertical strips and square windows then become small sets of ranks.
//! Strips are disjoint by construction, so symmetric difference removes
//! and inserts complete strips without losing multiplicities.

use numpy::{PyArray2, PyArrayMethods, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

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

    #[inline]
    fn slide(&mut self, old: &Self, new: &Self) {
        for i in 0..WORDS {
            self.0[i] ^= old.0[i] ^ new.0[i];
        }
    }

    #[inline]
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

#[inline]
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

fn filter(src: &[f64], dst: &mut [f64], height: usize, width: usize, size: usize) {
    let halo = size - 1;
    let radius = (size / 2) as isize;
    let rank = (size * size / 2) as u32;
    let step = SIDE - halo;
    let mut values = [0.0; AREA];
    let mut order = [0u16; AREA];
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
                    order[i] = i as u16;
                }
            }
            order[..n].sort_unstable_by(|&a, &b| {
                values[a as usize].partial_cmp(&values[b as usize]).unwrap()
            });
            for (r, &position) in order[..n].iter().enumerate() {
                ranks[position as usize] = r as u16;
            }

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
                    dst[start + x] = values[order[window.select(rank)] as usize];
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
    filter(input, result.readwrite().as_slice_mut()?, h, w, size);
    Ok(Some(result))
}

#[cfg(test)]
mod tests {
    use super::*;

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
