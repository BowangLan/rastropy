//! Day arithmetic for Time and TimeDelta. Keep both words until the final
//! nearest-even adjustment and preserve the product and quotient residuals.
use super::{arrays, checked, finish_day, finite_part, sum, Pair, MAX};
use crate::short_stack_mad::short_stack_fp_supported;
use numpy::{ndarray::Zip, PyArrayMethods, PyReadonlyArrayDyn, PyUntypedArrayMethods};
use pyo3::prelude::*;

#[inline]
fn split(a: f64) -> (f64, f64) {
    let c = 134_217_729.0 * a;
    let hi = c - (c - a);
    (hi, a - hi)
}

// Dekker product in Astropy's evaluation order. In particular, the scale
// need not be an integer with a zero low word.
#[inline]
fn product(a: f64, b: f64) -> (f64, f64) {
    let p = a * b;
    let (ah, al) = split(a);
    let (bh, bl) = split(b);
    let residue = ((p - ah * bh) - al * bh) - ah * bl;
    (p, al * bl - residue)
}

#[derive(Clone, Copy)]
enum Op {
    Add,
    Multiply,
    Divide,
}

impl Op {
    fn parse(code: u8) -> Option<Self> {
        match code {
            0 => Some(Self::Add),
            1 => Some(Self::Multiply),
            2 => Some(Self::Divide),
            _ => None,
        }
    }

    #[inline]
    fn apply(self, a: f64, b: f64, scale: f64) -> Option<(f64, f64)> {
        if !finite_part(a) || !finite_part(b) {
            return None;
        }
        let (s, e) = sum(a, b);
        if matches!(self, Self::Add) {
            return Some(finish_day(s, e));
        }
        let mag = scale.to_bits() & 0x7fff_ffff_ffff_ffff;
        if !((983_u64 << 52)..(1063_u64 << 52)).contains(&mag)
            && !(mag == 0 && matches!(self, Self::Multiply))
        {
            return None;
        }
        let (v, tail) = if matches!(self, Self::Multiply) {
            let (p, low) = product(s, scale);
            sum(p, low + e * scale)
        } else {
            let quotient = s / scale;
            let (p, low) = product(quotient, scale);
            let (r, f) = sum(s, -p);
            sum(quotient, (r + ((f + e) - low)) / scale)
        };
        if v.abs() >= (1_u64 << 44) as f64 {
            return None;
        }
        Some(finish_day(v, tail))
    }
}

#[pyfunction]
pub fn day_scalar(a: f64, b: f64, scale: f64, code: u8) -> Option<(f64, f64)> {
    if !short_stack_fp_supported() {
        return None;
    }
    Op::parse(code)?.apply(a, b, scale)
}

// NumPy aligns dimensions on the right. Reject unbounded expansions before
// allocating the two output buffers, even if all three inputs are small.
fn dimensions(inputs: [&[usize]; 3]) -> Option<Vec<usize>> {
    let n = inputs.iter().map(|s| s.len()).max()?;
    if !(1..=6).contains(&n) {
        return None;
    }
    let mut shape = vec![1; n];
    for input in inputs {
        for (&len, out) in input.iter().rev().zip(shape.iter_mut().rev()) {
            if len == 0 || (len != 1 && *out != 1 && len != *out) {
                return None;
            }
            *out = len.max(*out);
        }
    }
    let size = shape
        .iter()
        .try_fold(1usize, |n, &len| n.checked_mul(len))?;
    (size <= MAX).then_some(shape)
}

#[pyfunction]
pub fn day_scaled<'py>(
    py: Python<'py>,
    a: PyReadonlyArrayDyn<'py, f64>,
    b: PyReadonlyArrayDyn<'py, f64>,
    scale: PyReadonlyArrayDyn<'py, f64>,
    code: u8,
) -> Option<Pair<'py>> {
    if !short_stack_fp_supported() || !checked(&a) || !checked(&b) || !checked(&scale) {
        return None;
    }
    let op = Op::parse(code)?;
    let shape = dimensions([a.shape(), b.shape(), scale.shape()])?;
    let out = arrays(py, &shape);
    let mut valid = true;
    {
        let (mut d, mut f) = (out.0.readwrite(), out.1.readwrite());
        let n = d.len();
        if [a.len(), b.len(), scale.len()]
            .iter()
            .all(|&len| len == n || len == 1)
        {
            // Matching shapes (including leading singleton axes) or scalars.
            // No repeated allocation, expansion or multidimensional indexing.
            let (a, b, c) = (
                a.as_slice().ok()?,
                b.as_slice().ok()?,
                scale.as_slice().ok()?,
            );
            let strides = [a, b, c].map(|s| usize::from(s.len() != 1));
            let (days, fracs) = (d.as_slice_mut().ok()?, f.as_slice_mut().ok()?);
            for (i, (day, frac)) in days.iter_mut().zip(fracs).enumerate() {
                (*day, *frac) =
                    op.apply(a[i * strides[0]], b[i * strides[1]], c[i * strides[2]])?;
            }
        } else {
            Zip::from(d.as_array_mut())
                .and(f.as_array_mut())
                .and_broadcast(a.as_array())
                .and_broadcast(b.as_array())
                .and_broadcast(scale.as_array())
                .for_each(|day, fraction, &x, &y, &z| {
                    if let Some((first, second)) = op.apply(x, y, z) {
                        *day = first;
                        *fraction = second;
                    } else {
                        valid = false;
                    }
                });
        }
    }
    valid.then_some(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn arithmetic_guards() {
        assert!(Op::parse(3).is_none());
        for bad in [0.0, -0.0, f64::INFINITY, f64::NAN, 1e-30, 1e30] {
            assert!(Op::Divide.apply(1., 0., bad).is_none());
        }
        assert!(Op::Multiply.apply(1., 0., 0.).is_some());
        assert!(Op::Multiply.apply(1e12, 0., 1e10).is_none());
        assert!(Op::Add.apply(f64::NAN, 0., 1.).is_none());
        assert!(Op::Divide.apply(0., f64::INFINITY, 1.).is_none());
    }

    #[test]
    fn broadcast_limits() {
        assert_eq!(dimensions([&[4, 1], &[], &[5]]), Some(vec![4, 5]));
        assert_eq!(dimensions([&[], &[1], &[MAX]]), Some(vec![MAX]));
        for bad in [&[0][..], &[MAX + 1], &[usize::MAX, 2], &[1; 7]] {
            assert_eq!(dimensions([&[], &[], bad]), None);
        }
        assert_eq!(dimensions([&[4], &[5], &[]]), None);
        assert_eq!(dimensions([&[8193, 1], &[], &[8192]]), None);
    }

    #[test]
    fn corrected_half_days() {
        // Astropy rounds 0.5 + 2*2^-55 back to 0.5 at this boundary.
        assert_eq!(Op::Divide.apply(1., 2_f64.powi(-54), 2.), Some((0., 0.5)));
        let e = 2_f64.powi(-53);
        for (v, expected) in [(0., 0.), (e, 1.), (-e, 0.)] {
            assert_eq!(Op::Multiply.apply(0.25, v, 2.).unwrap().0, expected);
            assert_eq!(Op::Divide.apply(1., v, 2.).unwrap().0, expected);
        }
        for a in [-86400., -0., 0., 0.1, 43200., 43201., 500_000_000.123_4] {
            for b in [-e, 0., e] {
                let (x, y) = Op::Divide.apply(a, b, 86400.).unwrap();
                let (p, q) = super::super::split_day::<86400>(a, b);
                assert_eq!((x.to_bits(), y.to_bits()), (p.to_bits(), q.to_bits()));
            }
        }
    }
}
