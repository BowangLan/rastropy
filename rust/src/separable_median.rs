//! Astro-SCRAPPY's row-then-column rank filter. The outer border is
//! unfiltered. Each retained result selects one of the original pixel bits.
use numpy::{
    PyArray2, PyArrayDescrMethods, PyArrayMethods, PyReadonlyArray2, PyUntypedArrayMethods,
};
use pyo3::prelude::*;

#[inline(always)]
fn lo(a: f32, b: f32) -> f32 {
    if a < b {
        a
    } else {
        b
    }
}
#[inline(always)]
fn hi(a: f32, b: f32) -> f32 {
    if a > b {
        a
    } else {
        b
    }
}

#[inline(always)]
fn middle(a: f32, b: f32, c: f32) -> f32 {
    hi(lo(a, b), lo(hi(a, b), c))
}

#[inline(always)]
fn triple(a: f32, b: f32, c: f32) -> (f32, f32, f32) {
    (lo(lo(a, b), c), middle(a, b, c), hi(hi(a, b), c))
}

#[inline(always)]
fn five(a: f32, b: f32, c: f32, d: f32, e: f32) -> f32 {
    // Discard the smallest and largest of the first four.
    middle(hi(lo(a, b), lo(c, d)), lo(hi(a, b), hi(c, d)), e)
}

#[inline(always)]
fn rank<const N: usize>(v: [f32; N]) -> f32 {
    if N == 3 {
        return middle(v[0], v[1], v[2]);
    }
    if N == 5 {
        return five(v[0], v[1], v[2], v[3], v[4]);
    }
    let a = triple(v[0], v[1], v[2]);
    let b = triple(v[3], v[4], v[5]);
    let lower = hi(a.0, b.0);
    let upper = lo(a.2, b.2);
    if N == 7 {
        // Similarly discard the extrema of the first six.
        return five(lower, upper, a.1, b.1, v[6]);
    }
    let c = triple(v[6], v[7], v[8]);
    // The rank-five value survives among these three candidates.
    middle(hi(lower, c.0), middle(a.1, b.1, c.1), lo(upper, c.2))
}

#[inline(always)]
fn pass<const N: usize>(windows: [&[f32]; N], dest: &mut [f32]) {
    let spans = windows.map(|part| &part[..dest.len()]);
    for (i, pixel) in dest.iter_mut().enumerate() {
        *pixel = rank::<N>(std::array::from_fn(|j| spans[j][i]));
    }
}

#[inline(always)]
fn filter<const N: usize>(image: &[f32], out: &mut [f32], w: usize) {
    let r = N / 2;
    let stride = w - 2 * r;
    // Keep only complete horizontal windows. Vertical ranks are invariant
    // under rotation of the N rows, so no ring reordering is necessary.
    let mut ring = vec![0.0; N * stride];
    let edge = r * w;
    out[..edge].copy_from_slice(&image[..edge]);
    out[image.len() - edge..].copy_from_slice(&image[image.len() - edge..]);
    for (y, row) in image.chunks_exact(w).enumerate() {
        let start = (y % N) * stride;
        pass::<N>(
            std::array::from_fn(|k| &row[k..]),
            &mut ring[start..start + stride],
        );
        if y >= 2 * r {
            let p = (y - r) * w;
            let dst = &mut out[p..p + w];
            dst[..r].copy_from_slice(&image[p..p + r]);
            dst[w - r..].copy_from_slice(&image[p + w - r..p + w]);
            pass::<N>(
                std::array::from_fn(|k| &ring[k * stride..]),
                &mut dst[r..w - r],
            );
        }
    }
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2")]
unsafe fn vectorized<const N: usize>(image: &[f32], out: &mut [f32], w: usize) {
    filter::<N>(image, out, w);
}

pub(crate) fn run<const N: usize>(image: &[f32], out: &mut [f32], w: usize) {
    #[cfg(target_arch = "x86_64")]
    if is_x86_feature_detected!("avx2") {
        // SAFETY: the CPU and OS support the enabled vector instructions.
        return unsafe { vectorized::<N>(image, out, w) };
    }
    filter::<N>(image, out, w);
}

fn supported(data: &[f32]) -> bool {
    // Avoid floating operations on unexpected values. Exclude negative zero
    // so any two equal pixels also have identical representations.
    data.iter().fold(0u32, |reject, pixel| {
        let bits = pixel.to_bits();
        let exp = (bits >> 23) & 255;
        reject | u32::from((exp == 255) | ((exp == 0) & (bits != 0)))
    }) == 0
}

#[pyfunction]
pub fn separable_median<'py>(
    py: Python<'py>,
    image: PyReadonlyArray2<'py, f32>,
    side: usize,
) -> PyResult<Option<Bound<'py, PyArray2<f32>>>> {
    let (h, w) = (image.shape()[0], image.shape()[1]);
    if !matches!(side, 3 | 5 | 7 | 9)
        || h < side
        || w < side
        || w > 65536
        || h > 16_777_216 / w
        || !image.is_c_contiguous()
        || image.data().align_offset(std::mem::align_of::<f32>()) != 0
        || image.dtype().is_native_byteorder() != Some(true)
    {
        return Ok(None);
    }
    let src = image.as_slice()?;
    if !supported(src) {
        return Ok(None);
    }
    let result = PyArray2::<f32>::zeros(py, [h, w], false);
    {
        let mut output = result.readwrite();
        let dst = output.as_slice_mut()?;
        match side {
            3 => run::<3>(src, dst, w),
            5 => run::<5>(src, dst, w),
            7 => run::<7>(src, dst, w),
            9 => run::<9>(src, dst, w),
            _ => unreachable!(),
        }
    }
    Ok(Some(result))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn check_rank<const N: usize>() {
        for mask in 0..(1u32 << N) {
            let values = std::array::from_fn(|i| ((mask >> i) & 1) as f32);
            let expected = u8::from(mask.count_ones() as usize > N / 2) as f32;
            assert_eq!(rank::<N>(values), expected);
        }
    }

    #[test]
    fn zero_one_principle() {
        check_rank::<3>();
        check_rank::<5>();
        check_rank::<7>();
        check_rank::<9>();
    }

    fn compare<const N: usize>() {
        let r = N / 2;
        for h in [N, N + 1, 4 * N + 1] {
            for w in [N, N + 1, 31, 32, 33, 73, 232] {
                let v: Vec<_> = (0..w * h)
                    .map(|i| ((i * i + (i % 17) * 53) % 89) as f32 - 44.0)
                    .collect();
                let mut expected = v.clone();
                for y in r..h - r {
                    for x in r..w - r {
                        let mut rows = [0.0; N];
                        for (j, val) in rows.iter_mut().enumerate() {
                            let p = (y + j - r) * w + x - r;
                            let mut strip = v[p..p + N].to_vec();
                            strip.sort_by(f32::total_cmp);
                            *val = strip[r];
                        }
                        rows.sort_by(f32::total_cmp);
                        expected[y * w + x] = rows[r];
                    }
                }
                let mut out = vec![f32::NAN; w * h];
                filter::<N>(&v, &mut out, w);
                assert_eq!(out, expected);
                out.fill(f32::NAN);
                run::<N>(&v, &mut out, w);
                assert_eq!(out, expected);
            }
        }
    }

    #[test]
    fn ring_wrap_border_and_tail() {
        compare::<3>();
        compare::<5>();
        compare::<7>();
        compare::<9>();
    }

    #[test]
    fn bit_classification() {
        assert!(supported(&[
            0.,
            f32::MIN,
            f32::MAX,
            f32::MIN_POSITIVE,
            -f32::MIN_POSITIVE
        ]));
        for b in [
            1, 0x007fffff, 0x80000000, 0x80000001, 0x7f800000, 0xff800000, 0x7f800001, 0xffc00000,
        ] {
            assert!(!supported(&[1., f32::from_bits(b), 2.]));
        }
    }
}
