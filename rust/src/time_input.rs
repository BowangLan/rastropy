//! Two-part Julian dates from proleptic Gregorian NumPy datetime64 ticks.
//! The caller asks the active ERFA library for UTC day lengths on each call.

use numpy::{PyArray1, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

type Output<'py> = (Bound<'py, PyArray1<f64>>, Bound<'py, PyArray1<f64>>);

fn convert<const PER_DAY: i64>(
    counts: &[i64],
    first: i64,
    lengths: &[f64],
) -> Option<(Vec<f64>, Vec<f64>)> {
    let mut whole = Vec::with_capacity(counts.len());
    let mut fraction = Vec::with_capacity(counts.len());
    for &tick in counts {
        // Euclidean division keeps the time of day non-negative before 1970.
        let day = tick.div_euclid(PER_DAY);
        if tick == i64::MIN || !(-719162..=2932896).contains(&day) {
            return None; // NaT or outside Gregorian years 1..9999.
        }
        let length = if lengths.is_empty() {
            86400.0
        } else {
            let i = usize::try_from(day.checked_sub(first)?).ok()?;
            *lengths.get(i)?
        };
        let rest = tick.rem_euclid(PER_DAY);
        let seconds = if PER_DAY == 1 {
            0.0
        } else if PER_DAY == 1440 {
            (rest * 60) as f64
        } else {
            let ticks = PER_DAY / 86400;
            let integral = rest / ticks;
            let tail = rest % ticks;
            // Keep the two separate additions used by TimeString.parse_string
            // and ERFA dtf2d. Reassociating changes low JD bits.
            let second = (integral % 60) as f64 + tail as f64 / ticks as f64;
            (integral / 60 * 60) as f64 + second
        };
        // Midnight is a half-integer Julian day. Round ties to even.
        // Every positive tick is at least 1 ns from either midnight,
        // making noon's integer uniquely nearest even after rounding.
        let noon = day + 2440588;
        if rest == 0 && noon & 1 != 0 {
            whole.push((noon - 1) as f64);
            fraction.push(0.5);
        } else {
            whole.push(noon as f64);
            fraction.push(seconds / length - 0.5);
        }
    }
    Some((whole, fraction))
}

#[pyfunction]
pub fn datetime64_parts<'py>(
    py: Python<'py>,
    counts: PyReadonlyArray1<'py, i64>,
    per_day: i64,
    first: i64,
    lengths: PyReadonlyArray1<'py, f64>,
) -> PyResult<Option<Output<'py>>> {
    if counts.data().align_offset(std::mem::align_of::<i64>()) != 0
        || lengths.data().align_offset(std::mem::align_of::<f64>()) != 0
        || !counts.is_c_contiguous()
        || !lengths.is_c_contiguous()
    {
        return Err(PyValueError::new_err(
            "datetime64 inputs must be aligned and contiguous",
        ));
    }
    // Keep the GIL for the read-only buffer borrows. No pointers persist.
    let x = counts.as_slice()?;
    let days = lengths.as_slice()?;
    if days.iter().any(|&v| v != 86400.0 && v != 86401.0) {
        return Ok(None);
    }
    let result = match per_day {
        1 => convert::<1>(x, first, days),
        1440 => convert::<1440>(x, first, days),
        86400 => convert::<86400>(x, first, days),
        86400000 => convert::<86400000>(x, first, days),
        86400000000 => convert::<86400000000>(x, first, days),
        86400000000000 => convert::<86400000000000>(x, first, days),
        _ => None,
    };
    // The reference JD arrays own separate, writable NumPy storage.
    Ok(result.map(|(a, b)| (PyArray1::from_slice(py, &a), PyArray1::from_slice(py, &b))))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn epoch_and_midnight_ties() {
        let (a, b) = convert::<1>(&[-2, -1, 0, 1, 2], 0, &[]).unwrap();
        assert_eq!(a, vec![2440586., 2440586., 2440588., 2440588., 2440590.]);
        assert_eq!(b, vec![-0.5, 0.5, -0.5, 0.5, -0.5]);
        let (_, b) = convert::<86400>(&[-1, 0, 1, 43200, 86399], 0, &[]).unwrap();
        assert_eq!(b[0], b[4]);
        assert_eq!(b[3].to_bits(), 0);
        assert_eq!(b[2], 1. / 86400. - 0.5);
    }

    #[test]
    fn positive_leap_and_rejected_domains() {
        let (_, b) = convert::<1440>(&[720], 0, &[86401.]).unwrap();
        assert_eq!(b[0], 43200. / 86401. - 0.5);
        assert!(convert::<86400>(&[0], i64::MIN, &[86400.]).is_none());
        assert!(convert::<86400>(&[0], 1, &[86400.]).is_none());
        assert!(convert::<86400>(&[86400], 0, &[86400.]).is_none());
        assert!(convert::<86400000000000>(&[i64::MIN], 0, &[]).is_none());
        assert!(convert::<1>(&[i64::MAX], 0, &[]).is_none());
        assert!(convert::<1>(&[-719163], 0, &[]).is_none());
        assert!(convert::<1>(&[2932897], 0, &[]).is_none());
    }
}
