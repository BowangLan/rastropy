//! Pixel cutouts and flux-weighted centroids, in image (row, column) order.
use numpy::{PyArray2, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::prelude::*;

const LIMIT: usize = 1 << 30;
const MAX_SAMPLES: usize = 4096;
type Window = (usize, usize, usize, usize);

/// Compute half-open source and stamp intervals. Return None on every
/// failure so the original routine decides exception ordering and messages.
fn interval(large: usize, small: usize, pos: f64, mode: u8, rounding: u8) -> Option<Window> {
    if large == 0
        || small == 0
        || large > LIMIT
        || small > LIMIT
        || !pos.is_finite()
        || pos.abs() > LIMIT as f64
    {
        return None;
    }
    let edge = pos - 0.5 * small as f64;
    let start = match rounding {
        0 => edge.ceil(),
        1 => edge.floor(),
        2 => {
            let whole = edge.trunc();
            if (edge - whole).abs() == 0.5 && whole as i64 % 2 == 0 {
                whole
            } else {
                edge.round()
            }
        }
        _ => return None,
    } as i64;
    let end = start + small as i64;
    let lo = start.max(0);
    let hi = end.min(large as i64);
    if lo >= hi || mode > 2 || (mode == 2 && (lo != start || hi != end)) {
        return None;
    }
    let offset = if mode == 1 { lo } else { start };
    Some((
        lo as usize,
        hi as usize,
        (lo - offset) as usize,
        (hi - offset) as usize,
    ))
}

#[pyfunction]
pub fn stamp_intervals(
    large: (usize, usize),
    small: (usize, usize),
    position: (f64, f64),
    mode: u8,
    rounding: u8,
) -> Option<(Window, Window)> {
    if !crate::short_stack_mad::short_stack_fp_supported() {
        return None;
    }
    Some((
        interval(large.0, small.0, position.0, mode, rounding)?,
        interval(large.1, small.1, position.1, mode, rounding)?,
    ))
}

struct Image<'a, T> {
    pixels: &'a [T],
    height: usize,
    width: usize,
    mask: Option<&'a [u8]>,
    stamp: (usize, usize),
    footprint: Option<&'a [u8]>,
}

impl<T: Copy + Into<f64>> Image<'_, T> {
    // An odd square of side 3..11 has exactly one tail value after
    // 1..15 groups of eight. Keep the three NumPy reduction trees in
    // registers, with the same lane order and a separate final addition.
    fn square<const S: usize>(&self, top: usize, left: usize) -> Option<[f64; 2]> {
        debug_assert!((3..=11).contains(&S) && S % 2 == 1);
        let mut mass = [0.0; 8];
        let mut mx = [0.0; 8];
        let mut my = [0.0; 8];
        let mut valid = true;
        for r in 0..S {
            let offset = (top + r) * self.width + left;
            for (c, &pixel) in self.pixels[offset..offset + S].iter().enumerate() {
                let i = r * S + c;
                let v = pixel.into();
                valid &= (v == 0.0) | ((v.abs() >= 1e-110) & (v.abs() <= 1e100));
                if i == S * S - 1 {
                    if !valid {
                        return None;
                    }
                    let sum = |a: [f64; 8], tail: f64| {
                        0.0 + ((((a[0] + a[1]) + (a[2] + a[3])) + ((a[4] + a[5]) + (a[6] + a[7])))
                            + tail)
                    };
                    return Some(finish(
                        sum(mass, v),
                        sum(mx, c as f64 * v),
                        sum(my, r as f64 * v),
                        left,
                        top,
                    ));
                }
                // Start each lane by assignment to retain the sign of zero.
                let j = i % 8;
                if i < 8 {
                    mass[j] = v;
                    mx[j] = c as f64 * v;
                    my[j] = r as f64 * v;
                } else {
                    mass[j] += v;
                    mx[j] += c as f64 * v;
                    my[j] += r as f64 * v;
                }
            }
        }
        unreachable!("positive odd square has a last pixel")
    }

    fn centroid(&self, x: f64, y: f64, scratch: &mut [f64]) -> Option<[f64; 2]> {
        if !(0.0..=(self.height - 1) as f64).contains(&y)
            || !(0.0..=(self.width - 1) as f64).contains(&x)
        {
            return None;
        }
        let (top, bottom, sy, _) = interval(self.height, self.stamp.0, y, 0, 0)?;
        let (left, right, sx, _) = interval(self.width, self.stamp.1, x, 0, 0)?;
        if self.mask.is_none() && self.footprint.is_none() && bottom - top == right - left {
            match bottom - top {
                3 => return self.square::<3>(top, left),
                5 => return self.square::<5>(top, left),
                7 => return self.square::<7>(top, left),
                9 => return self.square::<9>(top, left),
                11 => return self.square::<11>(top, left),
                _ => {}
            }
        }
        let n = (bottom - top) * (right - left);
        let (data, moments) = scratch.split_at_mut(n);
        let (mx, my) = moments[..2 * n].split_at_mut(n);
        let mut any = false;
        let mut i = 0;
        for r in top..bottom {
            let row = r * self.width;
            let fp = (r - top + sy) * self.stamp.1 + sx;
            for c in left..right {
                let j = row + c;
                let valid = !self.mask.is_some_and(|m| m[j] != 0)
                    && !self.footprint.is_some_and(|f| f[fp + (c - left)] == 0);
                let v: f64 = if valid { self.pixels[j].into() } else { 0.0 };
                // Nonfinite unmasked data must emit the reference warning.
                // Conservative exponent limits also avoid FP range warnings.
                if v != 0.0 && !(1e-110..=1e100).contains(&v.abs()) {
                    return None;
                }
                any |= valid;
                data[i] = v;
                mx[i] = (c - left) as f64 * v;
                my[i] = (r - top) as f64 * v;
                i += 1;
            }
        }
        if !any {
            return None;
        }
        Some(finish(
            0.0 + crate::pairwise_sum(data),
            0.0 + crate::pairwise_sum(mx),
            0.0 + crate::pairwise_sum(my),
            left,
            top,
        ))
    }
}

fn finish(total: f64, mx: f64, my: f64, left: usize, top: usize) -> [f64; 2] {
    if total.abs() < 1e-30 {
        [f64::NAN; 2]
    } else {
        [mx / total + left as f64, my / total + top as f64]
    }
}

fn aligned<T: numpy::Element, D: numpy::ndarray::Dimension>(
    a: &numpy::PyReadonlyArray<'_, T, D>,
) -> bool {
    a.is_c_contiguous() && a.data().align_offset(std::mem::align_of::<T>()) == 0
}

fn compute<'py, T: numpy::Element + Copy + Into<f64>>(
    py: Python<'py>,
    image: PyReadonlyArray2<'py, T>,
    x: PyReadonlyArray1<'py, f64>,
    y: PyReadonlyArray1<'py, f64>,
    stamp: (usize, usize),
    mask: Option<PyReadonlyArray2<'py, u8>>,
    footprint: Option<PyReadonlyArray2<'py, u8>>,
) -> PyResult<Option<Bound<'py, PyArray2<f64>>>> {
    let height = image.shape()[0];
    let width = image.shape()[1];
    if !crate::short_stack_mad::short_stack_fp_supported()
        || !aligned(&image)
        || !aligned(&x)
        || !aligned(&y)
        || !(1..=LIMIT).contains(&height)
        || !(1..=LIMIT).contains(&width)
        || !(1..=4_194_304).contains(&x.len())
        || x.len() != y.len()
        || !(1..=MAX_SAMPLES).contains(&stamp.0.saturating_mul(stamp.1))
        || mask
            .as_ref()
            .is_some_and(|m| !aligned(m) || m.shape() != image.shape())
        || footprint
            .as_ref()
            .is_some_and(|f| !aligned(f) || f.shape() != [stamp.0, stamp.1])
    {
        return Ok(None);
    }
    let scene = Image {
        pixels: image.as_slice()?,
        height,
        width,
        stamp,
        mask: mask.as_ref().map(|m| m.as_slice()).transpose()?,
        footprint: footprint.as_ref().map(|m| m.as_slice()).transpose()?,
    };
    let mut scratch = vec![0.0; 3 * stamp.0 * stamp.1];
    // The public x and y results are strided views of one owning ndarray.
    let out = PyArray2::<f64>::zeros(py, [x.len(), 2], false);
    {
        let mut write = out.readwrite();
        let rows = write.as_slice_mut()?.chunks_exact_mut(2);
        for ((&u, &v), row) in x.as_slice()?.iter().zip(y.as_slice()?).zip(rows) {
            let Some(center) = scene.centroid(u, v, &mut scratch) else {
                return Ok(None);
            };
            row.copy_from_slice(&center);
        }
    }
    Ok(Some(out))
}

#[pyfunction]
#[pyo3(signature=(image,x,y,stamp,mask=None,footprint=None))]
pub fn centroid_stamps<'py>(
    py: Python<'py>,
    image: &Bound<'py, PyAny>,
    x: PyReadonlyArray1<'py, f64>,
    y: PyReadonlyArray1<'py, f64>,
    stamp: (usize, usize),
    mask: Option<PyReadonlyArray2<'py, u8>>,
    footprint: Option<PyReadonlyArray2<'py, u8>>,
) -> PyResult<Option<Bound<'py, PyArray2<f64>>>> {
    if let Ok(a) = image.extract::<PyReadonlyArray2<f64>>() {
        compute(py, a, x, y, stamp, mask, footprint)
    } else {
        compute(
            py,
            image.extract::<PyReadonlyArray2<f32>>()?,
            x,
            y,
            stamp,
            mask,
            footprint,
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn enumerate_overlapping_pixels() {
        for large in 1..=18 {
            for small in 1..=18 {
                for i in -80..=150 {
                    let center = i as f64 / 4.0;
                    let start = (center - small as f64 / 2.0).ceil() as i64;
                    let pairs: Vec<_> = (0..small)
                        .filter_map(|k| {
                            let origin = start + k as i64;
                            (0..large as i64)
                                .contains(&origin)
                                .then_some((origin as usize, k))
                        })
                        .collect();
                    for mode in 0..=2 {
                        let bounds = interval(large, small, center, mode, 0);
                        if pairs.is_empty() || (mode == 2 && pairs.len() != small) {
                            assert!(bounds.is_none());
                        } else {
                            let (a, b, c, d) = bounds.unwrap();
                            let expected = pairs
                                .iter()
                                .enumerate()
                                .map(|(j, &(v, k))| (v, if mode == 1 { j } else { k }));
                            assert!((a..b).zip(c..d).eq(expected));
                            assert_eq!(b - a, d - c);
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn partial_footprint_and_zero_mass() {
        let mut scratch = [0.0; 27];
        let mut img = Image {
            pixels: &[1.0, 2.0, 3.0, 4.0],
            height: 2,
            width: 2,
            stamp: (3, 3),
            footprint: Some(&[0, 0, 0, 0, 1, 1, 0, 1, 0]),
            mask: None,
        };
        assert_eq!(img.centroid(0., 0., &mut scratch), Some([2. / 6., 3. / 6.]));
        img.mask = Some(&[1, 1, 1, 0]);
        assert!(img.centroid(0., 0., &mut scratch).is_none());
        img.mask = None;
        img.pixels = &[0.; 4];
        assert!(img
            .centroid(0., 0., &mut scratch)
            .unwrap()
            .iter()
            .all(|v| v.is_nan()));
    }
}
