//! Infinite-distance ICRS directions for the geocentric celestial frame.
//! Based on the ERFA 2.0.1 light-deflection and aberration equations (ld.c
//! and ab.c). Copyright (C) 2013-2021 NumFOCUS Foundation. The full notice
//! and conditions are in src/rastropy/THIRD_PARTY_NOTICES.txt.
//! Local changes fuse the arithmetic, gather by exposure, restrict the
//! observer domain and keep Astropy's fixed deflection floor near the Sun.

use numpy::{
    Element, IntoPyArray, PyArray1, PyArrayDescrMethods, PyArrayMethods, PyReadonlyArray1,
    PyUntypedArrayMethods,
};
use pyo3::{exceptions::PyValueError, prelude::*};

const SOLAR_RADIUS_AU: f64 = 1.97412574336e-8; // ERFA_SRS, Schwarzschild radius
const MAX_ROWS: usize = 4_194_304;
const WIDTH: usize = 8;
type Vector = [f64; 3];

#[inline]
fn inner(a: Vector, b: Vector) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

#[inline]
fn cross(a: Vector, b: Vector) -> Vector {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}

struct Exposure {
    sun: Vector,
    gravity: f64,
    velocity: Vector,
    inverse_gamma: f64,
}

impl Exposure {
    fn read(row: &[f64]) -> Option<Self> {
        let sun = [row[0], row[1], row[2]];
        let distance = row[3];
        let velocity = [row[4], row[5], row[6]];
        let inverse_gamma = row[7];
        if !row.iter().all(|x| x.is_finite() && x.abs() <= 2.0)
            || !(0.99..=1.01).contains(&inner(sun, sun))
            || !(0.5..=1.5).contains(&distance)
            || inner(velocity, velocity) > 0.0001
            || !(0.99..=1.0).contains(&inverse_gamma)
        {
            return None;
        }
        Some(Self {
            sun,
            gravity: SOLAR_RADIUS_AU / distance,
            velocity,
            inverse_gamma,
        })
    }

    #[inline]
    fn correct(&self, p: Vector) -> Vector {
        // No mass factor or parallax. Preserve the evaluation order of
        // both cross products, even for directions very close to the Sun.
        let sum = std::array::from_fn(|i| p[i] + self.sun[i]);
        let weight = self.gravity / inner(p, sum).max(1e-6);
        let offset = cross(p, cross(self.sun, p));
        let natural = std::array::from_fn(|i| p[i] + weight * offset[i]);

        let radial = inner(natural, self.velocity);
        let factor = 1.0 + radial / (1.0 + self.inverse_gamma);
        let apparent = std::array::from_fn(|i| {
            let x = natural[i];
            let v = self.velocity[i];
            x * self.inverse_gamma + factor * v + self.gravity * (v - radial * x)
        });
        let length = inner(apparent, apparent).sqrt();
        // APCS produces the identity BPN matrix. ERFA starts its product
        // accumulator at +0, which turns an exact -0 component into +0.
        apparent.map(|x| 0.0 + x / length)
    }
}

fn directions(input: &[f64], labels: &[i32], context: &[f64]) -> Option<Vec<f64>> {
    if !(1..=MAX_ROWS).contains(&labels.len())
        || input.len() != labels.len() * 3
        || !(WIDTH..=65536 * WIDTH).contains(&context.len())
        || context.len() % WIDTH != 0
    {
        return None;
    }
    let exposures = context
        .chunks_exact(WIDTH)
        .map(Exposure::read)
        .collect::<Option<Vec<_>>>()?;
    let mut output = Vec::with_capacity(input.len());
    for (xyz, &label) in input.chunks_exact(3).zip(labels) {
        let direction = [xyz[0], xyz[1], xyz[2]];
        if !direction.iter().all(|x| x.abs() <= 1.0)
            || !(0.99..=1.01).contains(&inner(direction, direction))
        {
            return None;
        }
        let row = exposures.get(label as usize)?;
        output.extend_from_slice(&row.correct(direction));
    }
    Some(output)
}

fn validate<T: Element>(a: &PyReadonlyArray1<'_, T>) -> PyResult<()> {
    if !a.is_c_contiguous()
        || a.dtype().is_native_byteorder() != Some(true)
        || a.data().align_offset(std::mem::align_of::<T>()) != 0
    {
        return Err(PyValueError::new_err(
            "expected aligned native contiguous vectors",
        ));
    }
    Ok(())
}

#[pyfunction]
pub fn apparent_directions<'py>(
    py: Python<'py>,
    vectors: PyReadonlyArray1<'py, f64>,
    labels: PyReadonlyArray1<'py, i32>,
    context: PyReadonlyArray1<'py, f64>,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    validate(&vectors)?;
    validate(&labels)?;
    validate(&context)?;
    // Keep the GIL and borrow read-only slices until the owned output is ready.
    Ok(
        directions(vectors.as_slice()?, labels.as_slice()?, context.as_slice()?)
            .map(|out| out.into_pyarray(py)),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    const STILL: [f64; 8] = [1., 0., 0., 1., 0., 0., 0., 1.];

    #[test]
    fn sun_and_antisun_preserve_radial_rays() {
        let v = [-1., -0., 0., 1., 0., -0.];
        let result = directions(&v, &[0, 0], &STILL).unwrap();
        assert_eq!(result, v);
        assert_eq!(result[1].to_bits(), 0);
        assert_eq!(result[5].to_bits(), 0);
    }

    #[test]
    fn transverse_bending_and_row_permutation() {
        let mut other = STILL;
        other[0] = -1.;
        let table = [STILL, other].concat();
        let input = [0., 1., 0.].repeat(3);
        let out = directions(&input, &[1, 0, 1], &table).unwrap();
        assert_eq!(out[..3], out[6..]);
        assert!(out[0] < 0. && out[3] > 0.);
        assert_eq!(out[0], -out[3]);
        assert!((out[0] * out[0] + out[1] * out[1] - 1.).abs() <= f64::EPSILON);
    }

    #[test]
    fn malformed_vectors_or_exposures_never_yield_a_prefix() {
        let v = [0., 1., 0.];
        for index in [-1, 1, i32::MAX] {
            assert!(directions(&v.repeat(2), &[0, index], &STILL).is_none());
        }
        for i in 0..WIDTH {
            let mut bad = STILL;
            bad[i] = f64::NAN;
            assert!(directions(&v, &[0], &bad).is_none());
        }
        assert!(directions(&v, &[0], &STILL[..7]).is_none());
        assert!(directions(&v, &[0, 0], &STILL).is_none());
        assert!(directions(&[0.; 3], &[0], &STILL).is_none());
        assert!(directions(&v, &[0], &STILL.repeat(65537)).is_none());
    }
}
