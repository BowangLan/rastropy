//! Layout and angular conversions for WCSAxes frame overlays.
//! Keep s2p, rxp and p2s in the installed ERFA, retaining Cartesian intermediates.
use numpy::{PyArray2, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::{exceptions::PyValueError, prelude::*};
use std::f64::consts::{FRAC_PI_2, PI, TAU};

const LIMIT: usize = 1 << 23;

fn check_alignment(addr: *mut f64) -> PyResult<()> {
    if addr.align_offset(std::mem::align_of::<f64>()) != 0 {
        return Err(PyValueError::new_err("native arrays must be aligned"));
    }
    Ok(())
}

// Inputs in [-turn, 2*turn) need at most one wrap. A tiny negative
// longitude can round up to exactly one turn, so correct that too.
fn wrap(x: f64, turn: f64) -> f64 {
    let positive = if x < 0.0 { x + turn } else { x };
    if positive >= turn {
        positive - turn
    } else {
        positive
    }
}

fn prepare(data: &[f64], planar: bool, out: &mut [f64]) -> bool {
    let n = data.len() / 2;
    let (lon, lat) = out.split_at_mut(n);
    for i in 0..n {
        let (x, y) = if planar {
            (data[i], data[i + n])
        } else {
            (data[2 * i], data[2 * i + 1])
        };
        if !(-360.0..720.0).contains(&x) || !(-90.0..=90.0).contains(&y) {
            return false;
        }
        lon[i] = wrap(x, 360.0) * (PI / 180.0);
        lat[i] = y * (PI / 180.0);
    }
    true
}

#[pyfunction]
pub fn overlay_radians<'py>(
    py: Python<'py>,
    pairs: PyReadonlyArray2<'py, f64>,
) -> PyResult<Option<Bound<'py, PyArray2<f64>>>> {
    let n = pairs.shape()[0];
    check_alignment(pairs.data())?;
    if !(1..=LIMIT).contains(&n)
        || pairs.shape()[1] != 2
        || !pairs.is_contiguous()
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    let out = PyArray2::zeros(py, [2, n], false);
    let ok = prepare(
        pairs.as_slice()?,
        pairs.is_fortran_contiguous(),
        out.try_readwrite()?.as_slice_mut()?,
    );
    Ok(ok.then_some(out))
}

fn finish(lon: &[f64], lat: &[f64], out: &mut [f64]) -> bool {
    let n = lon.len();
    for i in 0..n {
        let (x, y) = (lon[i], lat[i]);
        if !(-PI..=PI).contains(&x) || !(-FRAC_PI_2..=FRAC_PI_2).contains(&y) {
            return false;
        }
        let angle = wrap(x, TAU);
        out[2 * i] = angle * (180.0 / PI);
        out[2 * i + 1] = y * (180.0 / PI);
    }
    true
}

#[pyfunction]
pub fn overlay_angles<'py>(
    py: Python<'py>,
    lon: PyReadonlyArray1<'py, f64>,
    lat: PyReadonlyArray1<'py, f64>,
) -> PyResult<Option<Bound<'py, PyArray2<f64>>>> {
    let n = lon.len();
    check_alignment(lon.data())?;
    check_alignment(lat.data())?;
    if !(1..=LIMIT).contains(&n)
        || lat.len() != n
        || !lon.is_contiguous()
        || !lat.is_contiguous()
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    let shape = [n, 2];
    let out = PyArray2::zeros(py, shape, false);
    let ok = finish(
        lon.as_slice()?,
        lat.as_slice()?,
        out.try_readwrite()?.as_slice_mut()?,
    );
    Ok(ok.then_some(out))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn wrapping_roundoff_and_seams() {
        for turn in [TAU, 360.0] {
            assert_eq!(wrap(-0.0, turn).to_bits(), (-0.0f64).to_bits());
            assert_eq!(wrap(-f64::from_bits(1), turn).to_bits(), 0);
            assert_eq!(wrap(turn, turn).to_bits(), 0);
            assert_eq!(wrap(-turn, turn).to_bits(), 0);
            assert_eq!(wrap(-turn / 2.0, turn), turn / 2.0);
        }
    }

    #[test]
    fn both_input_layouts_and_packed_output() {
        let mut out = [0.0; 6];
        for (data, planar) in [
            ([-180., -90., 360., 90., 450., 0.], false),
            ([-180., 360., 450., -90., 90., 0.], true),
        ] {
            assert!(prepare(&data, planar, &mut out));
            assert_eq!(out, [PI, 0., FRAC_PI_2, -FRAC_PI_2, FRAC_PI_2, 0.]);
        }
        let x = [-PI, 0., FRAC_PI_2];
        let y = [-FRAC_PI_2, FRAC_PI_2, 0.];
        assert!(finish(&x, &y, &mut out));
        assert_eq!(out, [180., -90., 0., 90., 90., 0.]);
    }

    #[test]
    fn invalid_last_lane_rejects_batch() {
        let mut out = [0.; 4];
        for invalid in [f64::NEG_INFINITY, f64::INFINITY, f64::NAN, 91.0, -91.0] {
            assert!(!prepare(&[1., 2., 3., invalid], false, &mut out));
            assert!(!finish(&[0., invalid], &[0., 1.], &mut out));
        }
        assert!(!prepare(&[0., 720., 3., 4.], true, &mut out));
    }
}
