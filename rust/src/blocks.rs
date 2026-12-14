//! C-order signal, image and cube blocks. All borrows stay under the GIL.
use crate::default_mean::pairwise;
use numpy::{Element, PyArray1, PyArrayMethods, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

type Shape = [usize; 3];
const LIMIT: usize = 1 << 28;

fn size(s: Shape) -> Option<usize> {
    let n = s.into_iter().try_fold(1usize, usize::checked_mul)?;
    (1..=LIMIT).contains(&n).then_some(n)
}

// Check alignment before creating either slice. In particular, reject
// overlapping buffers even if Python exposed them through distinct owners.
fn with_buffers<I: Element, O: Element>(
    input: &Bound<'_, PyAny>,
    output: &Bound<'_, PyAny>,
    lengths: (usize, usize),
    body: impl FnOnce(&[I], &mut [O]) -> bool,
) -> PyResult<bool> {
    let x = input.cast::<PyArray1<I>>()?;
    let y = output.cast::<PyArray1<O>>()?;
    let a = x.data() as usize;
    let b = y.data() as usize;
    if (x.len(), y.len()) != lengths
        || !x.is_c_contiguous()
        || !y.is_c_contiguous()
        || !x.dtype().is(numpy::dtype::<I>(x.py()))
        || !y.dtype().is(numpy::dtype::<O>(y.py()))
        || a % std::mem::align_of::<I>() != 0
        || b % std::mem::align_of::<O>() != 0
        || (a < b.saturating_add(y.len() * std::mem::size_of::<O>())
            && b < a.saturating_add(x.len() * std::mem::size_of::<I>()))
    {
        return Err(PyValueError::new_err("incompatible block buffers"));
    }
    let x = x.try_readonly()?;
    let mut y = y.try_readwrite()?;
    Ok(body(x.as_slice()?, y.as_slice_mut()?))
}

trait Pixel: Copy {
    type Acc: Copy + Default;
    fn add_row(sum: Self::Acc, row: &[Self]) -> Self::Acc;
    fn valid(sum: Self::Acc) -> bool;
}

macro_rules! int_pixel {
    ($($t:ty),*) => {$(
        impl Pixel for $t {
            type Acc = u64;
            #[inline(always)]
            fn add_row(sum: u64, row: &[Self]) -> u64 {
                row.iter().fold(sum, |s, &x| s.wrapping_add(x as u64))
            }
            fn valid(_: u64) -> bool { true }
        }
    )*};
}
int_pixel!(u8, i8, u16, i16, u32, i32, u64, i64);

macro_rules! float_pixel {
    ($t:ty) => {
        impl Pixel for $t {
            type Acc = Self;
            #[inline(always)]
            fn add_row(sum: Self, row: &[Self]) -> Self {
                // NumPy reduces each contiguous run before adding it to
                // the outer accumulator. Keep the same precision throughout.
                sum + match row {
                    [a] => *a,
                    [a, b] => *a + *b,
                    [a, b, c, d] => ((*a + *b) + *c) + *d,
                    _ => pairwise(row),
                }
            }
            fn valid(sum: Self) -> bool {
                sum.is_finite()
            }
        }
    };
}
float_pixel!(f32);
float_pixel!(f64);

fn sums<T: Pixel>(src: &[T], dst: &mut [T::Acc], shape: Shape, block: Shape) -> bool {
    let [depth, height, width] = shape;
    let [bz, by, bx] = block;
    let nx = width / bx;
    let ny = height / by;
    let plane = width * height;
    // Common detector binning. Each block has two separate short rows.
    if block == [1, 2, 2] && width > 2 {
        for (input, output) in src.chunks_exact(plane).zip(dst.chunks_exact_mut(nx * ny)) {
            for (pair, line) in input
                .chunks_exact(2 * width)
                .zip(output.chunks_exact_mut(nx))
            {
                let (top, bottom) = pair.split_at(width);
                for ((a, b), out) in top.chunks_exact(2).zip(bottom.chunks_exact(2)).zip(line) {
                    *out = T::add_row(T::add_row(T::Acc::default(), a), b);
                }
            }
        }
    } else {
        for z in 0..depth / bz {
            for y in 0..ny {
                let base = z * bz * plane + y * by * width;
                let line = (z * ny + y) * nx;
                for x in 0..nx {
                    let start = base + x * bx;
                    let mut sum = T::Acc::default();
                    for k in 0..bz {
                        for j in 0..by {
                            let index = start + k * plane + j * width;
                            sum = T::add_row(sum, &src[index..index + bx]);
                        }
                    }
                    dst[line + x] = sum;
                }
            }
        }
    }
    dst.iter().all(|&x| T::valid(x))
}

fn bad_shape() -> PyErr {
    PyValueError::new_err("invalid or excessive block dimensions")
}

#[pyfunction]
pub(crate) fn block_sum(
    input: &Bound<'_, PyAny>,
    output: &Bound<'_, PyAny>,
    shape: Shape,
    block: Shape,
) -> PyResult<bool> {
    let n = size(shape).ok_or_else(bad_shape)?;
    size(block).ok_or_else(bad_shape)?;
    let out = std::array::from_fn(|i| shape[i] / block[i]);
    let m = size(out).ok_or_else(bad_shape)?;
    macro_rules! dispatch {
        ($($t:ty),*) => {$(
            if input.is_instance_of::<PyArray1<$t>>() {
                return with_buffers::<$t, <$t as Pixel>::Acc>(input, output, (n,m), |x,y| sums(x,y,shape,block));
            }
        )*};
    }
    dispatch!(u16, i16, f32, f64, u8, i8, u32, i32, u64, i64);
    Err(PyValueError::new_err("unsupported image dtype"))
}

fn expand<const W: usize>(src: &[u8], dst: &mut [u8], shape: Shape, block: Shape) {
    let [_, height, width] = shape;
    let [bz, by, bx] = block;
    let line = width * W;
    let stride = line * bx;
    let slab = stride * height * by;
    for (source, target) in src
        .chunks_exact(height * line)
        .zip(dst.chunks_exact_mut(slab * bz))
    {
        for (row, rows) in source
            .chunks_exact(line)
            .zip(target.chunks_exact_mut(stride * by))
        {
            if bx == 1 {
                rows[..line].copy_from_slice(row);
            } else {
                for (pix, group) in row
                    .chunks_exact(W)
                    .zip(rows[..stride].chunks_exact_mut(bx * W))
                {
                    for item in group.chunks_exact_mut(W) {
                        item.copy_from_slice(pix);
                    }
                }
            }
            for j in 1..by {
                rows.copy_within(0..stride, j * stride);
            }
        }
        for k in 1..bz {
            target.copy_within(0..slab, k * slab);
        }
    }
}

#[pyfunction]
pub(crate) fn block_expand(
    input: &Bound<'_, PyAny>,
    output: &Bound<'_, PyAny>,
    shape: Shape,
    block: Shape,
    itemsize: usize,
) -> PyResult<bool> {
    let n = size(shape).ok_or_else(bad_shape)?;
    let copies = size(block).ok_or_else(bad_shape)?;
    let m = n
        .checked_mul(copies)
        .filter(|&m| m <= LIMIT)
        .ok_or_else(bad_shape)?;
    if !matches!(itemsize, 1 | 2 | 4 | 8 | 16)
        || m.checked_mul(itemsize)
            .filter(|&v| v <= isize::MAX as usize)
            .is_none()
    {
        return Err(bad_shape());
    }
    with_buffers::<u8, u8>(input, output, (n * itemsize, m * itemsize), |x, y| {
        match itemsize {
            1 => expand::<1>(x, y, shape, block),
            2 => expand::<2>(x, y, shape, block),
            4 => expand::<4>(x, y, shape, block),
            8 => expand::<8>(x, y, shape, block),
            _ => expand::<16>(x, y, shape, block),
        }
        true
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shape_limits() {
        assert_eq!(size([1, 1, LIMIT]), Some(LIMIT));
        assert_eq!(size([0, 4, 8]), None);
        assert_eq!(size([2, 1, LIMIT]), None);
        assert_eq!(size([usize::MAX, usize::MAX, 3]), None);
    }

    #[test]
    fn wrapping_integer_and_trim() {
        let mut out = [0u64; 2];
        assert!(sums(
            &[u64::MAX, 2, 1, 7, 11, 2, 4, 3, 6, 3],
            &mut out,
            [1, 2, 5],
            [1, 2, 2]
        ));
        assert_eq!(out, [7, 17]);
        assert!(sums(&[-3i8, 5, -8, -1], &mut out, [1, 1, 4], [1, 1, 2]));
        assert_eq!(out, [2, (-9i64) as u64]);
    }

    #[test]
    fn exhaustive_small_cubes() {
        for d in 1..=4 {
            for h in 1..=6 {
                for w in 1..=8 {
                    let shape = [d, h, w];
                    let pixels: Vec<u8> = (0..d * h * w).map(|i| i as u8).collect();
                    for bz in 1..=d {
                        for by in 1..=h {
                            for bx in 1..=w {
                                let b = [bz, by, bx];
                                let n = (d / bz) * (h / by) * (w / bx);
                                let mut reduced = vec![0; n];
                                let mut expected = vec![0; n];
                                assert!(sums(&pixels, &mut reduced, shape, b));
                                for (i, &v) in pixels.iter().enumerate() {
                                    let (z, y, x) =
                                        ((i / w / h) / bz, (i / w % h) / by, (i % w) / bx);
                                    if z < d / bz && y < h / by && x < w / bx {
                                        expected[(z * (h / by) + y) * (w / bx) + x] += v as u64;
                                    }
                                }
                                assert_eq!(reduced, expected);
                                let mut copies = vec![0; pixels.len() * bz * by * bx];
                                expand::<1>(&pixels, &mut copies, shape, b);
                                for (i, &v) in copies.iter().enumerate() {
                                    let line = i / (w * bx);
                                    let z = line / (h * by) / bz;
                                    let y = line % (h * by) / by;
                                    let x = i % (w * bx) / bx;
                                    assert_eq!(v, pixels[(z * h + y) * w + x]);
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn reject_nonfinite_results() {
        let mut out = [0f32; 1];
        assert!(!sums(&[f32::MAX; 2], &mut out, [1, 1, 2], [1, 1, 2]));
        assert!(!sums(&[f32::NAN], &mut out, [1, 1, 1], [1, 1, 1]));
    }
}
