//! Format the prepared longitude and latitude together. Astropy converts
//! units and retains ownership of all frame state and user-facing warnings.
use numpy::{PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::{
    exceptions::PyValueError,
    prelude::*,
    types::{PyList, PyString},
};

const MAX_ROWS: usize = 4_194_304;
type Spec = (bool, i32, u8, bool, bool, (String, String, String), bool);

struct Format {
    decimal: bool,
    digits: Option<u32>,
    fields: u8,
    signed: bool,
    pad: bool,
    sep: (String, String, String),
    latex: bool,
}

impl Format {
    fn new((decimal, places, fields, signed, pad, sep, latex): Spec) -> PyResult<Self> {
        if !(-1..=12).contains(&places)
            || !(1..=3).contains(&fields)
            || sep.0.len() + sep.1.len() + sep.2.len() > 64
        {
            return Err(PyValueError::new_err("invalid angle format"));
        }
        Ok(Self {
            decimal,
            digits: u32::try_from(places).ok(),
            fields,
            signed,
            pad,
            sep,
            latex,
        })
    }

    fn append(&self, x: f64, output: &mut String) {
        if self.latex {
            output.push('$');
        }
        if x.is_sign_negative() {
            output.push('-');
        } else if self.signed {
            output.push('+');
        }
        let abs = x.abs();
        if self.decimal {
            if let Some(d) = self.digits {
                number(output, rounded(abs, d), d, 1, false);
            } else {
                general(output, abs);
            }
            output.push_str(&self.sep.0);
        } else {
            let mut whole = abs as u64;
            let part = (abs - whole as f64) * 60.0;
            let mut minutes = part as u64;
            let seconds = (part - minutes as f64) * 60.0;
            let digits = self.digits.unwrap_or(8);
            let mut last = 0;
            match self.fields {
                1 => whole += u64::from(minutes as f64 + seconds / 60.0 >= 30.0),
                2 => minutes += u64::from(seconds >= 30.0),
                _ => {
                    last = rounded(seconds, digits);
                    if last >= 60 * 10u64.pow(digits) {
                        minutes += 1;
                        last = 0;
                    }
                }
            }
            if self.fields >= 2 && minutes >= 60 {
                minutes = 0;
                whole += 1;
            }
            number(output, whole, 0, if self.pad { 2 } else { 1 }, false);
            output.push_str(&self.sep.0);
            if self.fields >= 2 {
                number(output, minutes, 0, 2, false);
                output.push_str(&self.sep.1);
            }
            if self.fields == 3 {
                number(output, last, digits, 2, self.digits.is_none());
                output.push_str(&self.sep.2);
            }
        }
        if self.latex {
            output.push('$');
        }
    }
}

// The decimal factor is applied to the exact binary mantissa in u128.
// A floating multiply before rounding can move a value onto a tie.
#[inline]
fn rounded(value: f64, digits: u32) -> u64 {
    debug_assert!((0.0..=36000.0).contains(&value) && digits <= 17);
    let bits = value.to_bits();
    let shift = 1075 - (bits >> 52) as u32;
    if shift >= 128 {
        return 0;
    }
    let mantissa = ((1u64 << 52) | (bits & ((1u64 << 52) - 1))) as u128;
    let scaled = mantissa * u128::from(10u64.pow(digits));
    let integer = scaled >> shift;
    let rest = scaled - (integer << shift);
    let half = 1u128 << (shift - 1);
    (integer + u128::from(rest > half || (rest == half && integer & 1 != 0))) as u64
}

fn number(out: &mut String, n: u64, digits: u32, width: usize, trim: bool) {
    let mut buffer = itoa::Buffer::new();
    let s = buffer.format(n);
    let count = digits as usize;
    let point = s.len().saturating_sub(count);
    for _ in point..width {
        out.push('0');
    }
    out.push_str(&s[..point]);
    if count > 0 {
        let tail = &s[point..];
        let visible = if trim {
            tail.trim_end_matches('0')
        } else {
            tail
        };
        if !visible.is_empty() {
            out.push('.');
            for _ in tail.len()..count {
                out.push('0');
            }
            out.push_str(visible);
        }
    }
}

// Python's default :g has six significant digits. The exponent determining
// the notation is the exponent *after* rounding (e.g. 9.999999e-5).
fn general(out: &mut String, x: f64) {
    if x == 0.0 {
        out.push('0');
        return;
    }
    let mut e = if x >= 1.0 {
        if x >= 10000.0 {
            4
        } else if x >= 1000.0 {
            3
        } else if x >= 100.0 {
            2
        } else if x >= 10.0 {
            1
        } else {
            0
        }
    } else {
        const LOWER: [f64; 12] = [
            1e-1, 1e-2, 1e-3, 1e-4, 1e-5, 1e-6, 1e-7, 1e-8, 1e-9, 1e-10, 1e-11, 1e-12,
        ];
        -(LOWER.iter().position(|&v| x >= v).unwrap_or(11) as i32) - 1
    };
    let mut significand = rounded(x, (5 - e) as u32);
    if significand == 1_000_000 {
        significand = 100_000;
        e += 1;
    }
    if e < -4 {
        number(out, significand, 5, 1, true);
        out.push_str("e-");
        number(out, (-e) as u64, 0, 2, false);
    } else {
        number(out, significand, (5 - e) as u32, 1, true);
    }
}

fn read<'a>(a: &'a PyReadonlyArray1<'_, f64>) -> PyResult<&'a [f64]> {
    if !a.is_c_contiguous() || a.data().align_offset(std::mem::align_of::<f64>()) != 0 {
        return Err(PyValueError::new_err(
            "expected aligned, contiguous angle data",
        ));
    }
    Ok(a.as_slice()?)
}

#[pyfunction]
pub(crate) fn render_angles<'py>(
    py: Python<'py>,
    first: PyReadonlyArray1<'py, f64>,
    second: PyReadonlyArray1<'py, f64>,
    left: Spec,
    right: Spec,
) -> PyResult<Option<Bound<'py, PyList>>> {
    let first = read(&first)?;
    let second = read(&second)?;
    if !(1..=MAX_ROWS).contains(&first.len()) || (!second.is_empty() && first.len() != second.len())
    {
        return Err(PyValueError::new_err("inconsistent angle sizes"));
    }
    let left = Format::new(left)?;
    let right = Format::new(right)?;
    let valid = |x: &f64| *x == 0.0 || (1e-12..=36000.0).contains(&x.abs());
    if !first.iter().chain(second).all(valid) {
        return Ok(None);
    }
    // Keep the GIL while reading the borrowed arrays. No references into
    // the reusable UTF-8 buffer escape PyString::new.
    let mut scratch = String::with_capacity(96);
    let iter = first.iter().enumerate().map(|(i, &angle)| {
        scratch.clear();
        left.append(angle, &mut scratch);
        if !second.is_empty() {
            scratch.push(' ');
            right.append(second[i], &mut scratch);
        }
        PyString::new(py, &scratch)
    });
    Ok(Some(PyList::new(py, iter)?))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ties_and_near_ties() {
        for i in 0..=35999 {
            let tie = (i as f64) + 0.5;
            assert_eq!(rounded(tie, 0), i + (i & 1));
            assert_eq!(rounded(f64::from_bits(tie.to_bits() - 1), 0), i);
            assert_eq!(rounded(f64::from_bits(tie.to_bits() + 1), 0), i + 1);
        }
        assert_eq!(rounded(2.675, 2), 267);
        assert_eq!(rounded(1.125, 2), 112);
        assert_eq!(rounded(1.375, 2), 138);
        assert_eq!(rounded(0.0, 8), 0);
    }

    #[test]
    fn exponents_and_significant_digits() {
        for (x, want) in [
            (1e-12, "1e-12"),
            (0.0, "0"),
            (9.9999999e-5, "0.0001"),
            (1e-4, "0.0001"),
            (0.30000004, "0.3"),
            (5.4321098e-6, "5.43211e-06"),
            (359.999999, "360"),
            (9999.99999, "10000"),
            (12345.5, "12345.5"),
        ] {
            let mut s = String::new();
            general(&mut s, x);
            assert_eq!(s, want);
        }
    }

    #[test]
    fn seconds_carry_and_negative_zero() {
        let opts = Format::new((
            false,
            2,
            3,
            true,
            true,
            (":".into(), ":".into(), String::new()),
            false,
        ))
        .unwrap();
        for (x, want) in [
            (-0.0, "-00:00:00.00"),
            (0.0, "+00:00:00.00"),
            (-0.99999999, "-01:00:00.00"),
            (359.99999999, "+360:00:00.00"),
        ] {
            let mut s = String::new();
            opts.append(x, &mut s);
            assert_eq!(s, want);
        }
    }
}
