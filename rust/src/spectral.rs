//! Fused evaluation of the converter selected by Astropy. No reciprocal
//! substitution, reassociation or contraction across NumPy operation boundaries.
use numpy::{
    ndarray::IxDyn, Element, PyArrayDescrMethods, PyArrayDyn, PyArrayMethods, PyReadonlyArrayDyn,
    PyUntypedArrayMethods,
};
use pyo3::{exceptions::PyValueError, prelude::*};

const MAX: usize = 1 << 26;

#[derive(Clone, Copy)]
struct Scales {
    input: f64,
    output: f64,
    a: f64,
    b: f64,
}

fn bounded(x: f64, limit: u64) -> bool {
    let exponent = (x.to_bits() >> 52) & 2047;
    (1023 - limit..=1023 + limit).contains(&exponent)
}

trait Sample: Copy + Element + Into<f64> {
    fn valid(src: &[Self], scale: f64, allow_zero: bool) -> bool;
    fn scale(self, scale: f64) -> f64;
}

impl Sample for f64 {
    fn valid(src: &[Self], _: f64, allow_zero: bool) -> bool {
        // Use integer bits even for signaling NaNs. Reductions without early
        // exits let LLVM vectorize this pass over the input.
        src.iter().fold(true, |ok, x| {
            ok & (bounded(*x, 244) | (allow_zero & (x.to_bits() << 1 == 0)))
        })
    }
    #[inline]
    fn scale(self, scale: f64) -> f64 {
        self / scale
    }
}

impl Sample for f32 {
    fn valid(src: &[Self], scale: f64, allow_zero: bool) -> bool {
        if !bounded(scale, 100) {
            return false;
        }
        let e = ((scale as f32).to_bits() >> 23) & 255;
        let low = e.saturating_sub(124).max(1);
        let high = (e + 124).min(254);
        src.iter().fold(true, |ok, x| {
            let exp = (x.to_bits() >> 23) & 255;
            ok & ((low..=high).contains(&exp) | (allow_zero & (x.to_bits() << 1 == 0)))
        })
    }
    #[inline]
    fn scale(self, scale: f64) -> f64 {
        // The denominator is a Python float. NumPy first rounds the scalar
        // and the quotient to float32, then promotes at the physical constant.
        (self / scale as f32) as f64
    }
}

fn apply<T: Sample>(src: &[T], axis: &[f64], dst: &mut [f64], op: &str, s: Scales) {
    // An instrument frequently has one shared wavelength grid for every
    // fiber. Materialize that small factor once, with the two independent
    // roundings of the original squared wavelength and division.
    if axis.len() < src.len()
        && axis.len() <= 1 << 20
        && matches!(op, "f_la_to_f_nu" | "f_la_from_f_nu")
    {
        let factor: Vec<_> = axis.iter().map(|w| w * w / s.a).collect();
        let operation = if op == "f_la_to_f_nu" {
            "f_la_to_la_f_la"
        } else {
            "f_la_from_la_f_la"
        };
        return apply(src, &factor, dst, operation, s);
    }
    let Scales {
        input,
        output,
        a,
        b,
    } = s;
    macro_rules! scalar {
        ($x:ident, $body:expr) => {
            if input == 1.0 {
                for (d, value) in dst.iter_mut().zip(src) {
                    let $x: f64 = (*value).into();
                    *d = ($body) * output;
                }
            } else {
                for (d, value) in dst.iter_mut().zip(src) {
                    let $x = value.scale(input);
                    *d = ($body) * output;
                }
            }
        };
    }
    macro_rules! grid {
        ($x:ident, $w:ident, $body:expr) => {
            for (row, dest) in src
                .chunks_exact(axis.len())
                .zip(dst.chunks_exact_mut(axis.len()))
            {
                for ((d, value), &$w) in dest.iter_mut().zip(row).zip(axis) {
                    let $x = value.scale(input);
                    *d = ($body) * output;
                }
            }
        };
    }
    match op {
        "reciprocal" => scalar!(x, a / x),
        "multiply" => scalar!(x, x * a),
        "divide" => scalar!(x, x / a),
        "multiply_divide" => scalar!(x, x * a / b),
        "f_la_to_f_nu" => grid!(x, w, x * (w * w / a)),
        "f_la_from_f_nu" => grid!(x, w, x / (w * w / a)),
        "f_nu_to_nu_f_nu" | "f_la_to_la_f_la" => grid!(x, w, x * w),
        "f_nu_from_nu_f_nu" | "f_la_from_la_f_la" => grid!(x, w, x / w),
        "phot_f_la_to_f_la" => grid!(x, w, a * x / w),
        "phot_f_la_from_f_la" => grid!(x, w, x * w / a),
        "phot_f_la_to_f_nu" => grid!(x, w, a * x * w),
        "phot_f_la_from_f_nu" => grid!(x, w, x / (w * a)),
        "phot_f_la_to_phot_f_nu" => grid!(x, w, x * (w * w) / a),
        "phot_f_la_from_phot_f_nu" => grid!(x, w, a * x / (w * w)),
        _ => unreachable!("validated operation"),
    }
}

fn checked<'py, T: Sample>(
    py: Python<'py>,
    values: &Bound<'py, PyArrayDyn<T>>,
    axis: &PyReadonlyArrayDyn<'py, f64>,
    op: &str,
    s: Scales,
) -> PyResult<Option<Bound<'py, PyArrayDyn<f64>>>> {
    let error = || PyValueError::new_err("expected aligned native contiguous spectral arrays");
    if !values.is_c_contiguous()
        || !axis.is_c_contiguous()
        || values.dtype().is_native_byteorder() != Some(true)
        || axis.dtype().is_native_byteorder() != Some(true)
        || values.data().align_offset(std::mem::align_of::<T>()) != 0
        || axis.data().align_offset(std::mem::align_of::<f64>()) != 0
    {
        return Err(error());
    }
    let grid = match op {
        "reciprocal" | "multiply" | "divide" | "multiply_divide" => false,
        "f_la_to_f_nu"
        | "f_la_from_f_nu"
        | "f_nu_to_nu_f_nu"
        | "f_nu_from_nu_f_nu"
        | "f_la_to_la_f_la"
        | "f_la_from_la_f_la"
        | "phot_f_la_to_f_la"
        | "phot_f_la_from_f_la"
        | "phot_f_la_to_f_nu"
        | "phot_f_la_from_f_nu"
        | "phot_f_la_to_phot_f_nu"
        | "phot_f_la_from_phot_f_nu" => true,
        _ => return Err(PyValueError::new_err("invalid spectral operation")),
    };
    if !(1..=MAX).contains(&values.len())
        || !(1..=6).contains(&values.ndim())
        || (grid && (axis.is_empty() || !values.shape().ends_with(axis.shape())))
        || (!grid && !axis.is_empty())
    {
        return Err(PyValueError::new_err("invalid spectral dimensions"));
    }
    let data = values.try_readonly().map_err(|_| error())?;
    let src = data.as_slice()?;
    let wave = axis.as_slice()?;
    if ![s.input, s.output, s.a, s.b]
        .iter()
        .all(|x| bounded(*x, 124))
        || !T::valid(src, s.input, op != "reciprocal")
        || !wave.iter().fold(true, |ok, x| ok & bounded(*x, 96))
    {
        return Ok(None);
    }
    let target = PyArrayDyn::<f64>::zeros(py, IxDyn(values.shape()), false);
    apply(src, wave, target.readwrite().as_slice_mut()?, op, s);
    Ok(Some(target))
}

#[pyfunction]
pub(crate) fn spectral_convert<'py>(
    py: Python<'py>,
    values: &Bound<'py, PyAny>,
    axis: PyReadonlyArrayDyn<'py, f64>,
    op: &str,
    scales: (f64, f64, f64, f64),
) -> PyResult<Option<Bound<'py, PyArrayDyn<f64>>>> {
    let (input, output, a, b) = scales;
    let s = Scales {
        input,
        output,
        a,
        b,
    };
    if let Ok(arr) = values.cast::<PyArrayDyn<f64>>() {
        checked(py, arr, &axis, op, s)
    } else if let Ok(arr) = values.cast::<PyArrayDyn<f32>>() {
        checked(py, arr, &axis, op, s)
    } else {
        Err(PyValueError::new_err(
            "expected floating-point spectral values",
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn normal_ranges_and_zeros() {
        for x in [
            f64::NAN,
            f64::INFINITY,
            f64::MIN_POSITIVE,
            f64::from_bits(1),
        ] {
            assert!(!f64::valid(&[1., x], 1., true));
        }
        for x in [0., -0.] {
            assert!(f64::valid(&[x], 1., true));
            assert!(!f64::valid(&[x], 1., false));
        }
        assert!(f32::valid(&[0., -0., 1e-8, 1e3], 1e17, true));
        assert!(!f32::valid(&[1e-30], 1e17, true));
    }

    #[test]
    fn scaling_precedes_promotion() {
        let scale = 1e17;
        let x = 123.456_f32;
        assert_eq!(x.scale(scale), (x / scale as f32) as f64);
        assert_ne!(x.scale(scale), x as f64 / scale);
    }

    #[test]
    fn axis_is_reused_in_c_order() {
        let mut dst = [0.; 4];
        let s = Scales {
            input: 2.,
            output: 0.5,
            a: 4.,
            b: 1.,
        };
        apply(&[4., 8., -4., -8.], &[2., 3.], &mut dst, "f_la_to_f_nu", s);
        assert_eq!(dst, [1., 4.5, -1., -4.5]);
    }
}
