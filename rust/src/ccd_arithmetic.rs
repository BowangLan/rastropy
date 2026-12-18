//! Elementwise CCD arithmetic and independent errors. NumPy supplies the
//! actual scalar square and fourth powers used in the reference operations.
use crate::uncertainty::{admissible, check_range};
use numpy::{
    PyArray2, PyArrayDescrMethods, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods,
};
use pyo3::prelude::*;
use std::mem::MaybeUninit;

type Slot = MaybeUninit<f64>;
// Seven planes at most, including both outputs. Even a dense division
// can validate a complete tile and use it while the inputs are in L1.
const TILE: usize = 384;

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
    fn layout(&self, op: u8) -> bool {
        let n = self.a.len();
        let scalar = self.b.len() == 1;
        let divided = op == DIV && !(self.sa.is_empty() && self.sb.is_empty());
        (scalar || self.b.len() == n)
            && (self.sa.is_empty() || self.sa.len() == n)
            && (self.sb.is_empty() || (!scalar && self.sb.len() == n))
            && self.fourth.len() == if divided { self.b.len() } else { 0 }
            && admissible::<false>(&[self.scalar_square], 201)
            && !self.scalar_square.is_sign_negative()
    }

    #[inline(always)]
    fn valid_values(&self, op: u8) -> bool {
        admissible::<false>(self.a, 100)
            && if op == DIV {
                admissible::<true>(self.b, 100)
            } else {
                admissible::<false>(self.b, 100)
            }
            && check_range::<false, true>(self.sa, 100)
            && check_range::<false, true>(self.sb, 100)
            && admissible::<true>(self.fourth, 401)
            && self.fourth.iter().all(|v| !v.is_sign_negative())
    }

    #[cfg(test)]
    fn valid(&self, op: u8) -> bool {
        self.layout(op) && self.valid_values(op)
    }

    fn tile(&self, start: usize, end: usize) -> Self {
        fn part(a: &[f64], start: usize, end: usize) -> &[f64] {
            if a.len() <= 1 {
                a
            } else {
                &a[start..end]
            }
        }
        Self {
            a: &self.a[start..end],
            b: part(self.b, start, end),
            sa: part(self.sa, start, end),
            sb: part(self.sb, start, end),
            fourth: part(self.fourth, start, end),
            scalar_square: self.scalar_square,
        }
    }

    // Resolve operation, broadcast and uncertainty presence before the
    // inner loop. No reassociation, reciprocal or fused multiply-add.
    #[inline(always)]
    fn apply<const OP: u8, const SCALAR: bool, const LEFT: bool, const RIGHT: bool>(
        &self,
        data: &mut [Slot],
        sigma: &mut [Slot],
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
            data[i].write(match OP {
                ADD => x + y,
                SUB => x - y,
                MUL => x * y,
                _ => x / y,
            });
            if OP <= SUB && LEFT != RIGHT {
                // Single independent error: sqrt(round(s*s) + 0) = |s|.
                // The only admitted missing error has a positive sign.
                sigma[i].write(if LEFT { self.sa[i] } else { self.sb[i] }.abs());
                continue;
            }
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
                sigma[i].write(variance.sqrt());
            }
        }
    }

    #[inline(always)]
    fn select<const OP: u8>(&self, scalar: bool, data: &mut [Slot], sigma: &mut [Slot]) {
        match (scalar, !self.sa.is_empty(), !self.sb.is_empty()) {
            (true, true, false) => self.apply::<OP, true, true, false>(data, sigma),
            (true, false, false) => self.apply::<OP, true, false, false>(data, sigma),
            (false, true, true) => self.apply::<OP, false, true, true>(data, sigma),
            (false, true, false) => self.apply::<OP, false, true, false>(data, sigma),
            (false, false, true) => self.apply::<OP, false, false, true>(data, sigma),
            (false, false, false) => self.apply::<OP, false, false, false>(data, sigma),
            _ => unreachable!("validated scalar operand without uncertainty"),
        }
    }

    // A rejected tile is never evaluated. Earlier outputs are private
    // scratch until the final tile succeeds, so failure cannot leak a prefix.
    #[inline(always)]
    fn process(&self, op: u8, data: &mut [Slot], sigma: &mut [Slot]) -> bool {
        // A dense final tile may have one value. Determine broadcasting only once.
        let scalar = self.b.len() == 1;
        for (i, out) in data.chunks_mut(TILE).enumerate() {
            let start = i * TILE;
            let end = start + out.len();
            let block = self.tile(start, end);
            if !block.valid_values(op) {
                return false;
            }
            let err = if sigma.is_empty() {
                &mut [][..]
            } else {
                &mut sigma[start..end]
            };
            match op {
                ADD => block.select::<ADD>(scalar, out, err),
                SUB => block.select::<SUB>(scalar, out, err),
                MUL => block.select::<MUL>(scalar, out, err),
                _ => block.select::<DIV>(scalar, out, err),
            }
        }
        true
    }

    #[cfg(target_arch = "x86_64")]
    #[target_feature(enable = "avx2")]
    unsafe fn vectorized(&self, op: u8, data: &mut [Slot], sigma: &mut [Slot]) -> bool {
        self.process(op, data, sigma)
    }

    fn run(&self, op: u8, data: &mut [Slot], sigma: &mut [Slot]) -> bool {
        #[cfg(target_arch = "x86_64")]
        if is_x86_feature_detected!("avx2") {
            // SAFETY: both OS and CPU support these vector instructions.
            return unsafe { self.vectorized(op, data, sigma) };
        }
        self.process(op, data, sigma)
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
    if !input.layout(op) {
        return Ok(None);
    }
    // SAFETY: exclusive, fresh C-order NumPy buffers of n aligned f64
    // slots each (shape checked above). Do not construct f64 references
    // into uninitialized memory. The numeric dtype has no destructors:
    // rejected buffers can be discarded after any number of writes.
    // No Python callback or GIL release occurs while filling these slots.
    let (data, errors) = unsafe {
        let data = PyArray2::<f64>::new(py, shape, false);
        let errors =
            (!left.is_empty() || !right.is_empty()).then(|| PyArray2::<f64>::new(py, shape, false));
        let dst = std::slice::from_raw_parts_mut(data.data().cast::<Slot>(), n);
        let err = match &errors {
            Some(s) => std::slice::from_raw_parts_mut(s.data().cast::<Slot>(), n),
            None => &mut [],
        };
        if !input.run(op, dst, err) {
            return Ok(None);
        }
        // Each successful iteration wrote one pixel and, if present,
        // one sigma. The slice borrows end before either array escapes.
        (data, errors)
    };
    Ok(Some((data, errors)))
}

#[cfg(test)]
mod tests {
    use super::*;
    fn values<const N: usize>(out: [Slot; N]) -> [f64; N] {
        // SAFETY: these assertions are only used after successful processing.
        out.map(|v| unsafe { v.assume_init() })
    }
    #[test]
    fn preserves_order_and_scalar_power() {
        let a = [3., 4.];
        let b = [2., -3.];
        let mut d = [Slot::uninit(); 2];
        let mut e = [Slot::uninit(); 2];
        let mut p = Planes {
            a: &a,
            b: &b,
            sa: &b,
            sb: &a,
            fourth: &[16., 81.],
            scalar_square: 0.,
        };
        assert!(p.valid(DIV));
        assert!(p.run(DIV, &mut d, &mut e));
        assert_eq!(values(d), [1.5, -4. / 3.]);
        assert_eq!(values(e), [(97f64 / 16.).sqrt(), (337f64 / 81.).sqrt()]);
        p.sb = &[];
        p.b = &b[..1];
        p.fourth = &[16.];
        p.scalar_square = 4.;
        assert!(p.run(DIV, &mut d, &mut e));
        assert_eq!(values(d), [1.5, 2.]);
        assert_eq!(values(e), [1., 1.5]);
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

    #[test]
    fn dense_singleton_tail_keeps_its_own_weight_and_error() {
        const N: usize = 2 * TILE + 1;
        let mut pixels = [1.; N];
        pixels[N - 1] = -3.;
        let mut operand = [2.; N];
        operand[N - 1] = 4.;
        let mut errors = [-5.; N];
        errors[TILE] = f64::NAN;
        errors[TILE + 1] = -0.;
        let mut input = Planes {
            a: &pixels,
            b: &operand,
            sa: &errors,
            sb: &[],
            fourth: &[],
            scalar_square: 1.,
        };
        for vector in [false, true] {
            for right in [false, true] {
                input.sb = if right { &pixels } else { &[] };
                let mut data = [Slot::uninit(); N];
                let mut sigma = [Slot::uninit(); N];
                for op in [ADD, SUB, MUL] {
                    assert!(input.layout(op));
                    assert!(if vector {
                        input.run(op, &mut data, &mut sigma)
                    } else {
                        input.process(op, &mut data, &mut sigma)
                    });
                    let values_d = values(data);
                    let values_s = values(sigma);
                    for i in 0..N {
                        let x = pixels[i];
                        let y = operand[i];
                        let err = errors[i];
                        let (z, w, v) = match op {
                            ADD => (x + y, 1., 1.),
                            SUB => (x - y, 1., 1.),
                            _ => (x * y, y * y, x * x),
                        };
                        let expected =
                            (w * (err * err) + if right { v * (x * x) } else { 0. }).sqrt();
                        assert_eq!(values_d[i].to_bits(), z.to_bits());
                        assert_eq!(values_s[i].to_bits(), expected.to_bits());
                    }
                }
            }
        }
    }
}
