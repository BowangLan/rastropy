//! Tiled separable L.A.Cosmic with masked mean replacement.
//! Reference: van Dokkum (2001), Astro-SCRAPPY 1.3.0 (see THIRD_PARTY_NOTICES).
use crate::separable_median::run as filter;
use numpy::{
    PyArray2, PyArrayDescrMethods, PyArrayMethods, PyReadonlyArray2, PyUntypedArrayMethods,
};
use pyo3::prelude::*;

struct Settings {
    high: f32,
    low: f32,
    contrast: f32,
    saturation: f32,
    variance: f32,
    iterations: usize,
}

// Each detector pixel would produce four identical samples. Accumulate in
// the reference order (right, left, down, up), clip, then rebin TL BL BR TR.
// Do not cancel like terms: every binary32 subtraction is observable.
#[inline(always)]
fn response<const TOP: bool>(c: f32, l: f32, r: f32, u: f32, d: f32) -> f32 {
    let a = 4.0 * c - c - l;
    let b = 4.0 * c - r - c;
    let (tl, tr) = if TOP {
        // The top edge in imutils.c uses one double expression per pixel.
        let t = f64::from(c);
        (
            ((4.0 * t - t - f64::from(l) - t) as f32),
            ((4.0 * t - f64::from(r) - t - t) as f32),
        )
    } else {
        (a - c - u, b - c - u)
    };
    let bl = a - d - c;
    let br = b - d - c;
    (tl.max(0.) + bl.max(0.) + br.max(0.) + tr.max(0.)) * 0.25
}

fn signal_row<const TOP: bool>(
    row: &[f32],
    up: &[f32],
    down: &[f32],
    noise: &mut [f32],
    signal: &mut [f32],
) {
    let end = row.len() - 1;
    let up = &up[..row.len()];
    let down = &down[..row.len()];
    let noise = &mut noise[..row.len()];
    let signal = &mut signal[..row.len()];
    let calc = |i: usize, l: f32, r: f32, variance: &mut f32| {
        *variance = variance.max(0.00001).sqrt();
        response::<TOP>(row[i], l, r, up[i], down[i]) / (2.0 * *variance)
    };
    signal[0] = calc(0, 0., row[1], &mut noise[0]);
    for i in 1..end {
        signal[i] = calc(i, row[i - 1], row[i + 1], &mut noise[i]);
    }
    signal[end] = calc(end, row[end - 1], 0., &mut noise[end]);
}

// Both stencils copy the entire border on *each* pass, including for the
// clipped-corner 5x5 stencil. All mask bytes are canonical zero or one.
fn grow<const R: usize>(src: &[u8], dst: &mut [u8], w: usize) {
    dst.copy_from_slice(src);
    let h = src.len() / w;
    for y in R..h - R {
        let i = y * w + R;
        let target = &mut dst[i..i + w - 2 * R];
        for dy in 0..=2 * R {
            let span = if R == 2 && dy.abs_diff(R) == 2 { 1 } else { R };
            let j = (y + dy - R) * w + R;
            for x in j - span..=j + span {
                let input = &src[x..x + target.len()];
                for (v, b) in target.iter_mut().zip(input) {
                    *v |= b;
                }
            }
        }
    }
}

fn bad_pixels(data: &[f32], incoming: Option<&[u8]>, w: usize, level: f32) -> Option<Vec<u8>> {
    let mut mask = vec![0; data.len()];
    if let Some(pixels) = incoming {
        if pixels.iter().any(|&p| p > 1) {
            return None;
        }
        grow::<1>(pixels, &mut mask, w);
    }
    if data.iter().any(|&x| x >= level) {
        let mut smooth = vec![0.; data.len()];
        filter::<7>(data, &mut smooth, w);
        let core = (f64::from(level) / 10.) as f32;
        let mut saturated: Vec<_> = data
            .iter()
            .zip(smooth)
            .map(|(&x, m)| u8::from(x >= level && m > core))
            .collect();
        let mut tmp = vec![0; data.len()];
        grow::<2>(&saturated, &mut tmp, w);
        grow::<2>(&tmp, &mut saturated, w);
        for (m, s) in mask.iter_mut().zip(saturated) {
            *m |= s;
        }
    }
    mask.contains(&0).then_some(mask)
}

#[derive(Default)]
struct Scratch {
    image: Vec<f32>,
    variance: Vec<f32>,
    noise: Vec<f32>,
    signal: Vec<f32>,
    fine: Vec<f32>,
    smooth: Vec<f32>,
    candidate: Vec<u8>,
    grown: Vec<u8>,
    high: Vec<u8>,
    good: Vec<u8>,
}

impl Scratch {
    fn detect(&mut self, w: usize, settings: &Settings) {
        let n = self.image.len();
        let h = n / w;
        self.noise.resize(n, 0.);
        self.signal.resize(n, 0.);
        self.fine.resize(n, 0.);
        self.smooth.resize(n, 0.);
        self.candidate.resize(n, 0);
        self.high.resize(n, 0);
        self.grown.resize(n, 0);
        filter::<7>(&self.variance, &mut self.noise, w);
        let zero = vec![0.; w];
        for y in 0..h {
            let i = y * w;
            let row = &self.image[i..i + w];
            let down = if y + 1 < h {
                &self.image[i + w..i + 2 * w]
            } else {
                &zero
            };
            let sig = &mut self.signal[i..i + w];
            let noise = &mut self.noise[i..i + w];
            if y == 0 {
                signal_row::<true>(row, &zero, down, noise, sig);
            } else {
                signal_row::<false>(row, &self.image[i - w..i], down, noise, sig);
            }
        }
        filter::<7>(&self.signal, &mut self.smooth, w);
        for (((s, m), high), good) in self
            .signal
            .iter_mut()
            .zip(&self.smooth)
            .zip(&mut self.high)
            .zip(&self.good)
        {
            *s -= m;
            *high = u8::from(*s > settings.high) & good;
        }
        if !self.high.contains(&1) {
            self.candidate.fill(0);
            return;
        }
        filter::<5>(&self.image, &mut self.fine, w);
        filter::<9>(&self.fine, &mut self.smooth, w);
        for i in 0..n {
            let f = (self.fine[i] - self.smooth[i]) / self.noise[i];
            self.candidate[i] =
                self.high[i] & u8::from(self.signal[i] / f.max(0.01) > settings.contrast);
        }
        grow::<1>(&self.candidate, &mut self.grown, w);
        for (v, high) in self.grown.iter_mut().zip(&self.high) {
            *v &= high;
        }
        grow::<1>(&self.grown, &mut self.candidate, w);
        for ((v, s), good) in self.candidate.iter_mut().zip(&self.signal).zip(&self.good) {
            *v &= u8::from(*s > settings.low) & good;
        }
    }
}

// Signal depends on a radius-three noise filter followed by another
// radius-three filter. Fine structure has radii two and four. The two
// neighbor expansions add two more pixels to either dependence cone.
const HALO: usize = 8;
const TILE_W: usize = 256;
const TILE_H: usize = 96;

struct Frame<'a> {
    image: &'a mut [f32],
    variance: Vec<f32>,
    bad: Vec<u8>,
    cosmic: &'a mut [bool],
    w: usize,
}

impl Frame<'_> {
    fn iteration(&mut self, work: &mut Scratch, first: bool, settings: &Settings) -> bool {
        let w = self.w;
        let h = self.image.len() / w;
        let mut found = false;
        for y in (0..h).step_by(TILE_H) {
            let top = y.saturating_sub(HALO);
            let end_y = (y + TILE_H).min(h);
            let bottom = (end_y + HALO).min(h);
            for x in (0..w).step_by(TILE_W) {
                let left = x.saturating_sub(HALO);
                let end_x = (x + TILE_W).min(w);
                let right = (end_x + HALO).min(w);
                // Only previously flagged pixels may have changed. A flag
                // from this pass can cause extra work but never a false skip.
                if !first
                    && !(top..bottom)
                        .any(|j| self.cosmic[j * w + left..j * w + right].contains(&true))
                {
                    continue;
                }
                work.image.clear();
                work.variance.clear();
                work.good.clear();
                for j in top..bottom {
                    let row = j * w + left..j * w + right;
                    work.image.extend_from_slice(&self.image[row.clone()]);
                    work.variance.extend_from_slice(&self.variance[row.clone()]);
                    work.good.extend(self.bad[row].iter().map(|&p| 1 - p));
                }
                let stride = right - left;
                work.detect(stride, settings);
                for j in y..end_y {
                    let start = (j - top) * stride + x - left;
                    let flags = &work.candidate[start..start + end_x - x];
                    if flags.contains(&1) {
                        found = true;
                        for (p, &c) in self.cosmic[j * w + x..j * w + end_x].iter_mut().zip(flags) {
                            *p |= c == 1;
                        }
                    }
                }
            }
        }
        found
    }

    // Both channels use the same survivors, in row-major order. No write
    // can affect another sum because every written location is excluded.
    fn repair(
        &mut self,
        background: &mut Option<(f32, f32)>,
        sky: &impl Fn(&[u8]) -> (f32, f32),
    ) -> Option<()> {
        let w = self.w;
        let h = self.image.len() / w;
        for y in 2..h - 2 {
            for x in 2..w - 2 {
                let i = y * w + x;
                if !self.cosmic[i] {
                    continue;
                }
                let (mut s, mut v, mut count) = (0f32, 0f32, 0);
                for j in y - 2..=y + 2 {
                    for k in j * w + x - 2..=j * w + x + 2 {
                        if !self.cosmic[k] && self.bad[k] == 0 {
                            s += self.image[k];
                            v += self.variance[k];
                            count += 1;
                        }
                    }
                }
                let (new_s, new_v) = if count == 0 {
                    *background.get_or_insert_with(|| sky(&self.bad))
                } else {
                    (
                        (f64::from(s) / f64::from(count)) as f32,
                        (f64::from(v) / f64::from(count)) as f32,
                    )
                };
                if !ordinary(new_s) || !ordinary(new_v) {
                    return None;
                }
                self.image[i] = new_s;
                self.variance[i] = new_v;
            }
        }
        Some(())
    }
}

fn ordinary(x: f32) -> bool {
    x.to_bits() == 0 || (2f32.powi(-24)..=2f32.powi(38)).contains(&x.abs())
}

fn detect<T: Copy>(
    src: &[T],
    frame: &mut Frame<'_>,
    incoming: Option<&[u8]>,
    settings: &Settings,
    scale: impl Fn(T) -> f32,
) -> Option<usize> {
    for (i, &raw) in src.iter().enumerate() {
        let value = scale(raw);
        let var = value + settings.variance;
        if !ordinary(value) || !ordinary(var) {
            return None;
        }
        frame.image[i] = value;
        frame.variance[i] = var;
    }
    frame.bad = bad_pixels(frame.image, incoming, frame.w, settings.saturation)?;
    let mut work = Scratch::default();
    let mut background = None;
    let sky = |bad: &[u8]| {
        // Lower middle for even counts. Adding a constant is monotone
        // after rounding, so the same rank gives the variance background.
        let mut good: Vec<_> = src
            .iter()
            .zip(bad)
            .filter(|(_, b)| **b == 0)
            .map(|(&x, _)| scale(x))
            .collect();
        let rank = (good.len() - 1) / 2;
        let x = *good.select_nth_unstable_by(rank, f32::total_cmp).1;
        (x, x + settings.variance)
    };
    for i in 0..settings.iterations {
        if !frame.iteration(&mut work, i == 0, settings) {
            return Some(i + 1);
        }
        frame.repair(&mut background, &sky)?;
    }
    Some(settings.iterations)
}

type Detection<'py> = (Bound<'py, PyArray2<bool>>, Bound<'py, PyArray2<f32>>, usize);

#[pyfunction]
#[pyo3(signature=(image, mask, params, iterations))]
pub fn lacosmic<'py>(
    py: Python<'py>,
    image: &Bound<'py, PyAny>,
    mask: Option<PyReadonlyArray2<'py, u8>>,
    params: [f32; 6],
    iterations: usize,
) -> PyResult<Option<Detection<'py>>> {
    let [gain, read_noise, high, fraction, contrast, saturation] = params;
    if !(1..=16).contains(&iterations)
        || !(1. / 256. ..=1024.).contains(&gain)
        || ![read_noise, high, fraction, contrast, saturation]
            .iter()
            .all(|x| (0. ..=1e10).contains(x))
        || read_noise > 65536.
    {
        return Ok(None);
    }
    let settings = Settings {
        high,
        low: high * fraction,
        contrast,
        saturation,
        iterations,
        variance: read_noise * read_noise,
    };
    fn inner<'py, T: numpy::Element + Copy>(
        py: Python<'py>,
        image: PyReadonlyArray2<'py, T>,
        mask: Option<PyReadonlyArray2<'py, u8>>,
        settings: &Settings,
        gain: f32,
        scale: impl Fn(T) -> f32,
    ) -> PyResult<Option<Detection<'py>>> {
        let (h, w) = (image.shape()[0], image.shape()[1]);
        if h < 9
            || !(9..=65536).contains(&w)
            || h > 16_777_216 / w
            || !image.is_c_contiguous()
            || image.data().align_offset(std::mem::align_of::<T>()) != 0
            || image.dtype().is_native_byteorder() != Some(true)
        {
            return Ok(None);
        }
        let incoming = if let Some(m) = &mask {
            if m.shape() != [h, w] || !m.is_c_contiguous() {
                return Ok(None);
            }
            Some(m.as_slice()?)
        } else {
            None
        };
        let cleaned = PyArray2::<f32>::zeros(py, [h, w], false);
        let flags = PyArray2::<bool>::zeros(py, [h, w], false);
        let count = {
            let mut pixels = cleaned.readwrite();
            let mut bits = flags.readwrite();
            let mut frame = Frame {
                image: pixels.as_slice_mut()?,
                variance: vec![0.; w * h],
                bad: vec![],
                cosmic: bits.as_slice_mut()?,
                w,
            };
            let Some(count) = detect(image.as_slice()?, &mut frame, incoming, settings, scale)
            else {
                return Ok(None);
            };
            for v in frame.image.iter_mut() {
                *v /= gain;
            }
            count
        };
        Ok(Some((flags, cleaned, count)))
    }
    if let Ok(input) = image.extract::<PyReadonlyArray2<f64>>() {
        inner(py, input, mask, &settings, gain, |x| {
            if x.to_bits() == 0 || (2f64.powi(-24)..=2f64.powi(25)).contains(&x.abs()) {
                (x * f64::from(gain)) as f32
            } else {
                f32::NAN
            }
        })
    } else if let Ok(input) = image.extract::<PyReadonlyArray2<f32>>() {
        inner(py, input, mask, &settings, gain, |x| {
            if x.to_bits() == 0 || (2f32.powi(-24)..=2f32.powi(25)).contains(&x.abs()) {
                x * gain
            } else {
                f32::NAN
            }
        })
    } else {
        Ok(None)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn expanded_grid_and_rebin() {
        let (h, w) = (17, 49);
        let data: Vec<_> = (0..w * h)
            .map(|i| ((i * 29 % 53) as f32 - 21.25) * 2f32.powi((i * 11 % 34) as i32 - 14))
            .collect();
        let sample = |y: usize, x: usize| data[y / 2 * w + x / 2];
        let conv = |y: usize, x: usize| {
            let c = sample(y, x);
            let neighbors = [
                (y, x + 1),
                (y, x.wrapping_sub(1)),
                (y + 1, x),
                (y.wrapping_sub(1), x),
            ];
            let valid = neighbors
                .into_iter()
                .filter(|&(v, u)| v < 2 * h && u < 2 * w);
            let z = if y == 0 {
                valid.fold(4. * f64::from(c), |s, (v, u)| s - f64::from(sample(v, u))) as f32
            } else {
                valid.fold(4. * c, |s, (v, u)| s - sample(v, u))
            };
            z.max(0.)
        };
        for i in 0..data.len() {
            let (y, x) = (i / w, i % w);
            let at = |v: usize, u: usize| if v < h && u < w { data[v * w + u] } else { 0. };
            let r = |top| {
                let c = data[i];
                let l = at(y, x.wrapping_sub(1));
                let r = at(y, x + 1);
                let u = at(y.wrapping_sub(1), x);
                let d = at(y + 1, x);
                if top {
                    response::<true>(c, l, r, u, d)
                } else {
                    response::<false>(c, l, r, u, d)
                }
            };
            let (v, u) = (2 * y, 2 * x);
            let expected = (conv(v, u) + conv(v + 1, u) + conv(v + 1, u + 1) + conv(v, u + 1)) / 4.;
            assert_eq!(r(y == 0).to_bits(), expected.to_bits());
        }
    }

    #[test]
    fn basis_masks_and_copied_margins() {
        let (h, w) = (9, 11);
        for i in 0..w * h {
            let mut src = vec![0; w * h];
            src[i] = 1;
            for r in [1, 2] {
                let mut dst = vec![2; w * h];
                if r == 1 {
                    grow::<1>(&src, &mut dst, w);
                } else {
                    grow::<2>(&src, &mut dst, w);
                }
                for (j, &v) in dst.iter().enumerate() {
                    let (y, x) = (j / w, j % w);
                    let (dy, dx) = (y.abs_diff(i / w), x.abs_diff(i % w));
                    let edge = y.min(h - 1 - y).min(x.min(w - 1 - x)) < r;
                    let hit = dx.max(dy) <= r && dx + dy <= r + 1;
                    assert_eq!(v, u8::from(if edge { i == j } else { hit }));
                }
            }
        }
    }
}
