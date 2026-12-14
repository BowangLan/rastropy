//! Evaluate direct, NaN-aware convolution at missing samples only.
//! Keep the GIL and borrow inputs read-only. Output is a sparse patch.

use numpy::{IntoPyArray, PyArray1, PyArrayMethods, PyReadonlyArrayDyn, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const MAX_PIXELS: usize = 1 << 27;
const MAX_KERNEL: usize = 1 << 20;
const MAX_MISSING: usize = 1 << 22;
const MAX_WORK: usize = 1 << 28;

#[derive(Clone, Copy, PartialEq)]
enum Boundary {
    Valid,
    Fill,
    Extend,
    Wrap,
}

impl Boundary {
    #[inline]
    fn position(self, i: isize, n: usize) -> Option<usize> {
        if (i as usize) < n {
            return Some(i as usize);
        }
        match self {
            Boundary::Extend => Some(if i < 0 { 0 } else { n - 1 }),
            Boundary::Wrap => Some(i.rem_euclid(n as isize) as usize),
            _ => None,
        }
    }
}

trait Pixel: Copy + Into<f64> + numpy::Element {
    fn gaps(data: &[Self], limit: usize) -> Option<Vec<i64>>;
}

macro_rules! pixel {
    ($type:ty, $quiet:expr) => {
        impl Pixel for $type {
            fn gaps(data: &[Self], limit: usize) -> Option<Vec<i64>> {
                let mut missing = Vec::new();
                let bound = (1e30 as $type).to_bits();
                // A block maximum lets the compiler check clean runs in
                // parallel. Compare bit patterns to avoid quieting NaNs.
                for (block, part) in data.chunks(64).enumerate() {
                    if part.iter().map(|x| x.abs().to_bits()).max().unwrap() <= bound {
                        continue;
                    }
                    for (i, &v) in part.iter().enumerate() {
                        let bits = v.abs().to_bits();
                        if bits > bound {
                            if bits < <$type>::INFINITY.to_bits() + $quiet || missing.len() >= limit
                            {
                                return None;
                            }
                            missing.push((block * 64 + i) as i64);
                        }
                    }
                }
                Some(missing)
            }
        }
    };
}

pixel!(f32, 1 << 22);
pixel!(f64, 1 << 51);

#[derive(Default)]
struct Weighted {
    value: f64,
    weight: f64,
}

impl Weighted {
    #[inline]
    fn add(&mut self, sample: f64, weight: f64) {
        if !sample.is_nan() {
            // Preserve the C implementation's scalar multiplication and
            // accumulation order. Do not combine them into a fused operation.
            self.value += sample * weight;
            self.weight += weight;
        }
    }
}

// Embed a spectrum or image in the trailing axes of a 3D volume.
fn shape(s: &[usize], limit: usize) -> Option<[usize; 3]> {
    if !(1..=3).contains(&s.len()) || s.contains(&0) {
        return None;
    }
    let mut dims = [1; 3];
    dims[3 - s.len()..].copy_from_slice(s);
    dims.iter()
        .try_fold(1usize, |a, &n| a.checked_mul(n))
        .filter(|&size| size <= limit)
        .map(|_| dims)
}

struct Stencil<'a, T> {
    input: &'a [T],
    size: [usize; 3],
    kernel: &'a [f64],
    width: [usize; 3],
    boundary: Boundary,
    fill: f64,
}

impl<T: Pixel> Stencil<'_, T> {
    fn value(&self, index: usize) -> Option<f64> {
        let [nz, ny, nx] = self.size;
        let [kz, ky, kx] = self.width;
        let x = index % nx;
        let y = (index / nx) % ny;
        let z = index / (nx * ny);
        let start = |i: usize, k: usize| i as isize - (k / 2) as isize;
        let (sz, sy, sx) = (start(z, kz), start(y, ky), start(x, kx));
        let fits = |i: isize, k: usize, n: usize| i >= 0 && i as usize + k <= n;
        let inside = fits(sz, kz, nz) && fits(sy, ky, ny) && fits(sx, kx, nx);
        if !inside && self.boundary == Boundary::Valid {
            return Some(0.0);
        }
        let mut sum = Weighted::default();
        let mut end = self.kernel.len();
        // Iterate the input window in C order and the kernel in reverse.
        for dz in 0..kz {
            let zi = self.boundary.position(sz + dz as isize, nz);
            for dy in 0..ky {
                let yi = self.boundary.position(sy + dy as isize, ny);
                let row = zi.zip(yi).map(|(a, b)| (a * ny + b) * nx);
                let weights = &self.kernel[end - kx..end];
                end -= kx;
                if let Some(base) = row.filter(|_| fits(sx, kx, nx)) {
                    let i = base + sx as usize;
                    for (&v, &w) in self.input[i..i + kx].iter().zip(weights.iter().rev()) {
                        sum.add(v.into(), w);
                    }
                } else {
                    for (dx, &w) in weights.iter().rev().enumerate() {
                        let xi = self.boundary.position(sx + dx as isize, nx);
                        let v = row
                            .zip(xi)
                            .map_or(self.fill, |(b, u)| self.input[b + u].into());
                        sum.add(v, w);
                    }
                }
            }
        }
        // Empty support would cause Astropy to warn even for a mask-only
        // sample. Decline the entire call so Astropy emits the original warning.
        if sum.weight == 0.0 {
            return None;
        }
        let v = sum.value / sum.weight;
        v.is_finite().then_some(v)
    }

    fn patch(&self) -> Option<(Vec<i64>, Vec<f64>)> {
        if !self.fill.is_nan() && self.fill.abs() > 1e30 {
            return None;
        }
        let mut total = 0.0;
        for &w in self.kernel {
            if !(0.0..=1e100).contains(&w) || (w > 0.0 && w < 1e-100) {
                return None;
            }
            total += w;
        }
        // Leave a margin around Astropy's normalization threshold.
        if total < 0.010001 {
            return None;
        }
        let limit = MAX_MISSING.min(MAX_WORK / self.kernel.len());
        let indices = T::gaps(self.input, limit)?;
        let mut values = Vec::with_capacity(indices.len());
        for &i in &indices {
            values.push(self.value(i as usize)?);
        }
        Some((indices, values))
    }
}

fn aligned<'a, T: Pixel>(a: &'a PyReadonlyArrayDyn<'_, T>) -> PyResult<&'a [T]> {
    if !a.is_c_contiguous() || a.data().align_offset(std::mem::align_of::<T>()) != 0 {
        return Err(PyValueError::new_err(
            "expected aligned, C-contiguous arrays",
        ));
    }
    Ok(a.as_slice()?)
}

type Patch<'py> = (Bound<'py, PyArray1<i64>>, Bound<'py, PyArray1<f64>>);

fn interpolate<'py, T: Pixel>(
    py: Python<'py>,
    array: PyReadonlyArrayDyn<'py, T>,
    kernel: PyReadonlyArrayDyn<'py, f64>,
    mode: &str,
    fill: f64,
) -> PyResult<Option<Patch<'py>>> {
    let input = aligned(&array)?;
    let weights = aligned(&kernel)?;
    let Some(size) = shape(array.shape(), MAX_PIXELS) else {
        return Ok(None);
    };
    let Some(width) = shape(kernel.shape(), MAX_KERNEL) else {
        return Ok(None);
    };
    if array.ndim() != kernel.ndim()
        || width.iter().any(|k| k % 2 == 0)
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    let boundary = match mode {
        "valid" if (0..3).all(|i| size[i] >= width[i]) => Boundary::Valid,
        "fill" => Boundary::Fill,
        "extend" => Boundary::Extend,
        "wrap" => Boundary::Wrap,
        _ => return Ok(None),
    };
    let stencil = Stencil {
        input,
        size,
        kernel: weights,
        width,
        boundary,
        fill,
    };
    Ok(stencil
        .patch()
        .map(|(i, v)| (i.into_pyarray(py), v.into_pyarray(py))))
}

#[pyfunction]
pub fn interpolate_f32<'py>(
    py: Python<'py>,
    array: PyReadonlyArrayDyn<'py, f32>,
    kernel: PyReadonlyArrayDyn<'py, f64>,
    mode: &str,
    fill: f64,
) -> PyResult<Option<Patch<'py>>> {
    interpolate(py, array, kernel, mode, fill)
}

#[pyfunction]
pub fn interpolate_f64<'py>(
    py: Python<'py>,
    array: PyReadonlyArrayDyn<'py, f64>,
    kernel: PyReadonlyArrayDyn<'py, f64>,
    mode: &str,
    fill: f64,
) -> PyResult<Option<Patch<'py>>> {
    interpolate(py, array, kernel, mode, fill)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn boundary_covers_multiple_periods() {
        for n in 1..=17usize {
            for i in -51..=51isize {
                let expected = ((i + 51 * n as isize) as usize) % n;
                assert_eq!(Boundary::Wrap.position(i, n), Some(expected));
                let edge = i.max(0).min(n as isize - 1);
                assert_eq!(Boundary::Extend.position(i, n), Some(edge as usize));
                let valid = (i == edge).then_some(i as usize);
                assert_eq!(Boundary::Fill.position(i, n), valid);
                assert_eq!(Boundary::Valid.position(i, n), valid);
            }
        }
    }

    #[test]
    fn checked_dimensions() {
        assert_eq!(shape(&[4, 5], 20), Some([1, 4, 5]));
        assert_eq!(shape(&[1, 5, 7], 34), None);
        assert_eq!(shape(&[0], 100), None);
        assert_eq!(shape(&[usize::MAX, 2], 1024), None);
        assert_eq!(shape(&[1, 1, 1, 1], 20), None);
    }

    #[test]
    fn distinct_nan_encodings_and_exact_count_limit() {
        let q = f64::from_bits(0xfff8_0000_0000_1234);
        let bad = f32::from_bits(0x7f80_0001);
        assert_eq!(f64::gaps(&[q, -0., q, 1.0], 2), Some(vec![0, 2]));
        assert_eq!(f64::gaps(&[q, q], 1), None);
        assert_eq!(f32::gaps(&[f32::NAN, bad], 2), None);
        assert_eq!(f32::gaps(&[f32::INFINITY], 2), None);
        let mut samples = [0.0; 131];
        for index in 0..samples.len() {
            samples[index] = q;
            assert_eq!(f64::gaps(&samples, 1), Some(vec![index as i64]));
            samples[index] = -1.0;
        }
    }

    #[test]
    fn missing_neighbors_do_not_feed_back() {
        let samples = [1.0, f64::NAN, f64::NAN, 7.0];
        let filter = Stencil {
            input: &samples,
            size: [1, 1, 4],
            kernel: &[1.0, 2., 4.],
            width: [1, 1, 3],
            boundary: Boundary::Fill,
            fill: 0.0,
        };
        assert_eq!(filter.patch(), Some((vec![1, 2], vec![1.0, 7.0])));
        let invalid = Stencil {
            kernel: &[0., 1., 1.],
            ..filter
        };
        assert!(invalid.patch().is_none());
    }
}
