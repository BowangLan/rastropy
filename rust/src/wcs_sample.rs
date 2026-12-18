//! Reproject's one-chunk 2D nearest and linear sampling. Python validates the
//! public signature. Rust only reads borrowed planes and produces a private Vec.
use numpy::{PyArray1, PyArray2, PyArrayMethods, PyUntypedArrayMethods};
use pyo3::prelude::*;

const LIMIT: usize = 1 << 24;

#[inline]
fn clip(x: f64, len: usize) -> Option<f64> {
    // At exactly len - 0.5 Reproject leaves the point alone and SciPy
    // returns the constant value. The lower half-pixel is inclusive.
    if x >= -0.5 && x < len as f64 - 0.5 {
        Some(x.clamp(0.0, (len - 1) as f64))
    } else {
        None
    }
}

#[inline]
fn axis(p: f64, n: usize) -> (usize, usize, f64, f64) {
    let i = p as usize;
    // Even with a zero second weight, the reflected sample can be a NaN.
    let j = if i == n - 1 { n - 2 } else { i + 1 };
    let a = 1.0 - (p - i as f64);
    (i, j, a, 1.0 - a)
}

fn sample<const INTERLEAVED: bool>(
    shape: [usize; 2],
    coords: &[f64],
    linear: bool,
    round: bool,
    at: impl Fn(usize) -> f64,
) -> Vec<f64> {
    let [h, w] = shape;
    let n = coords.len() / 2;
    let mut dst = Vec::with_capacity(n);
    for k in 0..n {
        // Reproject stacks y then x. The retained Astropy mapping stores xy pairs.
        let (y, x) = if INTERLEAVED {
            (coords[2 * k + 1], coords[2 * k])
        } else {
            (coords[k], coords[n + k])
        };
        let (Some(y), Some(x)) = (clip(y, h), clip(x, w)) else {
            dst.push(f64::NAN);
            continue;
        };
        let v = if linear {
            let (a, b, u, v) = axis(y, h);
            let (c, d, s, t) = axis(x, w);
            // Same coefficient order as SciPy. Never fuse a multiply and add.
            let mut sum = 0.0;
            sum += at(a * w + c) * u * s;
            sum += at(a * w + d) * u * t;
            sum += at(b * w + c) * v * s;
            sum += at(b * w + d) * v * t;
            sum
        } else {
            // SciPy accumulates even the single nearest coefficient from
            // positive zero. Copying the pixel would preserve a negative zero.
            0.0 + at((y + 0.5) as usize * w + (x + 0.5) as usize)
        };
        // The FITS chunk path passes no output to SciPy. For >f4 its
        // intermediate image is binary32 even if the target is binary64.
        dst.push(if round { v as f32 as f64 } else { v });
    }
    dst
}

fn compute<const SIZE: usize, const INTERLEAVED: bool>(
    image: &[u8],
    shape: [usize; 2],
    coords: &[f64],
    linear: bool,
    swapped: bool,
    read: impl Fn([u8; SIZE]) -> f64,
) -> Option<Vec<f64>> {
    let mut nan = None;
    for bytes in image.chunks_exact(SIZE) {
        let value = read(bytes.try_into().ok()?);
        if value.abs() <= 1e100 {
            continue;
        }
        // Only one quiet payload may occur anywhere in the image. Reject
        // infinities and mixed payloads, including different NaN signs.
        if !value.is_nan()
            || (value.to_bits() & (1 << 51)) == 0
            || nan.get_or_insert(value.to_bits()) != &value.to_bits()
        {
            return None;
        }
        // Widening a signaling f32 NaN quiets it. Test the original bits.
        if SIZE == 4 && bytes[if swapped { 1 } else { 2 }] & 0x40 == 0 {
            return None;
        }
    }
    let at = |i: usize| {
        let mut bytes = [0; SIZE];
        bytes.copy_from_slice(&image[i * SIZE..(i + 1) * SIZE]);
        read(bytes)
    };
    Some(sample::<INTERLEAVED>(
        shape,
        coords,
        linear,
        swapped && SIZE == 4,
        at,
    ))
}

#[pyfunction]
pub(crate) fn reproject_sample<'py>(
    py: Python<'py>,
    image: &Bound<'py, PyArray2<u8>>,
    coords: &Bound<'py, PyArray2<f64>>,
    single: bool,
    swapped: bool,
    linear: bool,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    if !coords.is_c_contiguous()
        || coords.data().align_offset(8) != 0
        || coords.shape()[0] != 2
        || !(1..=LIMIT).contains(&coords.shape()[1])
    {
        return Ok(None);
    }
    let plane = coords.try_readonly()?;
    let xy = plane.as_slice()?;
    // Avoid changing warning behavior on invalid coordinate comparisons.
    if xy.iter().any(|x| !x.is_finite()) {
        return Ok(None);
    }
    render::<false>(py, image, xy, single, swapped, linear)
}

// Both callers guarantee complete pairs of finite coordinates. Cache insertion
// checks every mapping before it is copied into Rust-owned immutable storage.
pub(crate) fn render<'py, const INTERLEAVED: bool>(
    py: Python<'py>,
    image: &Bound<'py, PyArray2<u8>>,
    xy: &[f64],
    single: bool,
    swapped: bool,
    linear: bool,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    let h = image.shape()[0];
    let size = if single { 4 } else { 8 };
    let w = image.shape()[1] / size;
    if !crate::short_stack_mad::short_stack_fp_supported()
        || !image.is_c_contiguous()
        || image.shape()[1] % size != 0
        || !(2..=LIMIT).contains(&h)
        || !(2..=LIMIT / h).contains(&w)
        || !(2..=2 * LIMIT).contains(&xy.len())
        || xy.len() % 2 != 0
    {
        return Ok(None);
    }
    let raw = image.try_readonly()?;
    let data = raw.as_slice()?;
    let result = if single {
        compute::<4, INTERLEAVED>(data, [h, w], xy, linear, swapped, |b| {
            if swapped {
                f32::from_be_bytes(b) as f64
            } else {
                f32::from_le_bytes(b) as f64
            }
        })
    } else {
        compute::<8, INTERLEAVED>(data, [h, w], xy, linear, swapped, |b| {
            if swapped {
                f64::from_be_bytes(b)
            } else {
                f64::from_le_bytes(b)
            }
        })
    };
    Ok(result.map(|values| PyArray1::from_vec(py, values)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn half_open_edges() {
        for len in [2, 3, 512, LIMIT / 2] {
            let limit = len as f64 - 0.5;
            assert_eq!(clip(-0.5, len), Some(0.0));
            assert_eq!(clip(f64::from_bits((-0.5_f64).to_bits() + 1), len), None);
            assert_eq!(clip(limit, len), None);
            assert_eq!(
                clip(f64::from_bits(limit.to_bits() - 1), len),
                Some(limit - 0.5)
            );
            assert_eq!(axis(limit - 0.5, len), (len - 1, len - 2, 1.0, 0.0));
        }
    }

    #[test]
    fn reflection_and_zero_weights() {
        let a = [f64::NAN, 2.0, 3.0, 4.0];
        let x = [1.0, 1.0];
        assert!(sample::<false>([2, 2], &x, true, false, |i| a[i])[0].is_nan());
        assert_eq!(sample::<false>([2, 2], &x, false, false, |i| a[i])[0], 4.0);
    }

    #[test]
    fn nearest_starts_at_positive_zero() {
        let value = sample::<false>([2, 2], &[0.0, 0.0], false, false, |_| -0.0);
        assert_eq!(value[0].to_bits(), 0);
    }

    #[test]
    fn rounded_intermediate() {
        let a = [1.0, 2.0, 3.0, 4.0];
        let x = [0.5, 0.125 + 2.0_f64.powi(-29)];
        assert_eq!(sample::<false>([2, 2], &x, true, true, |i| a[i])[0], 2.125);
        assert_eq!(
            sample::<false>([2, 2], &x, true, false, |i| a[i])[0],
            2.125 + 2.0_f64.powi(-29)
        );
    }
}
