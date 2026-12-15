//! Index two-part dates across an observing run, without summing or
//! rounding either part. ERFA itself evaluates each newly encountered pair.
use numpy::{
    IntoPyArray, PyArray1, PyArrayDescrMethods, PyArrayMethods, PyReadonlyArray1,
    PyUntypedArrayMethods,
};
use pyo3::{exceptions::PyValueError, prelude::*};
use std::collections::HashMap;

const LIMIT: usize = 65536;
const ROWS: usize = 4194304;
type Plan<'py> = (Bound<'py, PyArray1<isize>>, Bound<'py, PyArray1<i32>>);
type Labels = HashMap<(u64, u64), i32>;

fn valid((day, part): (u64, u64)) -> bool {
    // Integral Julian noon, comfortably inside EPV00's 1900-2100 range.
    // The bit tests also reject infinities and NaNs without arithmetic.
    let magnitude = part & 0x7fff_ffff_ffff_ffff;
    (2415386.0_f64.to_bits()..=2487703.0_f64.to_bits()).contains(&day)
        && day & ((1u64 << 31) - 1) == 0
        && (magnitude == 0
            || (f64::MIN_POSITIVE.to_bits()..=0.5_f64.to_bits()).contains(&magnitude))
}

fn index(
    day: &[f64],
    part: &[f64],
    prev_day: &[f64],
    prev_part: &[f64],
) -> Option<(Vec<isize>, Vec<i32>)> {
    if day.len() != part.len()
        || !(1..=ROWS).contains(&day.len())
        || prev_day.len() != prev_part.len()
        || prev_day.len() > LIMIT
    {
        return None;
    }
    let mut keys = HashMap::with_capacity(prev_day.len() + day.len().min(256));
    for (row, (&d, &p)) in prev_day.iter().zip(prev_part).enumerate() {
        let key = (d.to_bits(), p.to_bits());
        if !valid(key) || keys.insert(key, row as i32).is_some() {
            return None;
        }
    }
    append(&mut keys, day, part)
}

// Labels describe the union even if only new dates fit in the next table.
// Never retain a partially indexed request after a late rejection.
fn append(keys: &mut Labels, day: &[f64], part: &[f64]) -> Option<(Vec<isize>, Vec<i32>)> {
    if day.len() != part.len() || !(1..=ROWS).contains(&day.len()) {
        return None;
    }
    let offset = keys.len();
    let mut first: Vec<isize> = Vec::new();
    let mut labels = Vec::with_capacity(day.len());
    // An ordinary survey table can be sorted by sky position rather than
    // by exposure. A small direct-mapped front end saves repeated hashing.
    let mut recent = vec![((0u64, 0u64), 0i32); day.len().min(4096).next_power_of_two()];
    let shift = 64 - recent.len().trailing_zeros();
    for (row, (&d, &p)) in day.iter().zip(part).enumerate() {
        let key = (d.to_bits(), p.to_bits());
        let hashed = (key.0.rotate_left(18) ^ key.1).wrapping_mul(0x9e37_79b9_7f4a_7c15);
        let bucket = if shift == 64 { 0 } else { hashed >> shift };
        let slot = &mut recent[bucket as usize];
        // Zero can never be a valid noon. Compare both words on every hit.
        if key.0 != 0 && slot.0 == key {
            labels.push(slot.1);
            continue;
        }
        let label = match keys.entry(key) {
            std::collections::hash_map::Entry::Occupied(entry) => *entry.get(),
            std::collections::hash_map::Entry::Vacant(entry) => {
                if first.len() == LIMIT || !valid(key) {
                    for &i in &first {
                        let i = i as usize;
                        keys.remove(&(day[i].to_bits(), part[i].to_bits()));
                    }
                    return None;
                }
                let label = (offset + first.len()) as i32;
                first.push(row as isize);
                entry.insert(label);
                label
            }
        };
        *slot = (key, label);
        labels.push(label);
    }
    if keys.len() > LIMIT {
        keys.clear();
        for (label, &i) in first.iter().enumerate() {
            let i = i as usize;
            keys.insert((day[i].to_bits(), part[i].to_bits()), label as i32);
        }
    }
    Some((first, labels))
}

fn check_array(a: &PyReadonlyArray1<'_, f64>) -> PyResult<()> {
    if !a.is_c_contiguous()
        || a.dtype().is_native_byteorder() != Some(true)
        || a.data().align_offset(std::mem::align_of::<f64>()) != 0
    {
        return Err(PyValueError::new_err(
            "expected aligned native contiguous f64 dates",
        ));
    }
    Ok(())
}

/// One owned exact-key map per ERFA routine in a synchronous observing scope.
#[pyclass(module = "rastropy._native")]
#[derive(Default)]
pub struct EpochIndex {
    keys: Labels,
}

#[pymethods]
impl EpochIndex {
    #[new]
    fn new() -> Self {
        Self::default()
    }

    #[getter]
    fn size(&self) -> usize {
        self.keys.len()
    }

    fn extend<'py>(
        &mut self,
        py: Python<'py>,
        day: PyReadonlyArray1<'py, f64>,
        part: PyReadonlyArray1<'py, f64>,
    ) -> PyResult<Option<Plan<'py>>> {
        check_array(&day)?;
        check_array(&part)?;
        Ok(append(&mut self.keys, day.as_slice()?, part.as_slice()?)
            .map(|(first, labels)| (first.into_pyarray(py), labels.into_pyarray(py))))
    }
}

#[pyfunction]
pub fn epoch_rows<'py>(
    py: Python<'py>,
    day: PyReadonlyArray1<'py, f64>,
    part: PyReadonlyArray1<'py, f64>,
    prev_day: PyReadonlyArray1<'py, f64>,
    prev_part: PyReadonlyArray1<'py, f64>,
) -> PyResult<Option<Plan<'py>>> {
    for a in [&day, &part, &prev_day, &prev_part] {
        check_array(a)?;
    }
    Ok(index(
        day.as_slice()?,
        part.as_slice()?,
        prev_day.as_slice()?,
        prev_part.as_slice()?,
    )
    .map(|(first, labels)| (first.into_pyarray(py), labels.into_pyarray(py))))
}

#[test]
fn word_identity_with_previous_rows() {
    let day = 2451545.;
    let near = f64::from_bits(0.125f64.to_bits() + 1);
    let (first, labels) = index(
        &[day; 6],
        &[near, 0., -0., near, 0.125, -0.],
        &[day, day],
        &[0.125, 0.],
    )
    .unwrap();
    assert_eq!(first, [0, 2]);
    assert_eq!(labels, [2, 1, 3, 2, 0, 3]);
    assert!(index(&[day], &[0.], &[day, day], &[0., 0.]).is_none());
    assert!(index(&[day], &[0.], &[], &[0.]).is_none());
    assert_eq!(index(&[day], &[0.], &[], &[]).unwrap().1, [0]);
}

#[test]
fn individual_word_guards() {
    for d in [
        0.,
        -0.,
        2415385.,
        2487704.,
        2451545.5,
        f64::NAN,
        f64::INFINITY,
    ] {
        assert!(index(&[d], &[0.], &[], &[]).is_none());
    }
    for d in [2415386., 2487703.] {
        for p in [-0.5, 0.5, -0., 0., f64::MIN_POSITIVE] {
            assert!(valid((f64::to_bits(d), p.to_bits())));
        }
        for p in [
            0.500001,
            -0.500001,
            f64::from_bits(1),
            f64::from_bits(0x7ff0000000000001),
            f64::NAN,
            f64::INFINITY,
        ] {
            assert!(!valid((f64::to_bits(d), p.to_bits())));
        }
    }
}

#[test]
fn exhaustive_small_orderings() {
    let day = 2451545.;
    let values = [0., -0., 0.125, 0.25];
    for mut code in 0..4096usize {
        let mut original = Vec::new();
        for _ in 0..6 {
            original.push(values[code % 4]);
            code /= 4;
        }
        for retained in 0..=4 {
            let prior = &values[..retained];
            let (first, labels) =
                index(&[day; 6], &original, &[day; 4][..retained], prior).unwrap();
            let mut expected = prior.to_vec();
            let mut added = Vec::new();
            for (i, x) in original.iter().enumerate() {
                let pos = expected
                    .iter()
                    .position(|y| y.to_bits() == x.to_bits())
                    .unwrap_or_else(|| {
                        expected.push(*x);
                        added.push(i as isize);
                        expected.len() - 1
                    });
                assert_eq!(labels[i], pos as i32);
            }
            assert_eq!(first, added);
        }
    }
}

#[test]
fn full_label_range_and_collisions() {
    let mut v: Vec<_> = (0..LIMIT)
        .map(|i| f64::from_bits(0.125f64.to_bits() + i as u64))
        .collect();
    let day = vec![2451545.; LIMIT + 1];
    let new: Vec<_> = v.iter().map(|x| -x).collect();
    let (first, labels) = index(&day[..LIMIT], &new, &day[..LIMIT], &v).unwrap();
    assert_eq!(first.len(), LIMIT);
    assert_eq!(labels[LIMIT - 1], (2 * LIMIT - 1) as i32);
    v.push(-0.125);
    assert!(index(&day, &v, &[], &[]).is_none());
}

#[test]
fn persistent_small_histories() {
    let options = [0.0f64, -0.0, 0.125, 0.25, f64::NAN];
    let noon = 2451545.0f64;
    // Include rejected prefixes and suffixes, mixed hits and late bad keys.
    for mut code in 0..5usize.pow(6) {
        let mut keys = Labels::new();
        let mut expected = Vec::new();
        for _ in 0..3 {
            let pair = [options[code % 5], options[code / 5 % 5]];
            code /= 25;
            let output = append(&mut keys, &[noon; 2], &pair);
            if pair.iter().any(|x| x.is_nan()) {
                assert!(output.is_none());
            } else {
                let (first, labels) = output.unwrap();
                let mut added = Vec::new();
                for (i, value) in pair.into_iter().enumerate() {
                    let bits = value.to_bits();
                    let label = expected.iter().position(|x| *x == bits).unwrap_or_else(|| {
                        added.push(i as isize);
                        expected.push(bits);
                        expected.len() - 1
                    });
                    assert_eq!(labels[i], label as i32);
                }
                assert_eq!(first, added);
            }
            assert_eq!(keys.len(), expected.len());
            for (i, &bits) in expected.iter().enumerate() {
                assert_eq!(keys[&(noon.to_bits(), bits)], i as i32);
            }
        }
    }
}

#[test]
fn overflow_labels_and_failed_extension() {
    let d = vec![2451545.; LIMIT + 1];
    let parts: Vec<_> = (0..=LIMIT).map(|i| (i as f64) / 262144.).collect();
    let mut keys = Labels::new();
    append(&mut keys, &d[..LIMIT], &parts[..LIMIT]).unwrap();
    let before = keys.clone();
    let negative: Vec<_> = parts.iter().map(|p| -p).collect();
    assert!(append(&mut keys, &d, &negative).is_none());
    assert_eq!(keys, before);
    let requested = [parts[LIMIT - 1], -0., parts[0], -0., parts[LIMIT]];
    let (first, labels) = append(&mut keys, &d[..5], &requested).unwrap();
    assert_eq!(first, [1, 4]);
    assert_eq!(labels, [65535, 65536, 0, 65536, 65537]);
    assert_eq!(keys.len(), 2);
    let (first, labels) = append(&mut keys, &d[..5], &requested).unwrap();
    assert_eq!(first, [0, 2]);
    assert_eq!(labels, [2, 0, 3, 0, 1]);
}
