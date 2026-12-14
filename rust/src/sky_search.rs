//! Sparse Cartesian radius search. Astropy prepares Cartesian positions,
//! owns the catalogue KDTree and calculates the final angular/3D distances.
//! A row near a distance boundary is left entirely to the reference query.

use numpy::{IntoPyArray, PyArray1, PyArrayMethods, PyReadonlyArray1, PyUntypedArrayMethods};
use pyo3::prelude::*;

const NONE: u32 = u32::MAX;
const ROW_LIMIT: usize = 5_000_000;
const PAIR_LIMIT: usize = 8_000_000;
type Pairs = (Vec<i64>, Vec<i64>, Vec<i64>);
type Indices<'py> = Bound<'py, PyArray1<i64>>;

// A cached sky match only needs the catalogue's Cartesian *unit*, but
// computing its Cartesian representation can still warn for non-finite
// inputs. Check the current angular columns every time, including for
// edits made after the SciPy tree was built. Integer inspection also
// leaves signalling NaNs for Astropy to handle.
#[inline(always)]
fn finite_column(values: &[f64]) -> bool {
    const EXPONENT: u64 = 0x7ff0_0000_0000_0000;
    // Do not short-circuit per element. LLVM can vectorize the reduction.
    values
        .iter()
        .fold(true, |ok, x| ok & (x.to_bits() & EXPONENT != EXPONENT))
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2")]
unsafe fn finite_avx2(values: &[f64]) -> bool {
    finite_column(values)
}

fn finite_angles(values: &[f64]) -> bool {
    #[cfg(target_arch = "x86_64")]
    if std::is_x86_feature_detected!("avx2") {
        // SAFETY: AVX2 support was checked above. No extra alignment needed.
        return unsafe { finite_avx2(values) };
    }
    finite_column(values)
}

#[pyfunction]
pub fn finite_sky_catalog(
    lon: PyReadonlyArray1<'_, f64>,
    lat: PyReadonlyArray1<'_, f64>,
) -> PyResult<bool> {
    for column in [&lon, &lat] {
        if column.data().align_offset(std::mem::align_of::<f64>()) != 0 {
            return Err(pyo3::exceptions::PyValueError::new_err(
                "native arrays must be aligned",
            ));
        }
    }
    // Retain the GIL while borrowing these slices. Never cache pointers.
    let (x, y) = (lon.as_slice()?, lat.as_slice()?);
    Ok(x.len() == y.len() && finite_angles(x) && finite_angles(y))
}

#[test]
fn finite_angles_matches_ieee_classification() {
    for len in [0, 1, 3, 7, 8, 9, 15, 16, 31, 32, 33, 127, 1025] {
        let mut v = vec![0.0; len];
        assert!(finite_angles(&v));
        for i in 0..len {
            for x in [
                f64::MAX,
                -f64::MAX,
                f64::from_bits(1),
                -0.0,
                f64::INFINITY,
                f64::NEG_INFINITY,
                f64::NAN,
                f64::from_bits(0xfff0_0000_0000_0001),
            ] {
                v[i] = x;
                assert_eq!(finite_angles(&v), x.is_finite());
                assert_eq!(finite_column(&v), x.is_finite());
            }
            v[i] = 0.0;
        }
    }
}

#[inline]
fn address(value: f64, reciprocal: f64) -> u64 {
    // Each normalized axis has magnitude at most 16384 cells.
    (value * reciprocal + 32768.0).floor() as u64
}

#[inline]
fn key(x: u64, y: u64, z: u64) -> u64 {
    x | (y << 16) | (z << 32)
}

#[inline]
fn bucket(key: u64, shift: u32) -> usize {
    (key.wrapping_mul(0x9e3779b97f4a7c15) >> shift) as usize
}

struct Link {
    key: u64,
    next: u32,
}

fn finite_max(values: &[f64]) -> Option<f64> {
    let mut largest = 0.0f64;
    for x in values {
        if !x.is_finite() {
            return None;
        }
        largest = largest.max(x.abs());
    }
    Some(largest)
}

fn search(
    points: &[f64],
    catalog: &[f64],
    radii: &[f64],
    order: &[i64],
    sky: bool,
) -> Option<Pairs> {
    let n = points.len() / 3;
    let m = catalog.len() / 3;
    let variable = radii.len() != 1;
    if !(1..=ROW_LIMIT).contains(&n)
        || !(1..=ROW_LIMIT).contains(&m)
        || points.len() != 3 * n
        || catalog.len() != 3 * m
        || (variable && (radii.len() != n || order.len() != m))
    {
        return None;
    }
    let bound = finite_max(points)?.max(finite_max(catalog)?);
    let scale = if sky {
        if bound > 1.000001 {
            return None;
        }
        1.0
    } else {
        if !(1e-90..=1e90).contains(&bound) {
            return None;
        }
        bound
    };
    let max_radius = finite_max(radii)?;
    if max_radius > 0.01 * scale || radii.iter().any(|r| *r < 0.) {
        return None;
    }
    let width = (max_radius * 5.0).max(scale * (0.65 / (m as f64).sqrt()).max(1. / 16384.));
    let reciprocal = 1.0 / width;
    let slots = (2 * m).next_power_of_two();
    let shift = 64 - slots.trailing_zeros();
    let mut heads = vec![NONE; slots];
    let mut links = Vec::with_capacity(m);
    for (j, xyz) in catalog.chunks_exact(3).enumerate() {
        let cell = key(
            address(xyz[0], reciprocal),
            address(xyz[1], reciprocal),
            address(xyz[2], reciprocal),
        );
        let head = &mut heads[bucket(cell, shift)];
        links.push(Link {
            key: cell,
            next: *head,
        });
        *head = j as u32;
    }
    let mut left = Vec::with_capacity(n / 8);
    let mut right = Vec::<i64>::with_capacity(n / 8);
    let mut uncertain = Vec::new();
    let mut rank = Vec::new();
    let mut work = 128 * (n + m);
    for (i, point) in points.chunks_exact(3).enumerate() {
        let r = radii[if variable { i } else { 0 }];
        // For angles <= .01 radians, 0 <= r - 2 sin(r/2) <= r^3/24.
        // Include slack for conversion, bin arithmetic and distance comparisons.
        let margin = scale * 1e-11 + r * if sky { 1e-5 } else { 1e-12 };
        let hi = r + margin;
        let lo = (r - margin).max(0.);
        let range = |v: f64| address(v - hi, reciprocal)..=address(v + hi, reciprocal);
        let start = right.len();
        'cells: for x in range(point[0]) {
            for y in range(point[1]) {
                for z in range(point[2]) {
                    let cell = key(x, y, z);
                    let mut cursor = heads[bucket(cell, shift)];
                    while cursor != NONE {
                        work = work.checked_sub(1)?;
                        let j = cursor as usize;
                        let link = &links[j];
                        cursor = link.next;
                        if link.key != cell {
                            continue;
                        }
                        let q = &catalog[3 * j..3 * j + 3];
                        let dx = q[0] - point[0];
                        let dy = q[1] - point[1];
                        let dz = q[2] - point[2];
                        let d2 = dx * dx + dy * dy + dz * dz;
                        if d2 > hi * hi {
                            continue;
                        }
                        if d2 >= lo * lo {
                            right.truncate(start);
                            uncertain.push(i as i64);
                            break 'cells;
                        }
                        if right.len() >= PAIR_LIMIT {
                            return None;
                        }
                        right.push(j as i64);
                    }
                }
            }
        }
        if right.len() > start + 1 {
            if variable {
                // SciPy visits the less child before the greater child for
                // individual point queries. Its permutation is the leaf order.
                if rank.is_empty() {
                    rank.resize(m, NONE);
                    for (pos, &id) in order.iter().enumerate() {
                        let entry = rank.get_mut(id as usize)?;
                        if *entry != NONE {
                            return None;
                        }
                        *entry = pos as u32;
                    }
                }
                right[start..].sort_unstable_by_key(|&id| rank[id as usize]);
            } else {
                // query_ball_tree sorts every output list by original index.
                right[start..].sort_unstable();
            }
        }
        left.resize(right.len(), i as i64);
    }
    Some((left, right, uncertain))
}

#[pyfunction]
pub(crate) fn sparse_radius_pairs<'py>(
    py: Python<'py>,
    points: PyReadonlyArray1<'py, f64>,
    catalog: PyReadonlyArray1<'py, f64>,
    radii: PyReadonlyArray1<'py, f64>,
    order: PyReadonlyArray1<'py, i64>,
    sky: bool,
) -> PyResult<Option<(Indices<'py>, Indices<'py>, Indices<'py>)>> {
    if points.len() > 3 * ROW_LIMIT
        || catalog.len() > 3 * ROW_LIMIT
        || radii.len() > ROW_LIMIT
        || order.len() > ROW_LIMIT
    {
        return Ok(None);
    }
    if order.data().align_offset(std::mem::align_of::<i64>()) != 0 {
        return Err(pyo3::exceptions::PyValueError::new_err(
            "native arrays must be aligned",
        ));
    }
    let p = crate::owned_f64(&points)?;
    let c = crate::owned_f64(&catalog)?;
    let r = crate::owned_f64(&radii)?;
    let ids = order.as_slice()?.to_vec();
    Ok(py
        .detach(move || search(&p, &c, &r, &ids, sky))
        .map(|(a, b, u)| (a.into_pyarray(py), b.into_pyarray(py), u.into_pyarray(py))))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ordering_and_boundaries() {
        let c = [0., 0., 0., 0.001, 0., 0., 0.002, 0., 0.];
        let p = [0., 0., 0., 0.002, 0., 0.];
        assert_eq!(
            search(&p, &c, &[0.001], &[], true),
            Some((vec![], vec![], vec![0, 1]))
        );
        let scalar = search(&p, &c, &[0.003], &[], true).unwrap();
        assert_eq!(scalar.1, [0, 1, 2, 0, 1, 2]);
        let variable = search(&p, &c, &[0.003, 0.003], &[1, 2, 0], true).unwrap();
        assert_eq!(variable.1, [1, 2, 0, 1, 2, 0]);
        for bad in [[1, 1, 2], [-1, 0, 1], [1, 2, 3]] {
            assert!(search(&p, &c, &[0.003, 0.003], &bad, true).is_none());
        }
    }

    #[test]
    fn every_nonboundary_pair_agrees_with_a_full_scan() {
        let mut state = 71279u64;
        let mut random = || {
            state = state.wrapping_mul(6364136223846793005).wrapping_add(1);
            ((state >> 12) as f64) / (1u64 << 52) as f64
        };
        let mut coords = Vec::new();
        for _ in 0..2500 {
            let angle = random() * std::f64::consts::TAU;
            coords.extend([angle.cos(), angle.sin(), random() * 0.005]);
        }
        let radii: Vec<_> = (0..2500).map(|_| random() * 0.009).collect();
        let order: Vec<_> = (0..2500i64).rev().collect();
        let (a, b, u) = search(&coords, &coords, &radii, &order, true).unwrap();
        let mut rows = vec![Vec::new(); 2500];
        for (i, j) in a.into_iter().zip(b) {
            rows[i as usize].push(j);
        }
        for (i, p) in coords.chunks_exact(3).enumerate() {
            if u.contains(&(i as i64)) {
                continue;
            }
            let r = 2. * (radii[i] / 2.).sin();
            let expected: Vec<i64> = coords
                .chunks_exact(3)
                .enumerate()
                .rev()
                .filter_map(|(j, q)| {
                    let d = (p[0] - q[0]).hypot(p[1] - q[1]).hypot(p[2] - q[2]);
                    (d <= r).then_some(j as i64)
                })
                .collect();
            assert_eq!(rows[i], expected);
        }
    }
}
