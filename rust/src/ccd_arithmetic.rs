//! Elementwise CCD arithmetic and independent errors. NumPy supplies the
//! actual scalar square and fourth powers used in the reference operations.
use crate::uncertainty::{admissible, check_range};
use numpy::{
    PyArray2, PyArrayDescrMethods, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods,
};
use pyo3::prelude::*;

const ADD: u8 = 0;
const SUB: u8 = 1;
const MUL: u8 = 2;
const DIV: u8 = 3;

struct Planes<'a> {
    a: &'a [f64],
    b: &'a [f64],
    sa: &'a [f64],
    sb: &'a [f64],
    fourth: &'a [f64],
    scalar_square: f64,
}

impl Planes<'_> {
    fn valid(&self, op: u8) -> bool {
        let n = self.a.len();
        let scalar = self.b.len() == 1;
        let divided = op == DIV && !(self.sa.is_empty() && self.sb.is_empty());
        (scalar || self.b.len() == n)
            && (self.sa.is_empty() || self.sa.len() == n)
            && (self.sb.is_empty() || (!scalar && self.sb.len() == n))
            && self.fourth.len() == if divided { self.b.len() } else { 0 }
            && admissible::<false>(self.a, 100)
            && if op == DIV {
                admissible::<true>(self.b, 100)
            } else {
                admissible::<false>(self.b, 100)
            }
            && check_range::<false, true>(self.sa, 100)
            && check_range::<false, true>(self.sb, 100)
            && admissible::<true>(self.fourth, 401)
            && self.fourth.iter().all(|v| !v.is_sign_negative())
            && admissible::<false>(&[self.scalar_square], 201)
            && !self.scalar_square.is_sign_negative()
    }

    // Resolve operation, broadcast and uncertainty presence before the
    // inner loop. No reassociation, reciprocal or fused multiply-add.
    fn apply<const OP: u8, const SCALAR: bool, const LEFT: bool, const RIGHT: bool>(
        &self,
        data: &mut [f64],
        sigma: &mut [f64],
    ) {
        let n = data.len();
        let a = &self.a[..n];
        let b = if SCALAR { &self.b[..1] } else { &self.b[..n] };
        if LEFT {
            assert_eq!(self.sa.len(), n);
        }
        if RIGHT {
            assert_eq!(self.sb.len(), n);
        }
        if LEFT || RIGHT {
            assert_eq!(sigma.len(), n);
            if OP == DIV {
                assert_eq!(self.fourth.len(), b.len());
            }
        }
        for i in 0..n {
            let j = if SCALAR { 0 } else { i };
            let (x, y) = (a[i], b[j]);
            data[i] = match OP {
                ADD => x + y,
                SUB => x - y,
                MUL => x * y,
                _ => x / y,
            };
            if LEFT || RIGHT {
                let mut left = 0.;
                let mut right = 0.;
                if LEFT {
                    let s = self.sa[i];
                    let weight = if OP <= SUB {
                        1.
                    } else if SCALAR {
                        self.scalar_square
                    } else {
                        y * y
                    };
                    left = weight * (s * s);
                }
                if RIGHT {
                    let t = self.sb[i];
                    let weight = if OP <= SUB { 1. } else { x * x };
                    right = weight * (t * t);
                }
                let sum = left + right;
                let variance = if OP == DIV { sum / self.fourth[j] } else { sum };
                sigma[i] = variance.sqrt();
            }
        }
    }

    fn select<const OP: u8>(&self, data: &mut [f64], sigma: &mut [f64]) {
        match (self.b.len() == 1, !self.sa.is_empty(), !self.sb.is_empty()) {
            (true, true, false) => self.apply::<OP, true, true, false>(data, sigma),
            (true, false, false) => self.apply::<OP, true, false, false>(data, sigma),
            (false, true, true) => self.apply::<OP, false, true, true>(data, sigma),
            (false, true, false) => self.apply::<OP, false, true, false>(data, sigma),
            (false, false, true) => self.apply::<OP, false, false, true>(data, sigma),
            (false, false, false) => self.apply::<OP, false, false, false>(data, sigma),
            _ => unreachable!("validated scalar operand without uncertainty"),
        }
    }
}

type Output<'py> = (Bound<'py, PyArray2<f64>>, Option<Bound<'py, PyArray2<f64>>>);

#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn ccd_arithmetic<'py>(
    py: Python<'py>,
    pixels: PyReadonlyArray1<'py, f64>,
    operand: PyReadonlyArray1<'py, f64>,
    left: PyReadonlyArray1<'py, f64>,
    right: PyReadonlyArray1<'py, f64>,
    fourth: PyReadonlyArray1<'py, f64>,
    shape: [usize; 2],
    op: u8,
    scalar_square: f64,
) -> PyResult<Option<Output<'py>>> {
    let n = pixels.len();
    if op > DIV
        || !(2..=16_777_216).contains(&n)
        || shape[0].checked_mul(shape[1]) != Some(n)
        || !crate::short_stack_mad::short_stack_fp_supported()
        || [&pixels, &operand, &left, &right, &fourth].iter().any(|a| {
            a.len() > n
                || !a.is_c_contiguous()
                || a.dtype().is_native_byteorder() != Some(true)
                || a.data().align_offset(std::mem::align_of::<f64>()) != 0
        })
    {
        return Ok(None);
    }
    let input = Planes {
        a: pixels.as_slice()?,
        b: operand.as_slice()?,
        sa: left.as_slice()?,
        sb: right.as_slice()?,
        fourth: fourth.as_slice()?,
        scalar_square,
    };
    if !input.valid(op) {
        return Ok(None);
    }
    let data = PyArray2::zeros(py, shape, false);
    let errors = (!left.is_empty() || !right.is_empty()).then(|| PyArray2::zeros(py, shape, false));
    {
        let mut dst = data.readwrite();
        let mut err = errors.as_ref().map(|p| p.readwrite());
        let out = dst.as_slice_mut()?;
        let sigma = match &mut err {
            Some(v) => v.as_slice_mut()?,
            None => &mut [],
        };
        match op {
            ADD => input.select::<ADD>(out, sigma),
            SUB => input.select::<SUB>(out, sigma),
            MUL => input.select::<MUL>(out, sigma),
            _ => input.select::<DIV>(out, sigma),
        }
    }
    Ok(Some((data, errors)))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn preserves_order_and_scalar_power() {
        let a = [3., 4.];
        let b = [2., -3.];
        let mut d = [0.; 2];
        let mut e = [0.; 2];
        let mut p = Planes {
            a: &a,
            b: &b,
            sa: &b,
            sb: &a,
            fourth: &[16., 81.],
            scalar_square: 0.,
        };
        assert!(p.valid(DIV));
        p.select::<DIV>(&mut d, &mut e);
        assert_eq!(d, [1.5, -4. / 3.]);
        assert_eq!(e, [(97f64 / 16.).sqrt(), (337f64 / 81.).sqrt()]);
        p.sb = &[];
        p.b = &b[..1];
        p.fourth = &[16.];
        p.scalar_square = 4.;
        p.select::<DIV>(&mut d, &mut e);
        assert_eq!(d, [1.5, 2.]);
        assert_eq!(e, [1., 1.5]);
        p.sb = &a;
        assert!(!p.valid(DIV));
    }

    #[test]
    fn invalid_shapes_and_exceptional_values() {
        let a = [1., 2.];
        let mut p = Planes {
            a: &a,
            b: &a,
            sa: &[],
            sb: &[],
            fourth: &[],
            scalar_square: 0.,
        };
        assert!(p.valid(DIV));
        p.sa = &a;
        assert!(!p.valid(DIV));
        p.fourth = &[1., 16.];
        assert!(p.valid(DIV));
        p.b = &[1., -0.];
        assert!(!p.valid(DIV));
        p.b = &a;
        p.fourth = &[-1., 16.];
        assert!(!p.valid(DIV));
        p.fourth = &[];
        p.sa = &[f64::NAN, 1.];
        assert!(p.valid(MUL));
        let signaling = [f64::from_bits(0x7ff0000000000001), 1.];
        p.sa = &signaling;
        assert!(!p.valid(MUL));
    }
}
