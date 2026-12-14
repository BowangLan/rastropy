//! Algebraic part of Astropy's Vincenty formula for on-sky separation.
//! The caller keeps NumPy's transcendental ufuncs, in the original precision.
//! Keep every product in source order, without contraction or reassociation.

use numpy::{
    Element, IntoPyArray, PyArray1, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods,
};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use std::ops::{Add, Mul, Sub};

type Components<'py, T> = (
    Bound<'py, PyArray1<T>>,
    Bound<'py, PyArray1<T>>,
    Bound<'py, PyArray1<T>>,
);

const MAX_TILE: usize = 65_536;

trait Real: Element + Copy + Mul<Output = Self> + Add<Output = Self> + Sub<Output = Self> {}
impl Real for f32 {}
impl Real for f64 {}

fn terms<T: Real, const LEFT: bool, const RIGHT: bool>(
    [sd, cd, s1, c1, s2, c2]: [&[T]; 6],
) -> [Vec<T>; 3] {
    let n = sd.len();
    let mut v = Vec::with_capacity(n);
    let mut w = Vec::with_capacity(n);
    let mut z = Vec::with_capacity(n);
    for k in 0..n {
        let i = if LEFT { 0 } else { k };
        let j = if RIGHT { 0 } else { k };
        v.push(c2[j] * sd[k]);
        w.push(c1[i] * s2[j] - (s1[i] * c2[j]) * cd[k]);
        z.push(s1[i] * s2[j] + (c1[i] * c2[j]) * cd[k]);
    }
    [v, w, z]
}

fn evaluate<T: Real>(parts: [&[T]; 6]) -> Option<[Vec<T>; 3]> {
    let [n, m, a, b, c, d] = parts.map(|v| v.len());
    if !(1..=MAX_TILE).contains(&n) || m != n || a != b || c != d {
        return None;
    }
    match (a, c) {
        (1, len) if len == n => Some(terms::<_, true, false>(parts)),
        (len, 1) if len == n => Some(terms::<_, false, true>(parts)),
        (left, right) if left == n && right == n => Some(terms::<_, false, false>(parts)),
        _ => None,
    }
}

fn prepare<'py, T: Real>(
    py: Python<'py>,
    columns: [PyReadonlyArray1<'py, T>; 6],
) -> PyResult<Components<'py, T>> {
    for column in &columns {
        if column.data().align_offset(std::mem::align_of::<T>()) != 0 {
            return Err(PyValueError::new_err("native arrays must be aligned"));
        }
        if !column.dtype().is(numpy::dtype::<T>(py)) || !column.is_c_contiguous() {
            return Err(PyValueError::new_err("expected native C-contiguous arrays"));
        }
    }
    // Hold the GIL through these temporary shared borrows. Each result owns
    // new storage. No view or reference to the caller survives the call.
    let [a, b, c, d, e, f] = &columns;
    let [v, w, z] = evaluate([
        a.as_slice()?,
        b.as_slice()?,
        c.as_slice()?,
        d.as_slice()?,
        e.as_slice()?,
        f.as_slice()?,
    ])
    .ok_or_else(|| PyValueError::new_err("incompatible Vincenty tile sizes"))?;
    Ok((v.into_pyarray(py), w.into_pyarray(py), z.into_pyarray(py)))
}

macro_rules! binding {
    ($name:ident, $t:ty) => {
        #[pyfunction]
        pub(crate) fn $name<'py>(
            py: Python<'py>,
            sd: PyReadonlyArray1<'py, $t>,
            cd: PyReadonlyArray1<'py, $t>,
            s1: PyReadonlyArray1<'py, $t>,
            c1: PyReadonlyArray1<'py, $t>,
            s2: PyReadonlyArray1<'py, $t>,
            c2: PyReadonlyArray1<'py, $t>,
        ) -> PyResult<Components<'py, $t>> {
            prepare(py, [sd, cd, s1, c1, s2, c2])
        }
    };
}
binding!(vincenty_f32, f32);
binding!(vincenty_f64, f64);

#[cfg(test)]
mod tests {
    use super::{evaluate, MAX_TILE};
    #[test]
    fn lengths() {
        let col = [1.0; 3];
        let one = [0.0];
        assert!(evaluate([&col[..]; 6]).is_some());
        for index in 0..6 {
            let mut args = [&col[..]; 6];
            args[index] = &one;
            assert!(evaluate(args).is_none());
        }
        assert!(evaluate([&[] as &[f64]; 6]).is_none());
        assert!(evaluate([&vec![0f32; MAX_TILE + 1][..]; 6]).is_none());
    }

    #[test]
    fn broadcast_preserves_order() {
        macro_rules! check {
            ($t:ty) => {{
                let one = &[0.7 as $t];
                let col = &[0.0 as $t, -0.0, -1., 1., 0.789123];
                for (a, b) in [
                    (&one[..], &col[..]),
                    (&col[..], &one[..]),
                    (&col[..], &col[..]),
                ] {
                    let [v, w, z] = evaluate([col, col, a, a, b, b]).unwrap();
                    for (k, &x) in col.iter().enumerate() {
                        let p = a[k % a.len()];
                        let q = b[k % b.len()];
                        assert_eq!(v[k].to_bits(), (q * x).to_bits());
                        assert_eq!(w[k].to_bits(), (p * q - p * q * x).to_bits());
                        assert_eq!(z[k].to_bits(), (p * q + p * q * x).to_bits());
                    }
                }
            }};
        }
        check!(f32);
        check!(f64);
    }
}
