//! Test the one-pixel return criterion on small, undistorted TAN/SIN fields.
//! Never supplies coordinates. A failed test requests the original inverse.
use crate::wcs_cache::{column, matrix};
use numpy::{PyReadonlyArray1, PyReadonlyArray2};
use pyo3::prelude::*;

type Description = (bool, [f64; 2], [f64; 4], [f64; 2]);
type Vector = [f64; 3];
const LIMIT: f64 = 1_048_576.0;
const PLANE_TOL: f64 = 1.0e-9;
const RAD: f64 = std::f64::consts::PI / 180.0;

struct Plane {
    tangent: bool,
    cx: f64,
    cy: f64,
    linear: [f64; 4],
    basis: [Vector; 3],
}

fn dot(a: Vector, b: Vector) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

impl Plane {
    fn new((tangent, [cx, cy], linear, [ra, dec]): Description) -> Option<Self> {
        if !(cx.abs() <= LIMIT
            && cy.abs() <= LIMIT
            && (8.0..=352.0).contains(&ra)
            && dec.abs() <= 55.0
            && linear.iter().all(|x| x.abs() <= 0.05))
        {
            return None;
        }
        let linear = linear.map(|x| x * RAD);
        let [a, b, c, d] = linear;
        let det = (a * d - b * c).abs();
        // Bound the infinity norm of the inverse in pixels per radian.
        let adj = (d.abs() + b.abs()).max(c.abs() + a.abs());
        if det < 1.0e-13 || adj > 500_000.0 * det {
            return None;
        }
        let (sr, cr) = (ra * RAD).sin_cos();
        let (sd, cd) = (dec * RAD).sin_cos();
        let basis = [
            [-sr, cr, 0.0],
            [-sd * cr, -sd * sr, cd],
            [cd * cr, cd * sr, sd],
        ];
        Some(Self {
            tangent,
            cx,
            cy,
            linear,
            basis,
        })
    }

    fn offsets(&self, x: f64, y: f64) -> Option<[f64; 2]> {
        if !(x.abs() <= LIMIT && y.abs() <= LIMIT) {
            return None;
        }
        let dx = (x + 1.0) - self.cx;
        let dy = (y + 1.0) - self.cy;
        let [a, b, c, d] = self.linear;
        // Also bound intermediate magnitudes in a nearly cancelling map.
        if (a * dx).abs() + (b * dy).abs() > 0.125 || (c * dx).abs() + (d * dy).abs() > 0.125 {
            return None;
        }
        let (u, v) = (a * dx + b * dy, c * dx + d * dy);
        (u * u + v * v <= 1.0 / 256.0).then_some([u, v])
    }
}

struct ReturnMap {
    src: Plane,
    dst: Plane,
    rotation: [Vector; 3],
}

impl ReturnMap {
    fn new(a: Description, b: Description, reverse: [f64; 9]) -> Option<Self> {
        // The only admitted frame changes are ICRS to itself and FK5 J2000
        // to itself. Keep the supplied near-identity FK5 rotation.
        for (i, x) in reverse.iter().enumerate() {
            let identity = if i % 4 == 0 { 1.0 } else { 0.0 };
            if !x.is_finite() || (x - identity).abs() > 1.0e-12 {
                return None;
            }
        }
        let src = Plane::new(a)?;
        let dst = Plane::new(b)?;
        let rotated = dst.basis.map(|axis| {
            std::array::from_fn::<_, 3, _>(|row| {
                let k = row * 3;
                dot([reverse[k], reverse[k + 1], reverse[k + 2]], axis)
            })
        });
        let rotation = src.basis.map(|axis| rotated.map(|v| dot(axis, v)));
        Some(Self { src, dst, rotation })
    }

    fn accepts(&self, x: f64, y: f64, out: &[f64]) -> bool {
        let Some([u, v]) = self.src.offsets(x, y) else {
            return false;
        };
        let Some([h, k]) = self.dst.offsets(out[0], out[1]) else {
            return false;
        };
        // Lift the *actual* destination pixel to a ray and change the
        // orthonormal basis. Normalization can wait until the last step.
        let z = if self.dst.tangent {
            1.0
        } else {
            (1.0 - h * h - k * k).sqrt()
        };
        let ray = self.rotation.map(|axis| dot(axis, [h, k, z]));
        if ray[2] < 0.99 {
            return false;
        }
        let scale = if self.src.tangent {
            ray[2]
        } else {
            dot(ray, ray).sqrt()
        };
        // Cross-multiply a positive denominator. The two-coordinate
        // residual budget is in the source projection plane, in radians.
        (ray[0] - u * scale).abs() <= PLANE_TOL * scale
            && (ray[1] - v * scale).abs() <= PLANE_TOL * scale
    }
}

#[pyfunction]
pub fn wcs_roundtrip_close(
    x: PyReadonlyArray1<'_, f64>,
    y: PyReadonlyArray1<'_, f64>,
    out: PyReadonlyArray2<'_, f64>,
    source: Description,
    destination: Description,
    reverse: [f64; 9],
) -> PyResult<bool> {
    let (x, y, out) = (column(&x)?, column(&y)?, matrix(&out)?);
    if !crate::short_stack_mad::short_stack_fp_supported()
        || x.len() != y.len()
        || out.len() != 2 * x.len()
    {
        return Ok(false);
    }
    let Some(model) = ReturnMap::new(source, destination, reverse) else {
        return Ok(false);
    };
    Ok(x.iter()
        .zip(y)
        .zip(out.chunks_exact(2))
        .all(|((&x, &y), xy)| model.accepts(x, y, xy)))
}

#[cfg(test)]
mod tests {
    use super::*;
    fn plane(tan: bool) -> Description {
        (tan, [1.0, 1.0], [-0.0003, 0.0, 0.0, 0.0003], [180.0, 30.0])
    }
    const ID: [f64; 9] = [1., 0., 0., 0., 1., 0., 0., 0., 1.];
    #[test]
    fn only_small_residuals_on_the_correct_hemisphere() {
        for t in [true, false] {
            let p = plane(t);
            let model = ReturnMap::new(p, p, ID).unwrap();
            assert!(model.accepts(1000., -500., &[1000., -500.]));
            assert!(model.accepts(0., 0., &[0.0001, -0.0001]));
            for v in [0.001, 1., -1., f64::NAN, f64::INFINITY] {
                assert!(!model.accepts(0., 0., &[v, 0.]));
                assert!(!model.accepts(0., 0., &[0., v]));
                assert!(!model.accepts(v, 0., &[0., 0.]));
            }
            assert!(!model.accepts(13000., 0., &[13000., 0.]));
            let mut opposite = p;
            opposite.3 = [10., -30.];
            assert!(!ReturnMap::new(p, opposite, ID)
                .unwrap()
                .accepts(0., 0., &[0., 0.]));
        }
    }
    #[test]
    fn reject_bad_models() {
        let p = plane(true);
        for v in [0., 1e-6, 1., f64::NAN, f64::INFINITY] {
            let mut q = p;
            q.2[0] = v;
            assert!(ReturnMap::new(p, q, ID).is_none());
        }
        assert!(ReturnMap::new(p, p, [0.; 9]).is_none());
    }
}
