//! Exact assembly of ERFA calendar fields into NumPy-compatible UTF-32 strings.
//! Calendar conversion, time scales, leap seconds and rounding remain ERFA's.
use numpy::{IntoPyArray, PyArray1, PyArray2, PyReadonlyArray1};
use pyo3::{exceptions::PyValueError, prelude::*};

fn owned_i32(array: &PyReadonlyArray1<'_, i32>) -> PyResult<Vec<i32>> {
    use numpy::{PyArrayMethods, PyUntypedArrayMethods};
    if !array.is_c_contiguous() || array.data().align_offset(std::mem::align_of::<i32>()) != 0 {
        return Err(PyValueError::new_err(
            "calendar fields must be aligned and contiguous",
        ));
    }
    Ok(array.as_slice()?.to_vec())
}

fn digits(mut number: u32) -> usize {
    let mut count = 1;
    while number >= 10 {
        number /= 10;
        count += 1;
    }
    count
}

fn write_number(row: &mut [u32], position: &mut usize, value: u32, width: usize) {
    let end = *position + width;
    let mut v = value;
    for target in row[*position..end].iter_mut().rev() {
        *target = u32::from(b'0') + v % 10;
        v /= 10;
    }
    *position = end;
}
fn write_byte(row: &mut [u32], position: &mut usize, value: u8) {
    row[*position] = u32::from(value);
    *position += 1;
}
fn leap(year: i32) -> bool {
    year % 4 == 0 && (year % 100 != 0 || year % 400 == 0)
}

fn assemble(
    fields: &[Vec<i32>; 7],
    precision: usize,
    kind: usize,
    part: usize,
) -> Result<numpy::ndarray::Array2<u32>, String> {
    let n = fields[0].len();
    if precision > 9 || kind > 2 || part > 2 || fields.iter().any(|v| v.len() != n) || n == 0 {
        return Err("invalid calendar layout or field lengths".into());
    }
    let mut max_year = 0;
    let month_days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    for i in 0..n {
        let y = fields[0][i];
        let m = fields[1][i];
        let d = fields[2][i];
        if !(1..=12).contains(&m)
            || !(1..=31).contains(&d)
            || d > month_days[(m - 1) as usize] + i32::from(m == 2 && leap(y))
            || !(0..=23).contains(&fields[3][i])
            || !(0..=59).contains(&fields[4][i])
            || !(0..=61).contains(&fields[5][i])
            || !(0..10_i32.pow(precision as u32)).contains(&fields[6][i])
            || (kind == 2 && !(1..=9999).contains(&y))
        {
            return Err("calendar fields outside valid range".into());
        }
        max_year = max_year.max(digits(y.unsigned_abs()) + usize::from(y < 0));
    }
    let date_width = if kind == 2 { 4 } else { 6 };
    let clock_width = match part {
        0 => 9 + if precision > 0 { precision + 1 } else { 0 },
        1 => 6,
        _ => 0,
    };
    let width = max_year + date_width + clock_width;
    let size = n
        .checked_mul(width)
        .ok_or("calendar output overflows address space")?;
    if size > isize::MAX as usize / std::mem::size_of::<u32>() {
        return Err("calendar output overflows address space".into());
    }
    let mut values = vec![0u32; size];
    let before_month = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334];
    for (i, row) in values.chunks_exact_mut(width).enumerate() {
        let year = fields[0][i];
        let month = fields[1][i];
        let day = fields[2][i];
        let mut at = 0;
        if year < 0 {
            write_byte(row, &mut at, b'-');
        }
        write_number(
            row,
            &mut at,
            year.unsigned_abs(),
            digits(year.unsigned_abs()),
        );
        if kind == 2 {
            write_byte(row, &mut at, b':');
            let ordinal =
                before_month[(month - 1) as usize] + day + i32::from(month > 2 && leap(year));
            write_number(row, &mut at, ordinal as u32, 3);
        } else {
            write_byte(row, &mut at, b'-');
            write_number(row, &mut at, month as u32, 2);
            write_byte(row, &mut at, b'-');
            write_number(row, &mut at, day as u32, 2);
        }
        if part < 2 {
            write_byte(
                row,
                &mut at,
                if kind == 0 {
                    b' '
                } else if kind == 1 {
                    b'T'
                } else {
                    b':'
                },
            );
            write_number(row, &mut at, fields[3][i] as u32, 2);
            write_byte(row, &mut at, b':');
            write_number(row, &mut at, fields[4][i] as u32, 2);
            if part == 0 {
                write_byte(row, &mut at, b':');
                write_number(row, &mut at, fields[5][i] as u32, 2);
                if precision > 0 {
                    write_byte(row, &mut at, b'.');
                    write_number(row, &mut at, fields[6][i] as u32, precision);
                }
            }
        }
    }
    numpy::ndarray::Array2::from_shape_vec((n, width), values).map_err(|e| e.to_string())
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn format_calendar<'py>(
    py: Python<'py>,
    year: PyReadonlyArray1<'py, i32>,
    month: PyReadonlyArray1<'py, i32>,
    day: PyReadonlyArray1<'py, i32>,
    hour: PyReadonlyArray1<'py, i32>,
    minute: PyReadonlyArray1<'py, i32>,
    second: PyReadonlyArray1<'py, i32>,
    fraction: PyReadonlyArray1<'py, i32>,
    precision: usize,
    kind: usize,
    part: usize,
) -> PyResult<pyo3::Bound<'py, PyArray2<u32>>> {
    let fields = [
        owned_i32(&year)?,
        owned_i32(&month)?,
        owned_i32(&day)?,
        owned_i32(&hour)?,
        owned_i32(&minute)?,
        owned_i32(&second)?,
        owned_i32(&fraction)?,
    ];
    let result = py
        .detach(move || assemble(&fields, precision, kind, part))
        .map_err(PyValueError::new_err)?;
    Ok(result.into_pyarray(py))
}

/// Exact proleptic Gregorian days relative to 1970-01-01. Euclidean division
/// keeps the 400-year era argument valid for astronomical year zero/negative
/// years too. All intermediates are i128; i32 calendar fields cannot overflow.
fn days_from_calendar(year: i32, month: i32, day: i32) -> i128 {
    let year = i128::from(year) - i128::from(month <= 2);
    let era = year.div_euclid(400);
    let year_of_era = year - era * 400;
    let month = i128::from(month) + if month > 2 { -3 } else { 9 };
    let day_of_year = (153 * month + 2) / 5 + i128::from(day) - 1;
    let day_of_era = year_of_era * 365 + year_of_era / 4 - year_of_era / 100 + day_of_year;
    era * 146097 + day_of_era - 719468
}

fn datetime_counts(fields: &[Vec<i32>; 7], part: usize) -> Result<Option<Vec<i64>>, String> {
    let n = fields[0].len();
    if n == 0 || part > 2 || fields.iter().any(|v| v.len() != n) {
        return Err("invalid datetime64 calendar layout or field lengths".into());
    }
    let month_days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    let mut output = Vec::with_capacity(n);
    for i in 0..n {
        let (year, month, day) = (fields[0][i], fields[1][i], fields[2][i]);
        let (hour, minute, second, fraction) =
            (fields[3][i], fields[4][i], fields[5][i], fields[6][i]);
        if !(1..=12).contains(&month)
            || !(1..=31).contains(&day)
            || day > month_days[(month - 1) as usize] + i32::from(month == 2 && leap(year))
            || !(0..=23).contains(&hour)
            || !(0..=59).contains(&minute)
            || !(0..=61).contains(&second)
            || !(0..1_000_000_000).contains(&fraction)
        {
            return Err("datetime64 calendar fields outside valid range".into());
        }
        // NumPy rejects a seconds field of 60/61 when it is present in the
        // string. Date and minute subformats omit it and therefore remain valid.
        // Let the existing Unicode path preserve the exact NumPy exception.
        if part == 0 && second >= 60 {
            return Ok(None);
        }
        let days = days_from_calendar(year, month, day);
        let count = match part {
            2 => days,
            1 => days * 1440 + i128::from(hour) * 60 + i128::from(minute),
            _ => {
                days * 86_400_000_000_000
                    + i128::from(hour) * 3_600_000_000_000
                    + i128::from(minute) * 60_000_000_000
                    + i128::from(second) * 1_000_000_000
                    + i128::from(fraction)
            }
        };
        // NumPy's inferred ns representation wraps modulo 2^64. The i64::MIN
        // bit pattern is NaT even if a valid calendar date maps to that count.
        // Rust integer truncation implements exactly those low 64 bits.
        output.push(count as i64);
    }
    Ok(Some(output))
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn datetime64_calendar<'py>(
    py: Python<'py>,
    year: PyReadonlyArray1<'py, i32>,
    month: PyReadonlyArray1<'py, i32>,
    day: PyReadonlyArray1<'py, i32>,
    hour: PyReadonlyArray1<'py, i32>,
    minute: PyReadonlyArray1<'py, i32>,
    second: PyReadonlyArray1<'py, i32>,
    fraction: PyReadonlyArray1<'py, i32>,
    part: usize,
) -> PyResult<Option<Bound<'py, PyArray1<i64>>>> {
    let fields = [
        owned_i32(&year)?,
        owned_i32(&month)?,
        owned_i32(&day)?,
        owned_i32(&hour)?,
        owned_i32(&minute)?,
        owned_i32(&second)?,
        owned_i32(&fraction)?,
    ];
    let result = py
        .detach(move || datetime_counts(&fields, part))
        .map_err(PyValueError::new_err)?;
    Ok(result.map(|values| values.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn integer_calendar_epoch_and_leap_boundaries() {
        assert_eq!(days_from_calendar(1970, 1, 1), 0);
        assert_eq!(days_from_calendar(1969, 12, 31), -1);
        assert_eq!(
            days_from_calendar(2000, 3, 1) - days_from_calendar(2000, 2, 28),
            2
        );
        assert_eq!(
            days_from_calendar(1900, 3, 1) - days_from_calendar(1900, 2, 28),
            1
        );
        assert_eq!(
            days_from_calendar(0, 3, 1) - days_from_calendar(0, 2, 28),
            2
        );
        let fields = [
            vec![1677],
            vec![9],
            vec![21],
            vec![0],
            vec![12],
            vec![43],
            vec![145224192],
        ];
        assert_eq!(
            datetime_counts(&fields, 0).unwrap().unwrap(),
            vec![i64::MIN]
        );
        let mut leap_fields = fields.clone();
        leap_fields[5][0] = 60;
        assert!(datetime_counts(&leap_fields, 0).unwrap().is_none());
        assert!(datetime_counts(&leap_fields, 1).unwrap().is_some());
        assert!(datetime_counts(&leap_fields, 2).unwrap().is_some());
    }

    #[test]
    fn leap_and_variable_years() {
        let fields = [
            vec![2000, 1, -1],
            vec![2, 1, 1],
            vec![29, 1, 1],
            vec![23, 0, 0],
            vec![59, 0, 0],
            vec![60, 0, 0],
            vec![123, 0, 0],
        ];
        let output = assemble(&fields, 3, 1, 0).unwrap();
        let strings: Vec<String> = output
            .rows()
            .into_iter()
            .map(|r| {
                r.iter()
                    .filter_map(|v| if *v == 0 { None } else { char::from_u32(*v) })
                    .collect()
            })
            .collect();
        assert_eq!(
            strings,
            vec![
                "2000-02-29T23:59:60.123",
                "1-01-01T00:00:00.000",
                "-1-01-01T00:00:00.000"
            ]
        );
        assert!(assemble(&fields, 3, 2, 0).is_err());
    }
}
