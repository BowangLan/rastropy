//! Accurate day splitting and modern UTC/TAI/TT on Astropy's two-part dates.
//! Use live midnight offsets supplied by the caller. No leap table persists.

use numpy::{
    ndarray::IxDyn, IntoPyArray, PyArray1, PyArrayDescrMethods, PyArrayDyn, PyArrayMethods,
    PyReadonlyArrayDyn, PyUntypedArrayMethods,
};
use pyo3::{exceptions::PyValueError, prelude::*};
use std::collections::HashMap;

type Pair<'py> = (Bound<'py, PyArrayDyn<f64>>, Bound<'py, PyArrayDyn<f64>>);
pub(crate) mod arithmetic;
pub(crate) mod julian;

const MAX: usize = 1 << 26;
const TT: f64 = 32.184 / 86400.0;
const MIN_DAY: i32 = 2441319; // 1972 Jan 2 at noon. The preceding day is post-drift.

type ExposurePlan<'py> = (Bound<'py, PyArray1<isize>>, Bound<'py, PyArray1<u16>>);
type Triplet<'py> = (
    Bound<'py, PyArrayDyn<f64>>,
    Bound<'py, PyArrayDyn<f64>>,
    Bound<'py, PyArrayDyn<f64>>,
);

// No arithmetic on the dates. In particular, a sub-day difference far below
// the resolution of a scalar JD can change both the TDB correction and jd2.
fn exposure_map(a: &[f64], b: &[f64]) -> Option<(Vec<isize>, Vec<u16>)> {
    let limit = (a.len() / 4).min(65536);
    let mut index = HashMap::new();
    let mut first = Vec::new();
    let mut labels = Vec::with_capacity(a.len());
    // Cache only verified pairs. An occupied hash slot is never by itself
    // evidence of equality. Collisions go through the canonical map.
    let mut recent = vec![((0_u64, 0_u64), 0_u16); 8192];
    for (i, (&day, &frac)) in a.iter().zip(b).enumerate() {
        let key = (day.to_bits(), frac.to_bits());
        let mixed = key.0.rotate_left(18) ^ key.1;
        let bucket = (mixed.wrapping_mul(0x9e37_79b9_7f4a_7c15) >> 51) as usize;
        let slot = &mut recent[bucket];
        if slot.0 == key && key.0 != 0 {
            labels.push(slot.1);
            continue;
        }
        let label = match index.entry(key) {
            std::collections::hash_map::Entry::Occupied(entry) => *entry.get(),
            std::collections::hash_map::Entry::Vacant(entry) => {
                // Check a pair only on first encounter. Integer tests first,
                // so a signalling NaN never reaches a floating-point check.
                if first.len() == limit
                    || !(2441320.0_f64.to_bits()..=2461405.0_f64.to_bits()).contains(&key.0)
                    || !finite_part(frac)
                    || day != (day as i32) as f64
                    || frac.abs() > 0.5
                {
                    return None;
                }
                // The limit is at most 65536 and is checked before insertion.
                let j = first.len() as u16;
                first.push(i as isize);
                entry.insert(j);
                j
            }
        };
        *slot = (key, label);
        labels.push(label);
    }
    Some((first, labels))
}

/// First occurrence and inverse indices for repeated two-part exposure dates.
#[pyfunction]
pub fn exposure_index<'py>(
    py: Python<'py>,
    a: PyReadonlyArrayDyn<'py, f64>,
    b: PyReadonlyArrayDyn<'py, f64>,
) -> PyResult<Option<ExposurePlan<'py>>> {
    if !checked(&a) || !checked(&b) {
        return Err(PyValueError::new_err(
            "expected aligned native contiguous time arrays",
        ));
    }
    if !shape(&a) || a.shape() != b.shape() {
        return Err(PyValueError::new_err("invalid exposure dimensions"));
    }
    Ok(exposure_map(a.as_slice()?, b.as_slice()?)
        .map(|(first, labels)| (first.into_pyarray(py), labels.into_pyarray(py))))
}

// A label obtained in one time scale is reusable for another only if both
// words agree at *every* row. Offsets and cached scale objects are mutable.
fn same_groups(
    first: &[isize],
    labels: &[u16],
    d: &[f64],
    f: &[f64],
) -> Option<(Vec<f64>, Vec<f64>)> {
    if d.len() != labels.len() || f.len() != labels.len() || !(1..=65536).contains(&first.len()) {
        return None;
    }
    let mut days = Vec::with_capacity(first.len());
    let mut fracs = Vec::with_capacity(first.len());
    for (j, &index) in first.iter().enumerate() {
        let i = usize::try_from(index).ok()?;
        if usize::from(*labels.get(i)?) != j {
            return None;
        }
        let (a, b) = (d[i], f[i]);
        if !finite_part(a)
            || !finite_part(b)
            || !(2441319.0..=2461406.0).contains(&a)
            || a != a.trunc()
            || b.abs() > 0.5
        {
            return None;
        }
        days.push(a);
        fracs.push(b);
    }
    for (i, &label) in labels.iter().enumerate() {
        let j = usize::from(label);
        if days.get(j)?.to_bits() != d[i].to_bits() || fracs[j].to_bits() != f[i].to_bits() {
            return None;
        }
    }
    Some((days, fracs))
}

/// Project another pair of date arrays only when the partition is exact.
#[pyfunction]
pub fn exposure_subset<'py>(
    py: Python<'py>,
    first: PyReadonlyArrayDyn<'py, isize>,
    labels: PyReadonlyArrayDyn<'py, u16>,
    day: PyReadonlyArrayDyn<'py, f64>,
    frac: PyReadonlyArrayDyn<'py, f64>,
) -> PyResult<Option<Pair<'py>>> {
    if !checked(&first) || !checked(&labels) || !checked(&day) || !checked(&frac) {
        return Err(PyValueError::new_err(
            "expected aligned native contiguous exposure arrays",
        ));
    }
    if first.ndim() != 1
        || labels.ndim() != 1
        || !shape(&day)
        || day.shape() != frac.shape()
        || labels.len() != day.len()
    {
        return Err(PyValueError::new_err("invalid exposure subset dimensions"));
    }
    Ok(same_groups(
        first.as_slice()?,
        labels.as_slice()?,
        day.as_slice()?,
        frac.as_slice()?,
    )
    .map(|(d, f)| {
        (
            d.into_pyarray(py).to_dyn().clone(),
            f.into_pyarray(py).to_dyn().clone(),
        )
    }))
}

#[test]
fn additional_scale_checks_every_input_word() {
    let d = [2457000.0; 5];
    let mut f = [0.0, -0.0, -0.0, 0.0, 0.0];
    let first = [0, 1];
    let groups = [0, 1, 1, 0, 0];
    assert_eq!(
        same_groups(&first, &groups, &d, &f).unwrap().1[1].to_bits(),
        (-0.0f64).to_bits()
    );
    for bad in [&[-1, 1], &[5, 1], &[1, 0], &[0, 0]] {
        assert!(same_groups(bad, &groups, &d, &f).is_none());
    }
    assert!(same_groups(&first, &[0, 1, 1, 0, 2], &d, &f).is_none());
    f[4] = -0.0;
    assert!(same_groups(&first, &groups, &d, &f).is_none());
    f[4] = f64::NAN;
    assert!(same_groups(&first, &groups, &d, &f).is_none());
}

/// Scatter all three independent results in a single pass over the labels.
#[pyfunction]
pub fn exposure_values<'py>(
    py: Python<'py>,
    labels: PyReadonlyArrayDyn<'py, u16>,
    day: PyReadonlyArrayDyn<'py, f64>,
    frac: PyReadonlyArrayDyn<'py, f64>,
    delta: PyReadonlyArrayDyn<'py, f64>,
) -> PyResult<Triplet<'py>> {
    if !checked(&labels) || !checked(&day) || !checked(&frac) || !checked(&delta) {
        return Err(PyValueError::new_err(
            "expected aligned native contiguous time arrays",
        ));
    }
    if !shape(&labels)
        || day.ndim() != 1
        || !(1..=65536).contains(&day.len())
        || day.shape() != frac.shape()
        || day.shape() != delta.shape()
    {
        return Err(PyValueError::new_err("invalid exposure dimensions"));
    }
    let (d, f, t) = (day.as_slice()?, frac.as_slice()?, delta.as_slice()?);
    let (x, y) = arrays(py, labels.shape());
    let z = PyArrayDyn::zeros(py, IxDyn(labels.shape()), false);
    {
        let (mut wx, mut wy, mut wz) = (x.readwrite(), y.readwrite(), z.readwrite());
        let (u, v, w) = (wx.as_slice_mut()?, wy.as_slice_mut()?, wz.as_slice_mut()?);
        for (i, &label) in labels.as_slice()?.iter().enumerate() {
            let j = label as usize;
            if j >= d.len() {
                return Err(PyValueError::new_err("exposure index out of range"));
            }
            u[i] = d[j];
            v[i] = f[j];
            w[i] = t[j];
        }
    }
    Ok((x, y, z))
}

#[test]
fn exposure_index_preserves_both_words_and_first_order() {
    let tiny = f64::from_bits(0.125_f64.to_bits() + 1);
    let a = [
        2451545.0, 2451545.0, 2451546.0, 2451545.0, 2451545.0, 2451545.0,
    ]
    .repeat(5);
    let mut b = [0.125, tiny, 0.125, 0.0, -0.0, 0.125].repeat(5);
    let (first, labels) = exposure_map(&a, &b).unwrap();
    assert_eq!(first, [0, 1, 2, 3, 4]);
    assert_eq!(labels, [0, 1, 2, 3, 4, 0].repeat(5));
    *b.last_mut().unwrap() = f64::NAN;
    assert!(exposure_map(&a, &b).is_none());
    assert!(exposure_map(&a[..6], &b[..6]).is_none());
}

fn checked<T: numpy::Element>(a: &PyReadonlyArrayDyn<'_, T>) -> bool {
    a.is_c_contiguous()
        && a.dtype().is_native_byteorder() == Some(true)
        && a.data().align_offset(std::mem::align_of::<T>()) == 0
}

fn shape<T: numpy::Element>(a: &PyReadonlyArrayDyn<'_, T>) -> bool {
    (1..=6).contains(&a.ndim()) && (1..=MAX).contains(&a.len())
}

fn arrays<'py>(py: Python<'py>, shape: &[usize]) -> Pair<'py> {
    (
        PyArrayDyn::zeros(py, IxDyn(shape), false),
        PyArrayDyn::zeros(py, IxDyn(shape), false),
    )
}

#[inline]
fn sum(a: f64, b: f64) -> (f64, f64) {
    let s = a + b;
    let z = s - a;
    (s, (a - (s - z)) + (b - z))
}

// Nearest-even with the sign of a zero result, for |x| < 2^44 in this kernel.
#[inline]
pub(crate) fn nearest(x: f64) -> f64 {
    const BIAS: f64 = 4503599627370496.0;
    ((x.abs() + BIAS) - BIAS).copysign(x)
}

#[inline]
pub(crate) fn split_day<const DIV: u32>(a: f64, b: f64) -> (f64, f64) {
    let (s, e) = sum(a, b);
    let (s, e) = if DIV == 0 {
        (s, e)
    } else {
        // All accepted divisors have an exactly representable high part
        // and zero low part. Preserve the order of the quotient corrections.
        let d = DIV as f64;
        let q = s / d;
        let c = 134217729.0 * q;
        let high = c - (c - q);
        let product = q * d;
        let low = (q - high) * 0.0 - ((product - high * d - (q - high) * d) - high * 0.0);
        let (r, tail) = sum(s, -product);
        sum(q, (r + ((tail + e) - low)) / d)
    };
    finish_day(s, e)
}

#[inline]
fn finish_day(s: f64, e: f64) -> (f64, f64) {
    let day = nearest(s);
    let (r, tail) = sum(s - day, e);
    let adjust = if (r == 0.5 && tail > 0.0) || (r == -0.5 && tail < 0.0) {
        nearest(r + 2.0 * tail)
    } else {
        nearest(r)
    };
    let day = day + adjust;
    (day, (s - day) + e)
}

#[inline]
pub(crate) fn finite_part(x: f64) -> bool {
    // Bound the exponent without inspecting a possible signalling NaN as a float.
    let bits = x.to_bits() & 0x7fff_ffff_ffff_ffff;
    bits == 0 || ((823_u64 << 52)..(1066_u64 << 52)).contains(&bits)
}

const MJD_ZERO: f64 = 2400000.5;

// For positive x in this range all integer and half-integer operands below
// are exactly representable. The subtraction is within Sterbenz's bounds.
// At integral MJD the adjacent Julian noons are tied, so pick the even one.
#[inline]
fn single_mjd(x: f64) -> (f64, f64) {
    let k = x as u32;
    let upper = (x != k as f64) | (k & 1 != 0);
    let n = (k + u32::from(upper)) as f64;
    (n + 2400000.0, x - (n - 0.5))
}

/// Normalize a one-column MJD vector without full-size intermediate arrays.
#[pyfunction]
pub fn mjd_parts<'py>(
    py: Python<'py>,
    a: PyReadonlyArrayDyn<'py, f64>,
) -> PyResult<Option<Pair<'py>>> {
    if !checked(&a) || !shape(&a) {
        return Err(PyValueError::new_err(
            "expected aligned native contiguous MJD array",
        ));
    }
    if !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(None);
    }
    let out = arrays(py, a.shape());
    {
        let (mut x, mut y) = (out.0.readwrite(), out.1.readwrite());
        let (x, y) = (x.as_slice_mut()?, y.as_slice_mut()?);
        for (i, &v) in a.as_slice()?.iter().enumerate() {
            if !(1.0_f64.to_bits()..=1073741824.0_f64.to_bits()).contains(&v.to_bits()) {
                return Ok(None);
            }
            (x[i], y[i]) = single_mjd(v);
        }
    }
    Ok(Some(out))
}

/// Materialize ordinary MJD without the intermediate offset array. Keep
/// the subtraction before the final addition exactly as in TimeMJD.
#[pyfunction]
pub fn mjd_values<'py>(
    py: Python<'py>,
    a: PyReadonlyArrayDyn<'py, f64>,
    b: PyReadonlyArrayDyn<'py, f64>,
) -> PyResult<Option<Bound<'py, PyArrayDyn<f64>>>> {
    if !checked(&a) || !checked(&b) || !shape(&a) || a.shape() != b.shape() {
        return Err(PyValueError::new_err(
            "expected aligned native contiguous matching MJD arrays",
        ));
    }
    if !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(None);
    }
    let out = PyArrayDyn::zeros(py, IxDyn(a.shape()), false);
    {
        let mut dst = out.readwrite();
        for ((slot, &day), &frac) in dst
            .as_slice_mut()?
            .iter_mut()
            .zip(a.as_slice()?)
            .zip(b.as_slice()?)
        {
            if !finite_part(day) || !finite_part(frac) {
                return Ok(None);
            }
            *slot = (day - MJD_ZERO) + frac;
        }
    }
    Ok(Some(out))
}

#[test]
fn direct_mjd_matches_both_roundings() {
    for k in [
        1, 2, 3, 35, 4095, 4096, 57754, 65535, 65536, 1073741823, 1073741824,
    ] {
        for delta in [0., 0.125, 0.5, 0.875] {
            let bits = (k as f64 + delta).to_bits();
            for n in (bits - 1)..=(bits + 1) {
                let v = f64::from_bits(n);
                if !(1.0..=1073741824.0).contains(&v) {
                    continue;
                }
                let (a, b) = split_day::<0>(v, 0.0);
                let (c, d) = split_day::<0>(a + MJD_ZERO, b);
                let (e, f) = single_mjd(v);
                assert_eq!((c.to_bits(), d.to_bits()), (e.to_bits(), f.to_bits()));
            }
        }
    }
}

fn parts<const DIV: u32>(a: &[f64], b: &[f64], days: &mut [f64], subs: &mut [f64]) -> bool {
    let scalar = b.len() == 1;
    for (i, &x) in a.iter().enumerate() {
        let y = b[if scalar { 0 } else { i }];
        if !finite_part(x) || !finite_part(y) {
            return false;
        }
        (days[i], subs[i]) = split_day::<DIV>(x, y);
    }
    true
}

#[pyfunction]
pub fn day_parts<'py>(
    py: Python<'py>,
    a: PyReadonlyArrayDyn<'py, f64>,
    b: PyReadonlyArrayDyn<'py, f64>,
    divisor: u32,
) -> PyResult<Option<Pair<'py>>> {
    if !checked(&a) || !checked(&b) {
        return Err(PyValueError::new_err(
            "expected aligned native contiguous time arrays",
        ));
    }
    if (a.ndim() != 0 && !shape(&a)) || !(b.shape() == a.shape() || b.ndim() == 0) {
        return Err(PyValueError::new_err("invalid day-part dimensions"));
    }
    if !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(None);
    }
    let out = arrays(py, a.shape());
    let ok = {
        let (mut x, mut y) = (out.0.readwrite(), out.1.readwrite());
        let (a, b) = (a.as_slice()?, b.as_slice()?);
        let (x, y) = (x.as_slice_mut()?, y.as_slice_mut()?);
        match divisor {
            0 => parts::<0>(a, b, x, y),
            1 => parts::<1>(a, b, x, y),
            86400 => parts::<86400>(a, b, x, y),
            _ => return Err(PyValueError::new_err("invalid day divisor")),
        }
    };
    Ok(ok.then_some(out))
}

// Astropy converts an unscaled duration Quantity to days, constructs
// TimeDeltaJD (normalizing AGAIN with divisor 1), combines both halves,
// and normalizes the output. Preserve all three rounding boundaries.
#[inline]
fn offset_day<const D: u32>(origin: (f64, f64), x: f64, subtract: bool) -> (f64, f64) {
    let (whole, part) = split_day::<D>(x, 0.0);
    let (whole, part) = split_day::<1>(whole, part);
    combine_offset(origin, (whole, part), subtract)
}

#[inline]
fn combine_offset(origin: (f64, f64), (whole, part): (f64, f64), subtract: bool) -> (f64, f64) {
    if subtract {
        split_day::<0>(origin.0 - whole, origin.1 - part)
    } else {
        split_day::<0>(origin.0 + whole, origin.1 + part)
    }
}

fn offsets<const D: u32>(
    origin: (f64, f64),
    raw: &[u64],
    swapped: bool,
    subtract: bool,
    days: &mut [f64],
    parts: &mut [f64],
) {
    for ((&bits, day), part) in raw.iter().zip(days).zip(parts) {
        let x = f64::from_bits(if swapped { bits.swap_bytes() } else { bits });
        (*day, *part) = offset_day::<D>(origin, x, subtract);
    }
}

/// Interpret raw binary64 durations in either byte order. The origin is
/// scalar. No conversion between time scales or changes to the input.
#[pyfunction]
pub fn epoch_offsets<'py>(
    py: Python<'py>,
    raw: PyReadonlyArrayDyn<'py, u64>,
    origin: (f64, f64),
    divisor: u32,
    swapped: bool,
    subtract: bool,
) -> PyResult<Option<Pair<'py>>> {
    if !checked(&raw) || !shape(&raw) {
        return Err(PyValueError::new_err(
            "expected aligned native contiguous epoch offset array",
        ));
    }
    if !matches!(divisor, 0 | 24 | 1440 | 86400 | 86400000) {
        return Err(PyValueError::new_err("unsupported epoch divisor"));
    }
    if !crate::short_stack_mad::short_stack_fp_supported()
        || !finite_part(origin.0)
        || !finite_part(origin.1)
        || origin.0.abs() >= 2147483648.0
        || origin.1.abs() > 0.5
    {
        return Ok(None);
    }
    // Reject the entire array before arithmetic, including signalling NaNs.
    let bits = raw.as_slice()?;
    if bits
        .iter()
        .any(|&v| !finite_part(f64::from_bits(if swapped { v.swap_bytes() } else { v })))
    {
        return Ok(None);
    }
    let out = arrays(py, raw.shape());
    {
        let (mut a, mut b) = (out.0.readwrite(), out.1.readwrite());
        let (a, b) = (a.as_slice_mut()?, b.as_slice_mut()?);
        match divisor {
            0 => offsets::<0>(origin, bits, swapped, subtract, a, b),
            24 => offsets::<24>(origin, bits, swapped, subtract, a, b),
            1440 => offsets::<1440>(origin, bits, swapped, subtract, a, b),
            86400 => offsets::<86400>(origin, bits, swapped, subtract, a, b),
            86400000 => offsets::<86400000>(origin, bits, swapped, subtract, a, b),
            _ => unreachable!(),
        }
    }
    Ok(Some(out))
}

// A scalar, a matching array or a column of epochs by a row of offsets.
// No general strides are accepted. NumPy owns both independent outputs.
fn grid_shape(epochs: &[usize], offsets: &[usize]) -> Option<Vec<usize>> {
    let shape = if epochs.is_empty() || epochs == offsets {
        offsets.to_vec()
    } else if offsets.is_empty() {
        epochs.to_vec()
    } else if let ([n, 1], [k]) = (epochs, offsets) {
        vec![*n, *k]
    } else {
        return None;
    };
    let size = shape.iter().try_fold(1_usize, |s, &n| s.checked_mul(n))?;
    (shape.len() <= 6 && (1..=MAX).contains(&size)).then_some(shape)
}

struct Shifts<'a> {
    epochs: (&'a [f64], &'a [f64]),
    raw: &'a [u64],
    swapped: bool,
    subtract: bool,
}

impl Shifts<'_> {
    #[inline]
    fn duration(&self, i: usize) -> f64 {
        let v = self.raw[i];
        f64::from_bits(if self.swapped { v.swap_bytes() } else { v })
    }

    fn apply<const D: u32>(&self, days: &mut [f64], parts: &mut [f64]) {
        let (a, b) = self.epochs;
        if a.len() == 1 {
            return offsets::<D>(
                (a[0], b[0]),
                self.raw,
                self.swapped,
                self.subtract,
                days,
                parts,
            );
        }
        if self.raw.len() == 1 {
            // Reuse only the duration. Each epoch still gets its own
            // two-word addition and final nearest-even normalization.
            let (d, f) = split_day::<D>(self.duration(0), 0.0);
            let (d, f) = split_day::<1>(d, f);
            for i in 0..a.len() {
                (days[i], parts[i]) = if self.subtract {
                    split_day::<0>(a[i] - d, b[i] - f)
                } else {
                    split_day::<0>(a[i] + d, b[i] + f)
                };
            }
        } else if self.raw.len() == days.len() {
            for i in 0..a.len() {
                (days[i], parts[i]) =
                    offset_day::<D>((a[i], b[i]), self.duration(i), self.subtract);
            }
        } else {
            // Every epoch uses the same row of durations. Store their
            // TimeDeltaJD pairs in row zero of our private output until
            // the other rows are complete. No extra width-sized allocation.
            let width = self.raw.len();
            let (whole, rest) = days.split_at_mut(width);
            let (fraction, more) = parts.split_at_mut(width);
            for j in 0..width {
                let (d, f) = split_day::<D>(self.duration(j), 0.0);
                (whole[j], fraction[j]) = split_day::<1>(d, f);
            }
            for ((&day, &part), (row, tail)) in a[1..].iter().zip(&b[1..]).zip(
                rest.chunks_exact_mut(width)
                    .zip(more.chunks_exact_mut(width)),
            ) {
                for j in 0..width {
                    (row[j], tail[j]) =
                        combine_offset((day, part), (whole[j], fraction[j]), self.subtract);
                }
            }
            for j in 0..width {
                (whole[j], fraction[j]) =
                    combine_offset((a[0], b[0]), (whole[j], fraction[j]), self.subtract);
            }
        }
    }
}

/// Apply a duration to normalized Julian dates on a continuous scale.
/// UTC conversion and all warning decisions are owned by the caller.
#[pyfunction]
pub fn shift_epochs<'py>(
    py: Python<'py>,
    jd1: PyReadonlyArrayDyn<'py, f64>,
    jd2: PyReadonlyArrayDyn<'py, f64>,
    raw: PyReadonlyArrayDyn<'py, u64>,
    divisor: u32,
    swapped: bool,
    subtract: bool,
) -> PyResult<Option<Pair<'py>>> {
    if !checked(&jd1) || !checked(&jd2) || !checked(&raw) {
        return Err(PyValueError::new_err(
            "expected aligned native contiguous Julian date and duration buffers",
        ));
    }
    if jd1.shape() != jd2.shape() {
        return Err(PyValueError::new_err("different Julian part dimensions"));
    }
    let Some(shape) = grid_shape(jd1.shape(), raw.shape()) else {
        return Err(PyValueError::new_err("unsupported epoch grid dimensions"));
    };
    if !matches!(divisor, 0 | 24 | 1440 | 86400 | 86400000) {
        return Err(PyValueError::new_err("unsupported epoch divisor"));
    }
    let (a, b) = (jd1.as_slice()?, jd2.as_slice()?);
    let shifts = Shifts {
        epochs: (a, b),
        raw: raw.as_slice()?,
        swapped,
        subtract,
    };
    if !crate::short_stack_mad::short_stack_fp_supported()
        || a.iter().zip(b).any(|(&d, &f)| {
            !finite_part(d) || !finite_part(f) || d.abs() >= 2147483648.0 || f.abs() > 0.5
        })
        || (0..shifts.raw.len()).any(|k| !finite_part(shifts.duration(k)))
    {
        return Ok(None);
    }
    let out = arrays(py, &shape);
    {
        let (mut x, mut y) = (out.0.readwrite(), out.1.readwrite());
        let (x, y) = (x.as_slice_mut()?, y.as_slice_mut()?);
        match divisor {
            0 => shifts.apply::<0>(x, y),
            24 => shifts.apply::<24>(x, y),
            1440 => shifts.apply::<1440>(x, y),
            86400 => shifts.apply::<86400>(x, y),
            86400000 => shifts.apply::<86400000>(x, y),
            _ => unreachable!(),
        }
    }
    Ok(Some(out))
}

#[test]
fn shift_grid_dimensions_and_stages() {
    assert_eq!(grid_shape(&[], &[]), Some(vec![]));
    assert_eq!(grid_shape(&[3, 1], &[2]), Some(vec![3, 2]));
    assert_eq!(grid_shape(&[2], &[2]), Some(vec![2]));
    for (a, b) in [
        (&[2][..], &[3][..]),
        (&[0, 1], &[2]),
        (&[MAX, 1], &[2]),
        (&[usize::MAX, 1], &[2]),
        (&[2; 7], &[]),
    ] {
        assert!(grid_shape(a, b).is_none());
    }
    let a = [2457754., 2457755., 2457756.];
    let b = [0.5, -0.5, -0.0];
    for subtract in [false, true] {
        for swapped in [false, true] {
            for n in 1..=3 {
                let seconds = [1.0_f64, -86400.0, -0.0];
                let raw = seconds.map(|v| {
                    if swapped {
                        v.to_bits().swap_bytes()
                    } else {
                        v.to_bits()
                    }
                });
                let shifts = Shifts {
                    epochs: (&a, &b),
                    raw: &raw[..n],
                    swapped,
                    subtract,
                };
                let mut day = vec![0.; if n == 2 { 6 } else { 3 }];
                let mut frac = day.clone();
                shifts.apply::<86400>(&mut day, &mut frac);
                for i in 0..day.len() {
                    let row = if n == 2 { i / n } else { i };
                    let expected = offset_day::<86400>((a[row], b[row]), seconds[i % n], subtract);
                    assert_eq!(day[i].to_bits(), expected.0.to_bits());
                    assert_eq!(frac[i].to_bits(), expected.1.to_bits());
                }
            }
        }
    }
}

#[test]
fn repeated_grid_durations_match_independent_shifts() {
    fn check<const D: u32>() {
        let values = [
            -0.0_f64,
            0.0,
            -86400.,
            0.001,
            43200.,
            -0.5,
            f64::from_bits(1.0_f64.to_bits() + 1),
            3.1e8,
        ];
        for width in [2, 3, 4, 7, 67, 4097] {
            for n in [2, 3, 11] {
                let a: Vec<_> = (0..n).map(|i| 2457754. + i as f64).collect();
                let b: Vec<_> = (0..n).map(|i| [-0.5, 0.5, -0.0, 0.11][i % 4]).collect();
                for swapped in [false, true] {
                    let raw: Vec<_> = values
                        .iter()
                        .cycle()
                        .take(width)
                        .map(|v| {
                            let bits = v.to_bits();
                            if swapped {
                                bits.swap_bytes()
                            } else {
                                bits
                            }
                        })
                        .collect();
                    for subtract in [false, true] {
                        let shifts = Shifts {
                            epochs: (&a, &b),
                            raw: &raw,
                            swapped,
                            subtract,
                        };
                        let mut day = vec![f64::NAN; n * width];
                        let mut part = day.clone();
                        shifts.apply::<D>(&mut day, &mut part);
                        for p in 0..day.len() {
                            let i = p / width;
                            let duration = values[p % width % values.len()];
                            let expected = offset_day::<D>((a[i], b[i]), duration, subtract);
                            assert_eq!(day[p].to_bits(), expected.0.to_bits());
                            assert_eq!(part[p].to_bits(), expected.1.to_bits());
                        }
                    }
                }
            }
        }
    }
    check::<0>();
    check::<24>();
    check::<1440>();
    check::<86400>();
    check::<86400000>();
}

#[derive(Clone, Copy)]
struct Midnight {
    offset: f64,
    rate: f64,
}

fn table(seconds: &[f64]) -> Option<Vec<Midnight>> {
    if seconds.len() < 4
        || seconds.len() > 32772
        || seconds
            .iter()
            .any(|&s| !(0.0..=128.0).contains(&s) || s.fract() != 0.0)
    {
        return None;
    }
    seconds
        .windows(2)
        .map(|pair| {
            let step = pair[1] - pair[0];
            (step.abs() <= 1.0).then_some(Midnight {
                offset: pair[0] / 86400.0,
                rate: (86400.0 + step) / 86400.0,
            })
        })
        .collect()
}

// With an integral first part the UTC clock starts at noon minus 1/2 day.
// Keep the rounding to the next midnight just below +1/2, and do not
// rewrite (fraction + offset) - 1/2 as fraction - 1/2 + offset.
#[inline]
fn atomic(days: &[Midnight], i: usize, u: f64) -> f64 {
    let (k, start, f) = if u < -0.5 {
        (i - 1, -1.5, (u + 1.0) + 0.5)
    } else if u >= 0.5 {
        (i + 1, 0.5, u - 0.5)
    } else {
        let f = 0.5 + u;
        if f == 1.0 {
            (i + 1, 0.5, 0.0)
        } else {
            (i, -0.5, f)
        }
    };
    let day = days[k];
    start + (f * day.rate + day.offset)
}

#[inline]
fn universal(days: &[Midnight], i: usize, a: f64) -> f64 {
    let mut u = a;
    for _ in 0..3 {
        let predicted = atomic(days, i, u);
        u = (u + 0.0) + (a - predicted);
    }
    u
}

#[inline]
fn normalize(n: i32, f: f64) -> (f64, f64) {
    // Only one carry is possible. A half-day ties to the even Julian day.
    let carry = if f.abs() > 0.5 || (f.abs() == 0.5 && n & 1 != 0) {
        1.0_f64.copysign(f)
    } else {
        0.0
    };
    (n as f64 + carry, (f - carry) + 0.0)
}

fn scales<const FROM: u8, const TO: u8>(
    (offsets, first): (&[Midnight], i32),
    a: &[f64],
    b: &[f64],
    days: &mut [f64],
    subs: &mut [f64],
) -> bool {
    for (r, (&day, &f)) in a.iter().zip(b).enumerate() {
        let n = day as i32;
        let valid = (MIN_DAY..=2500000).contains(&n) && day == n as f64 && f.abs() <= 0.5;
        if !valid {
            return false;
        }
        let mut value = f;
        if FROM == 0 || TO == 0 {
            let i = (n - first) as usize;
            if i == 0 || i >= offsets.len() - 1 {
                return false;
            }
            if FROM == 0 {
                value = atomic(offsets, i, f);
            } else {
                let tai = if FROM == 2 { f - TT } else { f };
                value = universal(offsets, i, tai);
            }
        } else if FROM == 2 {
            value -= TT;
        }
        if TO == 2 {
            value += TT;
        }
        (days[r], subs[r]) = normalize(n, value);
    }
    true
}

#[pyfunction]
pub fn time_scale<'py>(
    py: Python<'py>,
    jd1: PyReadonlyArrayDyn<'py, f64>,
    jd2: PyReadonlyArrayDyn<'py, f64>,
    first: i32,
    seconds: PyReadonlyArrayDyn<'py, f64>,
    route: &str,
) -> PyResult<Option<Pair<'py>>> {
    if !checked(&jd1) || !checked(&jd2) || !checked(&seconds) {
        return Err(PyValueError::new_err(
            "expected aligned native contiguous time arrays",
        ));
    }
    if !shape(&jd1) || jd1.shape() != jd2.shape() || seconds.ndim() != 1 {
        return Err(PyValueError::new_err("invalid time-scale dimensions"));
    }
    if !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(None);
    }
    let offsets = if matches!(route, "taitt" | "tttai") {
        Vec::new()
    } else {
        if !(MIN_DAY - 1..=2500000).contains(&first) {
            return Ok(None);
        }
        let Some(values) = table(seconds.as_slice()?) else {
            return Ok(None);
        };
        values
    };
    let out = arrays(py, jd1.shape());
    let ok = {
        let (mut x, mut y) = (out.0.readwrite(), out.1.readwrite());
        let (a, b) = (jd1.as_slice()?, jd2.as_slice()?);
        let (x, y) = (x.as_slice_mut()?, y.as_slice_mut()?);
        let cal = (offsets.as_slice(), first);
        match route {
            "utctai" => scales::<0, 1>(cal, a, b, x, y),
            "utctt" => scales::<0, 2>(cal, a, b, x, y),
            "taiutc" => scales::<1, 0>(cal, a, b, x, y),
            "ttutc" => scales::<2, 0>(cal, a, b, x, y),
            "taitt" => scales::<1, 2>(cal, a, b, x, y),
            "tttai" => scales::<2, 1>(cal, a, b, x, y),
            _ => return Err(PyValueError::new_err("invalid time scale")),
        }
    };
    Ok(ok.then_some(out))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn midnights_and_leaps() {
        let values = table(&[36.0, 36.0, 37.0, 37.0]).unwrap();
        assert_eq!(atomic(&values, 1, -0.5), -0.5 + 36.0 / 86400.0);
        assert_eq!(atomic(&values, 1, 0.5), 0.5 + 37.0 / 86400.0);
        assert_eq!(
            atomic(&values, 1, f64::from_bits(0.5_f64.to_bits() - 1)),
            0.5 + 37.0 / 86400.0
        );
        assert_eq!(
            atomic(&values, 1, 0.0),
            (0.5 * (86401.0 / 86400.0) + 36.0 / 86400.0) - 0.5
        );
        assert!(table(&[35., 36., 39., 39.]).is_none());
        assert!(table(&[36., 36., f64::NAN, 37.]).is_none());
    }

    #[test]
    fn carries_match_general_split() {
        for i in 2441319..2441344 {
            for f in [-0.51, -0.5, -0.0, 0.0, 1e-15, 0.5, 0.51] {
                assert_eq!(normalize(i, f), split_day::<0>(i as f64, f));
            }
        }
        assert_eq!(nearest(-0.5).to_bits(), (-0.0_f64).to_bits());
        assert_eq!(nearest(1.5), 2.0);
        assert_eq!(nearest(2.5), 2.0);
    }

    #[test]
    fn rejects_incomplete_calendar() {
        let dates = table(&[36., 36., 37., 37.]).unwrap();
        for day in [
            2441318.,
            2441319.,
            2441321.,
            2441322.,
            f64::INFINITY,
            2441320.25,
        ] {
            assert!(!scales::<0, 1>(
                (&dates, 2441319),
                &[day],
                &[0.],
                &mut [0.],
                &mut [0.]
            ));
        }
    }
}

#[cfg(test)]
mod offset_tests {
    use super::*;

    #[test]
    fn days_seconds_and_both_orders_agree_at_half_days() {
        let origin = (2451545., 0.);
        let raw = [43200.0_f64, 86400., -43200., -86400.].map(f64::to_bits);
        for swapped in [false, true] {
            let input = if swapped {
                raw.map(u64::swap_bytes)
            } else {
                raw
            };
            for sub in [false, true] {
                let mut days = [0.; 4];
                let mut parts = [0.; 4];
                offsets::<86400>(origin, &input, swapped, sub, &mut days, &mut parts);
                for i in 0..4 {
                    let d = f64::from_bits(raw[i]) / 86400.;
                    let expected = origin.0 + if sub { -d } else { d };
                    assert_eq!(days[i] + parts[i], expected);
                    assert_eq!((days[i], parts[i]), offset_day::<0>(origin, d, sub));
                    if parts[i].abs() == 0.5 {
                        assert_eq!(days[i] % 2., 0.);
                    }
                }
            }
        }
    }

    #[test]
    fn offset_divisors_have_zero_low_part() {
        for divisor in [1., 24., 1440., 86400., 86400000.] {
            let c = divisor * 134217729.;
            assert_eq!(c - (c - divisor), divisor);
        }
    }
}
