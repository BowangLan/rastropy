//! Scalar distance operations in the same units and rounding order as the
//! Astropy Hubble trait and lenstronomy's flat, linearly interpolated distances.
use numpy::{PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::prelude::*;

fn normal_rounding() -> bool {
    !cfg!(all(target_os = "linux", target_arch = "x86_64"))
        || crate::short_stack_mad::short_stack_fp_supported()
}

#[pyfunction]
pub fn hubble_scales(h0: f64) -> Option<(f64, f64, f64)> {
    if !normal_rounding() || !(1.0..=200.0).contains(&h0) {
        return None;
    }
    // h, distance [Mpc], time [Gyr]. Convert units after each division.
    Some((
        h0 / 100.0,
        (299_792_458.0 / h0) * 0.001,
        (1.0 / h0) * 977.7922216807891,
    ))
}

fn linear<'a>(x: &'a [f64], y: &'a [f64]) -> Option<impl Fn(f64) -> Option<f64> + 'a> {
    if x.len() != y.len()
        || !(2..=4096).contains(&x.len())
        || x[0] != 0.0
        || x[x.len() - 1] > 12.0
        || !x.windows(2).all(|v| v[1] - v[0] >= 1e-10)
        || !y.iter().all(|&v| (0.0..=1e9).contains(&v))
    {
        return None;
    }
    Some(move |z: f64| {
        if !(0.0..=x[x.len() - 1]).contains(&z) {
            return None;
        }
        // Last knot <= z. A knot must return its stored bits, even if
        // re-evaluating the adjacent line would round differently.
        let j = x.partition_point(|&v| v <= z) - 1;
        if x[j] == z {
            Some(y[j])
        } else {
            let slope = (y[j + 1] - y[j]) / (x[j + 1] - x[j]);
            Some(slope * (z - x[j]) + y[j])
        }
    })
}

fn evaluate(x: &[f64], y: &[f64], a: f64, b: f64) -> Option<f64> {
    let at = linear(x, y)?;
    // The reference skips the first lookup for a zero lower redshift.
    // Negative distances for reversed redshifts are intentional.
    let dc = if a == 0.0 { at(b)? } else { at(b)? - at(a)? };
    Some(dc / (1.0 + b))
}

pub(crate) fn predict(
    x: &[f64],
    y: &[f64],
    lens: f64,
    source: f64,
    pivot: f64,
) -> Option<(f64, f64, f64, f64)> {
    let at = linear(x, y)?;
    let cd = at(lens)?;
    let cs = at(source)?;
    let dd = cd / (1.0 + lens);
    let ds = cs / (1.0 + source);
    let da = at(pivot)? / (1.0 + pivot);
    // Equal or reversed endpoints, including a plateau in a live grid,
    // go through the original division and warning machinery.
    let dds = (cs - cd) / (1.0 + source);
    if !(1e-10..=1e9).contains(&dds) || ![dd, ds, da].iter().all(|v| (1e-10..=1e9).contains(v)) {
        return None;
    }
    // Keep the divisions and the two products in reference order. In
    // particular, do not cancel either (1+z) against an earlier division.
    let delay = (1.0 + lens) * dd * ds / dds;
    let lum = |z: f64, d: f64| (1.0 + z) * (1.0 + z) * d.max(1e-5);
    Some((
        delay.max(1e-5),
        dd.max(1e-5),
        lum(source, ds),
        lum(pivot, da),
    ))
}

#[pyfunction]
pub fn lens_predictions(
    x: PyReadonlyArray1<'_, f64>,
    y: PyReadonlyArray1<'_, f64>,
    lens: f64,
    source: f64,
    pivot: f64,
) -> PyResult<Option<(f64, f64, f64, f64)>> {
    if !crate::short_stack_mad::short_stack_fp_supported()
        || x.len() > 4096
        || y.len() != x.len()
        || !(0.0 < lens && lens < source && pivot > 0.0)
    {
        return Ok(None);
    }
    let x = crate::owned_f64(&x)?;
    let y = crate::owned_f64(&y)?;
    Ok(predict(&x, &y, lens, source, pivot))
}

#[pyfunction]
pub fn lensing_distance(
    x: PyReadonlyArray1<'_, f64>,
    y: PyReadonlyArray1<'_, f64>,
    a: f64,
    b: f64,
) -> PyResult<Option<f64>> {
    if !normal_rounding() || x.len() > 4096 || y.len() != x.len() {
        return Ok(None);
    }
    // Read fresh contents on every call. No interpolator or array cache.
    let x = crate::owned_f64(&x)?;
    let y = crate::owned_f64(&y)?;
    Ok(evaluate(&x, &y, a, b))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scales_and_limits() {
        if !normal_rounding() {
            return;
        }
        let (h, d, t) = hubble_scales(70.0).unwrap();
        assert_eq!(h, 0.7);
        assert_eq!(d.to_bits(), 0x40b0_babf_d8ad_aba0);
        assert_eq!(t.to_bits(), 0x402b_efda_079b_7d98);
        assert!(hubble_scales(1.0).is_some() && hubble_scales(200.0).is_some());
        for h in [0.0, f64::NAN, f64::INFINITY, 201.0] {
            assert_eq!(hubble_scales(h), None);
        }
    }

    #[test]
    fn knots_and_reversed_endpoints() {
        let x = [0.0, 1.0, 1.5, 2.0];
        let y = [-0.0, 9.0, 10.0, 15.0];
        assert_eq!(evaluate(&x, &y, 0.0, 0.0).unwrap().to_bits(), 1 << 63);
        assert_eq!(evaluate(&x, &y, 1.0, 2.0), Some(2.0));
        assert_eq!(evaluate(&x, &y, 2.0, 1.0), Some(-3.0));
        assert_eq!(evaluate(&x, &y, 1.25, 1.0), Some(-0.25));
        assert_eq!(evaluate(&x, &y, 1.75, 1.75), Some(0.0));
    }

    #[test]
    fn predictions_preserve_scalar_interpolation_and_clamp_order() {
        let x = [0.0, 0.5, 1.0, 2.0];
        let y = [0.0, 1e-6, 1.0, 1.1];
        let (delay, lens, source, pivot) = predict(&x, &y, 0.5, 1.25, 0.25).unwrap();
        let dd = evaluate(&x, &y, 0.0, 0.5).unwrap();
        let ds = evaluate(&x, &y, 0.0, 1.25).unwrap();
        let dds = evaluate(&x, &y, 0.5, 1.25).unwrap();
        assert_eq!(delay, (1.5 * dd * ds / dds).max(1e-5));
        assert_eq!(lens, 1e-5);
        assert_eq!(source, 2.25 * 2.25 * ds);
        assert_eq!(pivot, 1.25 * 1.25 * 1e-5);
        assert_eq!(predict(&x, &y, 0.5, 0.5, 0.25), None);
        assert_eq!(predict(&x, &y, 1.0, 2.0, 2.1), None);
        assert_eq!(predict(&x, &y, f64::NAN, 2.0, 0.25), None);
    }

    #[test]
    fn invalid_grids_and_queries() {
        let x = [0.0, 1.0, 2.0];
        for v in [f64::NAN, f64::INFINITY, -1.0, 3.0] {
            assert_eq!(evaluate(&x, &x, 0.0, v), None);
            assert_eq!(evaluate(&x, &x, v, 1.0), None);
        }
        for v in [f64::NAN, f64::INFINITY, -1.0, 0.0, 1e-11, 2.0] {
            assert_eq!(evaluate(&[0.0, v, 2.0], &x, 0.0, 1.0), None);
        }
        assert_eq!(evaluate(&x, &[0.0, 5.0, f64::NAN], 0.0, 1.0), None);
        assert_eq!(evaluate(&x, &x[1..], 0.0, 1.0), None);
        assert_eq!(evaluate(&[], &[], 0.0, 0.0), None);
    }
}
