//! Python calendar objects at the Astropy Time format boundary.
//! Keep the GIL for all Python object access and allocation. No cached objects.
use crate::time_scale::{finite_part, nearest, split_day};
use numpy::{
    ndarray::IxDyn, IntoPyArray, PyArray1, PyArrayDyn, PyArrayMethods, PyReadonlyArrayDyn,
    PyUntypedArrayMethods,
};
use pyo3::prelude::*;
use pyo3::types::{
    PyDateAccess, PyDateTime, PyDelta, PyDeltaAccess, PyTimeAccess, PyTzInfo, PyTzInfoAccess,
};

const MAX: usize = 8_000_000;
const DAY_US: i64 = 86_400_000_000;
type Objects<'py> = Bound<'py, PyArrayDyn<Py<PyAny>>>;
type Pair<'py> = (Bound<'py, PyArrayDyn<f64>>, Bound<'py, PyArrayDyn<f64>>);
type Fields<'py> = (Vec<Bound<'py, PyArray1<i32>>>, Bound<'py, PyArray1<f64>>);

fn checked<T: numpy::Element>(x: &PyReadonlyArrayDyn<'_, T>, limit: usize) -> bool {
    (1..=6).contains(&x.ndim())
        && (1..=limit).contains(&x.len())
        && x.is_c_contiguous()
        && x.data().align_offset(std::mem::align_of::<T>()) == 0
}

// datetime.timedelta(days=integer, microseconds=float) accumulates the
// fractional microsecond then rounds halfway cases to even. A whole day
// has even parity. Preserve both operations that produce the microseconds.
fn duration(a: f64, b: f64) -> Option<(i32, i32, i32)> {
    if !finite_part(a) || !finite_part(b) {
        return None;
    }
    let (day, frac) = split_day::<0>(a, b);
    let us = nearest(frac * 86_400.0 * 1e6) as i64;
    let days = day as i64 + us.div_euclid(DAY_US);
    if !(-999_999_999..=999_999_999).contains(&days) {
        return None;
    }
    let rest = us.rem_euclid(DAY_US);
    Some((
        days as i32,
        (rest / 1_000_000) as i32,
        (rest % 1_000_000) as i32,
    ))
}

#[pyfunction]
pub fn delta_objects<'py>(
    py: Python<'py>,
    a: PyReadonlyArrayDyn<'py, f64>,
    b: PyReadonlyArrayDyn<'py, f64>,
) -> PyResult<Option<Objects<'py>>> {
    if !checked(&a, MAX)
        || !checked(&b, MAX)
        || a.shape() != b.shape()
        || !crate::short_stack_mad::short_stack_fp_supported()
    {
        return Ok(None);
    }
    let out = PyArrayDyn::zeros(py, IxDyn(a.shape()), false);
    {
        let mut view = out.readwrite();
        let target = view.as_slice_mut()?;
        for ((dest, &x), &y) in target.iter_mut().zip(a.as_slice()?).zip(b.as_slice()?) {
            let Some((d, s, u)) = duration(x, y) else {
                return Ok(None);
            };
            *dest = PyDelta::new(py, d, s, u, false)?.into_any().unbind();
        }
    }
    Ok(Some(out))
}

#[pyfunction]
pub fn delta_fields<'py>(
    py: Python<'py>,
    values: PyReadonlyArrayDyn<'py, Py<PyAny>>,
) -> PyResult<Option<Pair<'py>>> {
    if !checked(&values, MAX) || !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(None);
    }
    let a = PyArrayDyn::zeros(py, IxDyn(values.shape()), false);
    let b = PyArrayDyn::zeros(py, IxDyn(values.shape()), false);
    {
        let (mut xa, mut xb) = (a.readwrite(), b.readwrite());
        let (days, fracs) = (xa.as_slice_mut()?, xb.as_slice_mut()?);
        for (j, item) in values.as_slice()?.iter().enumerate() {
            let Ok(dt) = item.bind(py).cast_exact::<PyDelta>() else {
                return Ok(None);
            };
            let us = dt.get_seconds() as i64 * 1_000_000 + dt.get_microseconds() as i64;
            (days[j], fracs[j]) = split_day::<0>(dt.get_days() as f64, us as f64 / DAY_US as f64);
        }
    }
    Ok(Some((a, b)))
}

/// Expand canonical Python datetimes for ERFA without invoking subclass code.
#[pyfunction]
pub fn time_fields<'py>(
    py: Python<'py>,
    values: PyReadonlyArrayDyn<'py, Py<PyAny>>,
) -> PyResult<Option<Fields<'py>>> {
    if !checked(&values, MAX) || !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(None);
    }
    let utc = PyTzInfo::utc(py)?;
    let mut fields: [Vec<i32>; 5] = std::array::from_fn(|_| Vec::with_capacity(values.len()));
    let mut seconds = Vec::with_capacity(values.len());
    for item in values.as_slice()? {
        let Ok(dt) = item.bind(py).cast_exact::<PyDateTime>() else {
            return Ok(None);
        };
        if dt.get_tzinfo().is_some_and(|zone| !zone.is(utc)) {
            return Ok(None);
        }
        fields[0].push(dt.get_year());
        fields[1].push(dt.get_month() as i32);
        fields[2].push(dt.get_day() as i32);
        fields[3].push(dt.get_hour() as i32);
        fields[4].push(dt.get_minute() as i32);
        seconds.push(dt.get_second() as f64 + dt.get_microsecond() as f64 / 1e6);
    }
    Ok(Some((
        fields.into_iter().map(|x| x.into_pyarray(py)).collect(),
        seconds.into_pyarray(py),
    )))
}

/// The four ERFA clock fields are tightly packed native int32 values.
#[pyfunction]
pub fn time_objects<'py>(
    py: Python<'py>,
    year: PyReadonlyArrayDyn<'py, i32>,
    month: PyReadonlyArrayDyn<'py, i32>,
    day: PyReadonlyArrayDyn<'py, i32>,
    clock: PyReadonlyArrayDyn<'py, i32>,
    aware: bool,
) -> PyResult<Option<Objects<'py>>> {
    if !checked(&year, MAX)
        || !checked(&month, MAX)
        || !checked(&day, MAX)
        || !checked(&clock, 4 * MAX)
        || year.shape() != month.shape()
        || year.shape() != day.shape()
        || clock.shape() != [year.len(), 4]
    {
        return Ok(None);
    }
    let utc = PyTzInfo::utc(py)?;
    let zone = if aware { Some(&*utc) } else { None };
    let (y, m, d) = (year.as_slice()?, month.as_slice()?, day.as_slice()?);
    let out = PyArrayDyn::zeros(py, IxDyn(year.shape()), false);
    {
        let mut view = out.readwrite();
        let target = view.as_slice_mut()?;
        for (j, t) in clock.as_slice()?.chunks_exact(4).enumerate() {
            if !(1..=9999).contains(&y[j])
                || !(1..=12).contains(&m[j])
                || !(1..=31).contains(&d[j])
                || !(0..24).contains(&t[0])
                || !(0..60).contains(&t[1])
                || !(0..60).contains(&t[2])
                || !(0..1_000_000).contains(&t[3])
            {
                // In particular, let Astropy handle leap-second policy and warnings.
                return Ok(None);
            }
            let obj = PyDateTime::new(
                py,
                y[j],
                m[j] as u8,
                d[j] as u8,
                t[0] as u8,
                t[1] as u8,
                t[2] as u8,
                t[3] as u32,
                zone,
            )?;
            target[j] = obj.into_any().unbind();
        }
    }
    Ok(Some(out))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn signed_and_midnight() {
        assert_eq!(duration(0., -0.25), Some((-1, 64800, 0)));
        assert_eq!(duration(1., -0.5), Some((0, 43200, 0)));
        assert_eq!(duration(-1., 0.5), Some((-1, 43200, 0)));
        assert_eq!(duration(-0., 0.), Some((0, 0, 0)));
        assert_eq!(duration(-1., 1.), Some((0, 0, 0)));
    }

    #[test]
    fn signed_ties_round_to_even() {
        for (v, u) in [
            (0.5, 0),
            (1.5, 2),
            (2.5, 2),
            (-0.5, 0),
            (-1.5, -2),
            (-2.5, -2),
        ] {
            let frac = v / 1e6 / 86400.;
            assert_eq!(frac * 86400. * 1e6, v);
            let (a, b, c) = duration(0., frac).unwrap();
            assert_eq!(a as i64 * DAY_US + b as i64 * 1_000_000 + c as i64, u);
        }
    }

    #[test]
    fn overflow_retreats() {
        for value in [f64::NAN, f64::INFINITY, -1e9, 1e9, 1e25, 1e-100] {
            assert!(duration(value, 0.).is_none());
        }
        assert_eq!(duration(-999_999_999., 0.), Some((-999_999_999, 0, 0)));
        assert_eq!(
            duration(1_000_000_000., -1.0 / DAY_US as f64),
            Some((999_999_999, 86399, 999999))
        );
    }
}
