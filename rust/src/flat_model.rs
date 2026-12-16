//! Radiation-free FlatLambdaCDM scalar terms, in Astropy 7.2.4 operation order.
use pyo3::prelude::*;
use pyo3::types::PyDict;
use std::f64::consts::PI;

// Astropy's SI G and the scaled composite returned by the CGS unit search
// for (km / (Mpc s))^2 / (m^3 / (kg s^2)). Do not fold the quotient into
// the scale. The two roundings are observable for ordinary Hubble values.
const GRAVITY: f64 = 6.67430e-11;
const CGS_SCALE: f64 = 1.0502650402891521e-42;

fn terms(hubble: f64, matter: f64) -> Option<(f64, f64)> {
    if !(1.0..=200.0).contains(&hubble) || !(0.0..=2.0).contains(&matter) {
        return None;
    }
    let density = ((3.0 * (hubble * hubble)) / ((8.0 * PI) * GRAVITY)) * CGS_SCALE;
    // With Tcmb0=0 the photon and neutrino densities are both positive
    // zero. FlatFLRWMixin resets Ok0 to positive zero before this subtraction.
    Some((density, 1.0 - matter))
}

/// Require unchanged keys and values (including their order). A replacement
/// with a unit that compares equal is still a distinct namespace. Neither
/// hashing nor user-defined equality should run while testing this guard.
#[pyfunction]
pub(crate) fn flat_model_terms(
    hubble: f64,
    matter: f64,
    current: &Bound<'_, PyDict>,
    snapshot: &Bound<'_, PyDict>,
) -> Option<(f64, f64)> {
    if current.len() != snapshot.len()
        || !current
            .iter()
            .zip(snapshot.iter())
            .all(|((a, b), (c, d))| a.is(&c) && b.is(&d))
    {
        return None;
    }
    if cfg!(all(target_os = "linux", target_arch = "x86_64"))
        && !crate::short_stack_mad::short_stack_fp_supported()
    {
        return None;
    }
    terms(hubble, matter)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn astropy_scalar_roundings() {
        let (rho, dark) = terms(73.021, 0.302).unwrap();
        assert_eq!(rho.to_bits(), 0x39e9_6464_c977_8064);
        assert_eq!(dark.to_bits(), 0x3fe6_5604_1893_74bc);
        assert_eq!(CGS_SCALE.to_bits(), 0x3737_6bf4_1375_a757);
        assert_eq!(((8.0 * PI) * GRAVITY).to_bits(), 0x3e1c_d16f_66b0_c0c4);
    }

    #[test]
    fn inclusive_endpoints_and_special_cosmologies() {
        for h in [1.0, 200.0] {
            for (m, dark) in [(-0.0, 1.0_f64), (0.0, 1.0), (1.0, 0.0), (2.0, -1.0)] {
                let (rho, ode) = terms(h, m).unwrap();
                assert!(rho.is_normal() && rho > 0.0);
                assert_eq!(ode.to_bits(), dark.to_bits());
            }
        }
        for x in [
            f64::NAN,
            f64::INFINITY,
            f64::NEG_INFINITY,
            -f64::from_bits(1),
        ] {
            assert!(terms(x, 0.3).is_none());
            assert!(terms(70.0, x).is_none());
        }
        assert!(terms(f64::from_bits(1.0_f64.to_bits() - 1), 0.3).is_none());
        assert!(terms(f64::from_bits(200.0_f64.to_bits() + 1), 0.3).is_none());
        assert!(terms(70.0, f64::from_bits(2.0_f64.to_bits() + 1)).is_none());
    }
}
