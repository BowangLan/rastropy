//! Spectral moments for channel-major FITS images with a finite-value mask.
//! The cube and slice methods sum channels in order. The ray method compacts
//! each sightline and has a different NumPy addition tree.
use numpy::{PyArray1, PyArray2, PyArrayMethods, PyUntypedArrayMethods};
use pyo3::prelude::*;

const MAX_CHANNELS: usize = 4096;
const MAX_PIXELS: usize = 1 << 22;
const MAX_VOXELS: usize = 1 << 28;
const TILE: usize = 16;

fn bounded(x: f64, low: f64, high: f64) -> bool {
    x == 0.0 || (low..=high).contains(&x.abs())
}

// Decode both byte orders without treating a possibly unaligned byte view
// as a typed slice. Return a quiet NaN for every excluded value. Decline
// signalling NaNs before converting or doing any floating point operation.
#[inline(always)]
fn read<const F32: bool, const BIG: bool>(raw: &[u8]) -> Option<f64> {
    if F32 {
        let bytes = raw.try_into().ok()?;
        let bits = if BIG {
            u32::from_be_bytes(bytes)
        } else {
            u32::from_le_bytes(bytes)
        };
        let abs = bits & 0x7fff_ffff;
        if abs < 0x7f80_0000 {
            return Some(f32::from_bits(bits) as f64);
        }
        (abs == 0x7f80_0000 || abs >= 0x7fc0_0000).then_some(f64::NAN)
    } else {
        let bytes = raw.try_into().ok()?;
        let bits = if BIG {
            u64::from_be_bytes(bytes)
        } else {
            u64::from_le_bytes(bytes)
        };
        let abs = bits & 0x7fff_ffff_ffff_ffff;
        if abs < 0x7ff0_0000_0000_0000 {
            let x = f64::from_bits(bits);
            return bounded(x, 2f64.powi(-120), 2f64.powi(120)).then_some(x);
        }
        (abs == 0x7ff0_0000_0000_0000 || abs >= 0x7ff8_0000_0000_0000).then_some(f64::NAN)
    }
}

struct Cube<'a> {
    bytes: &'a [u8],
    positions: &'a [f64],
    pixels: usize,
    step: f64,
    order: u8,
}

impl Cube<'_> {
    fn planes<const F32: bool, const BIG: bool>(&self, slice: bool) -> Option<Vec<f64>> {
        let size = if F32 { 4 } else { 8 };
        let stride = size * self.pixels;
        let mut weight = vec![0.0; self.pixels];
        let mut value = vec![0.0; self.pixels];
        let mut valid = vec![false; self.pixels];

        for (plane, &position) in self.bytes.chunks_exact(stride).zip(self.positions) {
            for (p, bytes) in plane.chunks_exact(size).enumerate() {
                let x = read::<F32, BIG>(bytes)?;
                if x.is_nan() {
                    continue;
                }
                let w = x * self.step;
                weight[p] += w;
                if self.order == 0 {
                    valid[p] = true;
                } else {
                    value[p] += if slice {
                        (x * position) * self.step
                    } else {
                        w * position
                    };
                }
            }
        }
        if self.order == 0 {
            for (x, good) in weight.iter_mut().zip(valid) {
                if !good {
                    *x = f64::NAN;
                }
            }
            return Some(weight);
        }
        for (x, &denom) in value.iter_mut().zip(&weight) {
            if denom == 0.0 {
                return None; // let the actual NumPy call emit its warning or error
            }
            *x /= denom;
        }
        if self.order == 1 {
            return Some(value);
        }
        if !value.iter().all(|&m| safe_mean(m)) {
            return None;
        }
        let mut second = vec![0.0; self.pixels];
        for (plane, &position) in self.bytes.chunks_exact(stride).zip(self.positions) {
            for (p, bytes) in plane.chunks_exact(size).enumerate() {
                let x = read::<F32, BIG>(bytes)?;
                if x.is_nan() {
                    continue;
                }
                let delta = position - value[p];
                let square = delta * delta;
                second[p] += if slice {
                    (x * square) * self.step
                } else {
                    (x * self.step) * square
                };
            }
        }
        for (v, w) in second.iter_mut().zip(weight) {
            *v /= w;
        }
        Some(second)
    }

    fn rays<const F32: bool, const BIG: bool>(&self) -> Option<Vec<f64>> {
        let size = if F32 { 4 } else { 8 };
        let stride = size * self.pixels;
        let mut out = vec![f64::NAN; self.pixels];
        let allocate = || -> [Vec<f64>; TILE] {
            std::array::from_fn(|_| Vec::with_capacity(self.positions.len()))
        };
        let mut weights = allocate();
        let mut centres = allocate();
        let mut terms = Vec::with_capacity(self.positions.len());
        for (block, result) in out.chunks_mut(TILE).enumerate() {
            let offset = block * TILE * size;
            let end = offset + result.len() * size;
            for (plane, &position) in self.bytes.chunks_exact(stride).zip(self.positions) {
                for (i, raw) in plane[offset..end].chunks_exact(size).enumerate() {
                    let x = read::<F32, BIG>(raw)?;
                    if !x.is_nan() {
                        weights[i].push(x * self.step);
                        if self.order > 0 {
                            centres[i].push(position);
                        }
                    }
                }
            }
            for (i, pixel) in result.iter_mut().enumerate() {
                let w = &mut weights[i];
                let pos = &mut centres[i];
                if w.is_empty() {
                    continue; // spectral-cube skips all-masked rays for every order
                }
                let denom = 0.0 + crate::pairwise_sum(w);
                *pixel = denom;
                if self.order > 0 {
                    if denom == 0.0 {
                        return None;
                    }
                    terms.clear();
                    terms.extend(w.iter().zip(pos.iter()).map(|(a, b)| a * b));
                    let mean = (0.0 + crate::pairwise_sum(&terms)) / denom;
                    *pixel = mean;
                    if self.order == 2 {
                        if !safe_mean(mean) {
                            return None;
                        }
                        for ((t, a), b) in terms.iter_mut().zip(w.iter()).zip(pos.iter()) {
                            let delta = *b - mean;
                            *t = a * (delta * delta);
                        }
                        *pixel = (0.0 + crate::pairwise_sum(&terms)) / denom;
                    }
                }
                w.clear();
                pos.clear();
            }
        }
        Some(out)
    }

    fn evaluate<const F32: bool, const BIG: bool>(&self, method: u8) -> Option<Vec<f64>> {
        match method {
            0 | 1 => self.planes::<F32, BIG>(method == 1),
            2 => self.rays::<F32, BIG>(),
            _ => None,
        }
    }
}

fn safe_mean(x: f64) -> bool {
    bounded(x, 2f64.powi(-100), 2f64.powi(50))
}

/// Called with contiguous planes of bytes. Keep the GIL while borrowing.
#[pyfunction]
pub fn cube_moment<'py>(
    py: Python<'py>,
    raw: &Bound<'py, PyArray2<u8>>,
    z: &Bound<'py, PyArray1<f64>>,
    step: f64,
    order: u8,
    method: u8,
    encoding: u8,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    let size = if encoding < 2 { 4 } else { 8 };
    let channels = raw.shape()[0];
    let pixels = raw.shape()[1] / size;
    if !crate::short_stack_mad::short_stack_fp_supported()
        || !raw.is_c_contiguous()
        || !z.is_c_contiguous()
        || z.data().align_offset(8) != 0
        || encoding > 3
        || order > 2
        || method > 2
        || !(2..=MAX_CHANNELS).contains(&channels)
        || z.shape()[0] != channels
        || raw.shape()[1] % size != 0
        || !(4..=MAX_PIXELS).contains(&pixels)
        || pixels > MAX_VOXELS / channels
        || !(2f64.powi(-32)..=2f64.powi(32)).contains(&step)
    {
        return Ok(None);
    }
    let z = z.try_readonly()?;
    let positions = z.as_slice()?;
    if !positions
        .iter()
        .all(|&x| bounded(x, 2f64.powi(-32), 2f64.powi(45)))
    {
        return Ok(None);
    }
    let raw = raw.try_readonly()?;
    let data = Cube {
        bytes: raw.as_slice()?,
        positions,
        pixels,
        step,
        order,
    };
    let out = match encoding {
        0 => data.evaluate::<true, false>(method),
        1 => data.evaluate::<true, true>(method),
        2 => data.evaluate::<false, false>(method),
        _ => data.evaluate::<false, true>(method),
    };
    Ok(out.map(|v| PyArray1::from_vec(py, v)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn finite_or_missing() {
        assert_eq!(read::<true, true>(&1f32.to_be_bytes()), Some(1.0));
        assert!(read::<false, true>(&f64::INFINITY.to_be_bytes())
            .unwrap()
            .is_nan());
        assert!(read::<true, false>(&0xffc0_0001u32.to_le_bytes())
            .unwrap()
            .is_nan());
        assert_eq!(
            read::<false, false>(&0x7ff0_0000_0000_0001u64.to_le_bytes()),
            None
        );
        assert_eq!(read::<true, true>(&0x7f80_0001u32.to_be_bytes()), None);
        assert_eq!(read::<false, true>(&f64::MAX.to_be_bytes()), None);
    }

    #[test]
    fn partial_tile_masks_and_variance() {
        let mut data = [1.0f32; 3 * 19];
        for i in [16, 35, 54] {
            data[i] = f32::NAN;
        }
        let bytes = data
            .iter()
            .flat_map(|f| f.to_be_bytes())
            .collect::<Vec<_>>();
        let mut cube = Cube {
            bytes: &bytes,
            positions: &[-2.0, 0.0, 2.0],
            pixels: 19,
            step: 2.0,
            order: 0,
        };
        for m in 0..3 {
            let out = cube.evaluate::<true, true>(m).unwrap();
            assert!(out[16].is_nan());
            assert_eq!(out[18], 6.0);
        }
        cube.order = 2;
        assert!(cube.planes::<true, true>(true).is_none());
        let variance = cube.rays::<true, true>().unwrap();
        assert_eq!(variance[15], 8.0 / 3.0);
        assert!(variance[16].is_nan());
        assert_eq!(variance[17], 8.0 / 3.0);
    }
}
