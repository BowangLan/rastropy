//! Pure mathematics: no Python, cache, threading, fast-math or model substitution.
//! Polynomial identities are exact in real arithmetic; approximation/FP bounds
//! for the physical integrands are NOT established by these identities/tests.

pub const DEGREE: usize = 48;
pub const SAMPLES: usize = DEGREE + 1;
pub const MIN_SIZE: usize = 4096;
pub const FERMI_DIRAC: f64 = 0.22710731766;
pub const KOMATSU_K: f64 = 0.3173;
pub const KOMATSU_P: f64 = 1.83;
pub const KOMATSU_INVP: f64 = 0.54644808743;

// H0, Om0, Tcmb0, Neff, m_nu[0:3] (km/s/Mpc, K, eV). Names/meta/Ob0
// do not affect these integrands. Exact f64 values, not tolerance matching.
pub const PHYSICS_KEYS: [[f64; 7]; 8] = [
    [67.77, 0.30712, 2.7255, 3.046, 0.0, 0.0, 0.06], // Planck13
    [67.74, 0.3075, 2.7255, 3.046, 0.0, 0.0, 0.06],  // Planck15
    [67.66, 0.30966, 2.7255, 3.046, 0.0, 0.0, 0.06], // Planck18
    [72.0, 0.257, 2.725, 3.04, 0.0, 0.0, 0.0],       // WMAP1
    [70.1, 0.276, 2.725, 3.04, 0.0, 0.0, 0.0],       // WMAP3
    [70.2, 0.277, 2.725, 3.04, 0.0, 0.0, 0.0],       // WMAP5
    [70.4, 0.272, 2.725, 3.04, 0.0, 0.0, 0.0],       // WMAP7
    [69.32, 0.2865, 2.725, 3.04, 0.0, 0.0, 0.0],     // WMAP9
];

pub fn supported_key(key: &[f64], om0: f64) -> bool {
    key.len() == 7
        && key[1].to_bits() == om0.to_bits()
        && PHYSICS_KEYS.iter().any(|expected| {
            expected
                .iter()
                .zip(key)
                .all(|(a, b)| a.to_bits() == b.to_bits())
        })
}

pub struct Model {
    pub om0: f64,
    pub ode0: f64,
    pub ogamma0: f64,
    pub neff_per_nu: f64,
    pub n_massless_nu: usize,
    pub nu_y: Vec<f64>,
}

impl Model {
    // Copied expression/order/constants from current rust/src/cosmology.rs.
    pub fn inv_e(&self, zp1: f64) -> f64 {
        let relative = if self.neff_per_nu == 0.0 {
            0.0
        } else {
            let mut density = self.n_massless_nu as f64;
            for y in &self.nu_y {
                density += (1.0 + (KOMATSU_K * y / zp1).powf(KOMATSU_P)).powf(KOMATSU_INVP);
            }
            FERMI_DIRAC * self.neff_per_nu * density
        };
        let radiation = self.ogamma0 * (1.0 + relative);
        1.0 / (zp1 * zp1 * zp1 * (radiation * zp1 + self.om0) + self.ode0).sqrt()
    }

    pub fn integrand(&self, z: f64, lookback: bool) -> f64 {
        let zp1 = 1.0 + z;
        let value = self.inv_e(zp1);
        if lookback {
            value / zp1
        } else {
            value
        }
    }

    // Unchanged log1p-transformed quadrature, including reversed intervals.
    pub fn quadrature(
        &self,
        left: f64,
        right: f64,
        nodes: &[f64],
        weights: &[f64],
        lookback: bool,
    ) -> f64 {
        let half = ((right - left) / (1.0 + left)).ln_1p() / 2.0;
        let start = left.ln_1p();
        let mut sum = 0.0;
        for (&node, &weight) in nodes.iter().zip(weights) {
            let zp1 = (start + half * (node + 1.0)).exp();
            let mut value = self.inv_e(zp1);
            if !lookback {
                value *= zp1;
            }
            sum += weight * value;
        }
        half * sum
    }
}

pub struct Polynomial {
    pub coefficients: [f64; SAMPLES],
    pub antiderivative: [f64; SAMPLES + 1],
}

fn kahan(sum: &mut f64, correction: &mut f64, value: f64) {
    let y = value - *correction;
    let next = *sum + y;
    *correction = (next - *sum) - y;
    *sum = next;
}

impl Polynomial {
    // 49 Gauss-Chebyshev samples and a local O(49^2) transform. Tk recurrence
    // avoids a per-coefficient cos. Only this call's samples/coefficients live.
    pub fn fit(mut function: impl FnMut(f64) -> f64) -> Option<Self> {
        let mut sums = [0.0; SAMPLES];
        let mut corrections = [0.0; SAMPLES];
        for j in 0..SAMPLES {
            let theta = std::f64::consts::PI * (j as f64 + 0.5) / SAMPLES as f64;
            let x = theta.cos();
            let value = function(2.0 * (x + 1.0));
            if !value.is_finite() {
                return None;
            }
            kahan(&mut sums[0], &mut corrections[0], value);
            let mut previous = 1.0;
            let mut current = x;
            for k in 1..SAMPLES {
                kahan(&mut sums[k], &mut corrections[k], value * current);
                let next = 2.0 * x * current - previous;
                previous = current;
                current = next;
            }
        }
        let mut coefficients = [0.0; SAMPLES];
        for k in 0..SAMPLES {
            coefficients[k] = sums[k]
                * if k == 0 {
                    1.0 / SAMPLES as f64
                } else {
                    2.0 / SAMPLES as f64
                };
        }
        Self::from_coefficients(coefficients)
    }

    pub fn from_coefficients(coefficients: [f64; SAMPLES]) -> Option<Self> {
        if coefficients.iter().any(|v| !v.is_finite()) {
            return None;
        }
        let mut antiderivative = [0.0; SAMPLES + 1];
        antiderivative[1] += coefficients[0];
        antiderivative[2] += coefficients[1] / 4.0;
        for k in 2..SAMPLES {
            antiderivative[k + 1] += coefficients[k] / (2 * (k + 1)) as f64;
            antiderivative[k - 1] -= coefficients[k] / (2 * (k - 1)) as f64;
        }
        Some(Self {
            coefficients,
            antiderivative,
        })
    }

    pub fn value(&self, z: f64) -> f64 {
        let x = z / 2.0 - 1.0;
        let mut next = 0.0;
        let mut after = 0.0;
        for k in (1..SAMPLES).rev() {
            let value = self.coefficients[k] + 2.0 * x * next - after;
            after = next;
            next = value;
        }
        self.coefficients[0] + x * next - after
    }

    pub fn interval(&self, left: f64, right: f64) -> f64 {
        if left == right {
            return 0.0;
        }
        let (a, b) = if left < right {
            (left, right)
        } else {
            (right, left)
        };
        let u = a / 2.0 - 1.0;
        let v = b / 2.0 - 1.0;
        let mut a1 = 0.0;
        let mut a2 = 0.0;
        let mut d1 = 0.0;
        let mut d2 = 0.0;
        for k in (1..self.antiderivative.len()).rev() {
            // D is the divided difference of A, with its coincident endpoint
            // continuation. No subtraction of two polynomial evaluations.
            let ak = self.antiderivative[k] + 2.0 * u * a1 - a2;
            let dk = 2.0 * v * d1 + 2.0 * a1 - d2;
            a2 = a1;
            a1 = ak;
            d2 = d1;
            d1 = dk;
        }
        (right - left) * (a1 + v * d1 - d2)
    }
}

pub fn tiny_interval(a: f64, b: f64) -> bool {
    let width = (b - a).abs();
    width <= 64.0 * f64::EPSILON * 1.0_f64.max(a.abs()).max(b.abs())
        || width.is_subnormal()
        || a.is_subnormal()
        || b.is_subnormal()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn close(a: f64, b: f64, tolerance: f64) {
        assert!((a - b).abs() <= tolerance, "{a:?} != {b:?}");
    }

    #[test]
    fn exact_keys_only() {
        for key in PHYSICS_KEYS {
            assert!(supported_key(&key, key[1]));
        }
        let mut key = PHYSICS_KEYS[2];
        key[0] = f64::from_bits(key[0].to_bits() + 1);
        assert!(!supported_key(&key, key[1]));
        assert!(!supported_key(&[], 0.3));
    }

    #[test]
    fn constant_and_linear_polynomial_integrals() {
        let mut c = [0.0; SAMPLES];
        c[0] = 2.0;
        c[1] = 0.5;
        let p = Polynomial::from_coefficients(c).unwrap();
        for (a, b) in [(0.0, 4.0), (2.0, 2.000000000001), (4.0, 0.0), (1.0, 1.0)] {
            let expected = (b - a) * (1.5 + (a + b) / 8.0);
            close(p.interval(a, b), expected, 2e-14 * (b - a).abs());
        }
        assert_eq!(p.interval(1.0, 1.0).to_bits(), 0.0_f64.to_bits());
    }

    #[test]
    fn higher_degree_divided_difference_and_reverse() {
        let mut c = [0.0; SAMPLES];
        c[0] = 2.0;
        c[2] = 0.25;
        let p = Polynomial::from_coefficients(c).unwrap();
        for (a, b) in [(0.0, 4.0), (0.3, 3.8), (2.0, 2.0 + 1e-12), (3.0, 0.01)] {
            let u = a / 2.0 - 1.0;
            let v = b / 2.0 - 1.0;
            let expected = (b - a) * (1.75 + (u * u + u * v + v * v) / 6.0);
            close(p.interval(a, b), expected, 4e-14 * (b - a).abs());
            assert_eq!(p.interval(a, b).to_bits(), (-p.interval(b, a)).to_bits());
        }
    }

    #[test]
    fn transform_constant_and_linear() {
        let p = Polynomial::fit(|z| 1.5 + z / 4.0).unwrap();
        for z in [0.0, 1e-12, 0.5, 2.0, 3.9, 4.0] {
            close(p.value(z), 1.5 + z / 4.0, 2e-13);
        }
        close(p.interval(0.0, 4.0), 8.0, 2e-13);
        assert!(Polynomial::fit(|_| f64::NAN).is_none());
    }

    #[test]
    fn tiny_and_mapped_coincident_boundaries() {
        assert!(tiny_interval(0.0, f64::from_bits(1)));
        assert!(tiny_interval(2.0, f64::from_bits(2.0_f64.to_bits() + 1)));
        assert!(!tiny_interval(2.0, 2.0 + 1e-12));
        let mut c = [0.0; SAMPLES];
        c[0] = 1.0;
        let p = Polynomial::from_coefficients(c).unwrap();
        assert_eq!(p.interval(0.0, f64::from_bits(1)).to_bits(), 1);
    }

    #[test]
    fn copied_physics_and_zero_quadrature() {
        let model = Model {
            om0: 0.3,
            ode0: 0.6999,
            ogamma0: 0.0001,
            neff_per_nu: 0.0,
            n_massless_nu: 0,
            nu_y: vec![],
        };
        close(model.inv_e(1.0), 1.0, 1e-15);
        assert_eq!(model.quadrature(2.0, 2.0, &[0.0], &[2.0], false), 0.0);
    }
}
