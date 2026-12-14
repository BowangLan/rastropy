//! Overscan-corrected flat selection for unsigned 16-bit detectors.
//! Binary32 represents every row sum and both middle values exactly.

use numpy::{PyArray2, PyArrayMethods, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::{exceptions::PyValueError, prelude::*};

const MAX_PIXELS: usize = 1 << 27;

#[derive(Clone, Copy)]
struct Area {
    stride: usize,
    data: (usize, usize),
    overscan: (usize, usize),
}

impl Area {
    fn valid(self) -> bool {
        let (a, b) = self.data;
        let (c, d) = self.overscan;
        a < b
            && b <= self.stride
            && c < d
            && d <= self.stride
            && (b <= c || d <= a)
            && d - c <= 64
            && (d - c).is_power_of_two()
    }

    fn width(self) -> usize {
        self.overscan.1 - self.overscan.0
    }

    fn bias<const STORED: bool>(self, row: &[u16]) -> usize {
        row[self.overscan.0..self.overscan.1]
            .iter()
            .map(|&x| physical::<STORED>(x) as usize)
            .sum()
    }
}

#[inline]
fn physical<const STORED: bool>(x: u16) -> u16 {
    if STORED {
        u16::from_be(x) ^ 0x8000
    } else {
        x
    }
}

// A histogram bin is the signed numerator of pixel - row_mean,
// translated by span. Both middle ranks are zero based.
fn middle(hist: &[u32], count: u32, span: usize, width: usize) -> f32 {
    let mut prefix = 0;
    let mut lo = None;
    for (i, &n) in hist.iter().enumerate() {
        prefix += n;
        if prefix > (count - 1) / 2 {
            let a = *lo.get_or_insert(i);
            if prefix > count / 2 {
                return (a as i32 + i as i32 - 2 * span as i32) as f32 / (2 * width) as f32;
            }
        }
    }
    unreachable!("nonempty validated histogram")
}

fn median<const STORED: bool>(flat: &[u16], area: Area) -> f32 {
    let width = area.width();
    let span = u16::MAX as usize * width;
    let mut hist = vec![0_u32; 2 * span + 1];
    for row in flat.chunks_exact(area.stride) {
        let offset = span - area.bias::<STORED>(row);
        for &x in &row[area.data.0..area.data.1] {
            hist[physical::<STORED>(x) as usize * width + offset] += 1;
        }
    }
    let count = flat.len() / area.stride * (area.data.1 - area.data.0);
    middle(&hist, count as u32, span, width)
}

fn prepare<const STORED: bool>(
    area: Area,
    image: &[u16],
    flat: &[u16],
    output: &mut [f32],
    window: (usize, usize, usize, usize),
    limits: (f32, f32),
) -> Option<f32> {
    let norm = median::<STORED>(flat, area);
    if norm == 0.0 {
        return None;
    }
    let (y0, y1, x0, x1) = window;
    let samples = area.width() as f32;
    let rows = y0 * area.stride..y1 * area.stride;
    for ((obj, refrow), out) in image[rows.clone()]
        .chunks_exact(area.stride)
        .zip(flat[rows].chunks_exact(area.stride))
        .zip(output.chunks_exact_mut(x1 - x0))
    {
        let zero = area.bias::<STORED>(obj) as f32 / samples;
        let base = area.bias::<STORED>(refrow) as f32 / samples;
        for ((&x, &f), dest) in obj[x0..x1].iter().zip(&refrow[x0..x1]).zip(out) {
            // Retain the binary32 division, including rounding at either cut.
            let ratio = (physical::<STORED>(f) as f32 - base) / norm;
            *dest = if ratio < limits.0 || ratio > limits.1 {
                f32::NAN
            } else {
                physical::<STORED>(x) as f32 - zero
            };
        }
    }
    Some(norm)
}

fn invalid() -> PyErr {
    PyValueError::new_err(
        "expected aligned, contiguous, disjoint CCD output and valid input geometry",
    )
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn prepare_ccd(
    image: PyReadonlyArray2<'_, u16>,
    flat: PyReadonlyArray2<'_, u16>,
    output: &Bound<'_, PyArray2<f32>>,
    data: (usize, usize),
    overscan: (usize, usize),
    window: (usize, usize, usize, usize),
    limits: (f32, f32),
    stored: bool,
) -> PyResult<Option<f32>> {
    let (y0, y1, x0, x1) = window;
    let [height, stride] = image.shape() else {
        return Err(invalid());
    };
    let area = Area {
        stride: *stride,
        data,
        overscan,
    };
    if !area.valid()
        || !matches!(height.checked_mul(*stride), Some(1..=MAX_PIXELS))
        || flat.shape() != image.shape()
        || y0 >= y1
        || y1 > *height
        || x0 >= x1
        || x0 < data.0
        || x1 > data.1
        || output.shape() != [y1 - y0, x1 - x0]
        || !output.is_c_contiguous()
        || output.data().align_offset(std::mem::align_of::<f32>()) != 0
        || !limits.0.is_finite()
        || !limits.1.is_finite()
        || limits.0 > limits.1
    {
        return Err(invalid());
    }
    for a in [&image, &flat] {
        let src = a.data() as usize;
        let dst = output.data() as usize;
        if !a.is_c_contiguous()
            || a.data().align_offset(std::mem::align_of::<u16>()) != 0
            || (src < dst.saturating_add(output.len() * 4) && dst < src.saturating_add(a.len() * 2))
        {
            return Err(invalid());
        }
    }
    if !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(None);
    }
    let mut writable = output.try_readwrite().map_err(|_| invalid())?;
    let out = writable.as_slice_mut()?;
    let obj = image.as_slice()?;
    let reference = flat.as_slice()?;
    Ok(if stored {
        prepare::<true>(area, obj, reference, out, window, limits)
    } else {
        prepare::<false>(area, obj, reference, out, window, limits)
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn all_sensor_codes() {
        for n in 0..=u16::MAX {
            assert_eq!(physical::<true>((n ^ 0x8000).to_be()), n);
            assert_eq!(physical::<false>(n), n);
        }
    }

    #[test]
    fn ranks_and_translation() {
        for a in 0..=5 {
            for b in 0..=5 {
                for c in 0..=5 {
                    let n = a + b + c;
                    if n == 0 {
                        continue;
                    }
                    let mut v = vec![-0.5; a];
                    v.extend(vec![0.0; b]);
                    v.extend(vec![0.5; c]);
                    assert_eq!(
                        middle(&[a as u32, b as u32, c as u32], n as u32, 1, 2),
                        (v[(n - 1) / 2] + v[n / 2]) / 2.0
                    );
                }
            }
        }
    }

    #[test]
    fn zero_norm_does_not_write() {
        let a = Area {
            stride: 3,
            data: (0, 1),
            overscan: (1, 3),
        };
        let mut dst = [42.0];
        assert_eq!(
            prepare::<false>(a, &[1; 3], &[3, 2, 4], &mut dst, (0, 1, 0, 1), (0.8, 1.2)),
            None
        );
        assert_eq!(dst, [42.0]);
    }

    #[test]
    fn maximal_width_and_extremes() {
        let a = Area {
            stride: 65,
            data: (64, 65),
            overscan: (0, 64),
        };
        let mut row = [u16::MAX; 65];
        row[64] = 0;
        assert_eq!(median::<false>(&row, a), -65535.0);
        row.fill(0);
        row[64] = 65535;
        assert_eq!(median::<false>(&row, a), 65535.0);
    }
}
