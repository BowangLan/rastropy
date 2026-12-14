//! Separate optional extended-zero ABI. Old11/13 functions remain untouched.
use crate::baseline_math::{Model, MIN_SIZE};
use crate::tail64::{self, Counts, Error};
use numpy::{IntoPyArray, PyArray1, PyReadonlyArray1};
use pyo3::{exceptions::PyValueError, prelude::*, types::PyDict};

type ZeroTailOutput<'py> = PyResult<Option<(Bound<'py, PyArray1<f64>>, Bound<'py, PyDict>)>>;

#[derive(Debug, PartialEq, Eq)]
struct Diagnostics {
    rows: usize,
    base_rows: usize,
    tail_rows: usize,
    base_samples: usize,
    tail_samples: usize,
    base_equal_rows: usize,
    base_tiny_rows: usize,
    base_quadrature_rows: usize,
    base_chebyshev_rows: usize,
    base_invalid_rows: usize,
    base_vector_blocks: usize,
    base_vector_rows: usize,
    base_scalar_rows: usize,
    avx2_detected: bool,
}

fn diagnostics(count: Counts) -> Option<Diagnostics> {
    let base = count.base_masked_call;
    let equal = base.equal_rows.checked_sub(count.masked_high_rows)?;
    let base_rows = count.rows.checked_sub(count.masked_high_rows)?;
    if count.invalid_tail_rows != 0
        || count.accepted_tail_rows != count.masked_high_rows
        || base.rows != count.rows
        || base.chebyshev_rows + base.quadrature_rows + equal != base_rows
        || base.vector_candidate_rows != 4 * base.vector_blocks
    {
        return None;
    }
    Some(Diagnostics {
        rows: count.rows,
        base_rows,
        tail_rows: count.accepted_tail_rows,
        base_samples: count.base_samples,
        tail_samples: count.tail_samples,
        base_equal_rows: equal,
        base_tiny_rows: base.tiny_rows,
        base_quadrature_rows: base.quadrature_rows,
        base_chebyshev_rows: base.chebyshev_rows,
        base_invalid_rows: base.invalid_candidate_rows,
        base_vector_blocks: base.vector_blocks,
        base_vector_rows: base.vector_candidate_rows,
        base_scalar_rows: base.scalar_candidate_rows,
        avx2_detected: base.avx2_detected,
    })
}

// The same private reducer is used by production and forced-outcome unit tests.
// No Python argument, global flag, environment hook or mutable model injects it.
fn select(
    left: &[f64],
    right: &[f64],
    nodes: &[f64],
    weights: &[f64],
    allow: bool,
    calculate: impl FnOnce() -> Result<(Vec<f64>, Counts), Error>,
) -> Result<Option<(Vec<f64>, Diagnostics)>, Error> {
    if left.len() != right.len()
        || nodes.len() != weights.len()
        || nodes.is_empty()
        || nodes.len() > 128
    {
        return Err(Error::Shape);
    }
    if nodes
        .iter()
        .any(|v| !v.is_finite() || !(-1.0..=1.0).contains(v))
        || weights
            .iter()
            .any(|v| !v.is_finite() || *v <= 0.0 || *v > 3.0)
    {
        return Err(Error::Quadrature);
    }
    if !allow
        || left.len() < MIN_SIZE
        || nodes.len() != 48
        || !left.iter().zip(right).any(|(&a, &b)| a.max(b) > 4.0)
    {
        return Ok(None);
    }
    let (values, counts) = match calculate() {
        Ok(value) => value,
        Err(Error::Shape) => return Err(Error::Shape),
        Err(Error::Quadrature) => return Err(Error::Quadrature),
        Err(_) => return Ok(None),
    };
    // Frozen64 can internally replace an invalid tail with quadrature. Decline
    // the whole new ABI call instead; no partly substituted output escapes.
    if counts.invalid_tail_rows != 0
        || values.len() != left.len()
        || values
            .iter()
            .zip(left.iter().zip(right))
            .any(|(&v, (&a, &b))| {
                !v.is_finite()
                    || if a == b {
                        v.to_bits() != 0
                    } else {
                        v.is_sign_negative() != (b < a)
                    }
            })
    {
        return Ok(None);
    }
    Ok(diagnostics(counts).map(|count| (values, count)))
}

#[pyfunction(signature=(left, right, om0, ode0, ogamma0, neff_per_nu, n_massless_nu, nu_y, nodes, weights, lookback, physics_key, allow_extension=true))]
#[allow(clippy::too_many_arguments)]
pub fn flcdm_zero_tail_integrals<'py>(
    py: Python<'py>,
    left: PyReadonlyArray1<'py, f64>,
    right: PyReadonlyArray1<'py, f64>,
    om0: f64,
    ode0: f64,
    ogamma0: f64,
    neff_per_nu: f64,
    n_massless_nu: usize,
    nu_y: PyReadonlyArray1<'py, f64>,
    nodes: PyReadonlyArray1<'py, f64>,
    weights: PyReadonlyArray1<'py, f64>,
    lookback: bool,
    physics_key: Vec<f64>,
    allow_extension: bool,
) -> ZeroTailOutput<'py> {
    // Snapshot EVERY buffer before the GIL is released, including paths that
    // later decline. Alignment/dtype/dimension/contiguity errors are not None.
    let left = crate::owned_f64(&left)?;
    let right = crate::owned_f64(&right)?;
    let nodes = crate::owned_f64(&nodes)?;
    let weights = crate::owned_f64(&weights)?;
    let model = Model {
        om0,
        ode0,
        ogamma0,
        neff_per_nu,
        n_massless_nu,
        nu_y: crate::owned_f64(&nu_y)?,
    };
    let selected = py.detach(move || {
        select(&left, &right, &nodes, &weights, allow_extension, || {
            // Frozen64 checks ALL normalized scalar/nu_y/key bits against the
            // immutable Source53/66 canonical fixtures before fitting.
            tail64::rows(
                &model,
                &physics_key,
                &left,
                &right,
                &nodes,
                &weights,
                lookback,
                true,
            )
        })
    });
    let selected = selected.map_err(|error| match error {
        Error::Shape => PyValueError::new_err("incompatible quadrature arrays"),
        Error::Quadrature => PyValueError::new_err("outside extended-zero quadrature domain"),
        _ => PyValueError::new_err("unexpected extended-zero reducer error"),
    })?;
    let Some((values, count)) = selected else {
        return Ok(None);
    };
    let dict = PyDict::new(py);
    dict.set_item("rows", count.rows)?;
    dict.set_item("base_samples", count.base_samples)?;
    dict.set_item("tail_samples", count.tail_samples)?;
    dict.set_item("masked_high_rows", count.tail_rows)?;
    dict.set_item("accepted_tail_rows", count.tail_rows)?;
    dict.set_item("base_rows", count.base_rows)?;
    dict.set_item("tail_rows", count.tail_rows)?;
    dict.set_item("base_setup_integrand_samples", count.base_samples)?;
    dict.set_item("tail_setup_integrand_samples", count.tail_samples)?;
    dict.set_item(
        "base_transform_terms",
        count.base_samples * count.base_samples,
    )?;
    dict.set_item(
        "tail_transform_terms",
        count.tail_samples * count.tail_samples,
    )?;
    dict.set_item("base_equal_rows", count.base_equal_rows)?;
    dict.set_item("base_tiny_interval_rows", count.base_tiny_rows)?;
    dict.set_item("base_quadrature_rows", count.base_quadrature_rows)?;
    dict.set_item("base_chebyshev_rows", count.base_chebyshev_rows)?;
    dict.set_item("base_invalid_candidate_rows", count.base_invalid_rows)?;
    dict.set_item("base_vector_blocks", count.base_vector_blocks)?;
    dict.set_item("base_vector_candidate_rows", count.base_vector_rows)?;
    dict.set_item("base_scalar_candidate_rows", count.base_scalar_rows)?;
    dict.set_item("avx2_detected", count.avx2_detected)?;
    dict.set_item("equal_rows", count.base_equal_rows)?;
    dict.set_item("quadrature_rows", count.base_quadrature_rows)?;
    dict.set_item(
        "chebyshev_rows",
        count.base_chebyshev_rows + count.tail_rows,
    )?;
    dict.set_item("invalid_tail_rows", 0)?;
    dict.set_item("masked_execution_counters_exposed_as_caller_counts", false)?;
    let masked = PyDict::new(py);
    masked.set_item("rows", count.rows)?;
    masked.set_item("equal_rows", count.base_equal_rows + count.tail_rows)?;
    masked.set_item("tiny_rows", count.base_tiny_rows)?;
    masked.set_item("quadrature_rows", count.base_quadrature_rows)?;
    masked.set_item("chebyshev_rows", count.base_chebyshev_rows)?;
    masked.set_item("invalid_candidate_rows", count.base_invalid_rows)?;
    masked.set_item("vector_blocks", count.base_vector_blocks)?;
    masked.set_item("vector_candidate_rows", count.base_vector_rows)?;
    masked.set_item("scalar_candidate_rows", count.base_scalar_rows)?;
    masked.set_item("avx2_detected", count.avx2_detected)?;
    masked.set_item("masked_zero_placeholders", count.tail_rows)?;
    masked.set_item("caller_interval_counters", false)?;
    dict.set_item("base_masked_call", masked)?;
    Ok(Some((values.into_pyarray(py), dict)))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::baseline_simd;

    fn count(rows: usize, high: usize) -> Counts {
        Counts {
            rows,
            base_samples: 49,
            tail_samples: 49,
            masked_high_rows: high,
            accepted_tail_rows: high,
            invalid_tail_rows: 0,
            base_masked_call: baseline_simd::Counts {
                rows,
                equal_rows: high,
                chebyshev_rows: rows - high,
                scalar_candidate_rows: rows - high,
                ..baseline_simd::Counts::default()
            },
        }
    }

    #[test]
    fn forced_base_and_tail_fit_failures_decline_whole_call() {
        let left = vec![0.0; MIN_SIZE];
        let right = vec![5.0; MIN_SIZE];
        for error in [
            Error::BaseFit,
            Error::TailFit,
            Error::NoncanonicalPhysics,
            Error::EndpointDomain,
            Error::NonzeroHighAnchor,
        ] {
            assert!(
                select(&left, &right, &[0.0; 48], &[1.0; 48], true, || Err(error))
                    .unwrap()
                    .is_none()
            );
        }
    }

    #[test]
    fn forced_invalid_tail_replacement_never_escapes() {
        let left = vec![0.0; MIN_SIZE];
        let right = vec![5.0; MIN_SIZE];
        let mut counts = count(MIN_SIZE, MIN_SIZE);
        counts.invalid_tail_rows = 1;
        assert!(select(&left, &right, &[0.0; 48], &[1.0; 48], true, || Ok((
            vec![1.0; MIN_SIZE],
            counts
        )))
        .unwrap()
        .is_none());
    }

    #[test]
    fn surrogate_equal_rows_are_removed_from_diagnostics() {
        let mut counts = count(4099, 3);
        counts.base_masked_call.equal_rows += 2;
        counts.base_masked_call.chebyshev_rows -= 2;
        counts.base_masked_call.scalar_candidate_rows -= 2;
        let d = diagnostics(counts).unwrap();
        assert_eq!(d.base_rows, 4096);
        assert_eq!(d.base_equal_rows, 2);
        assert_eq!(d.tail_rows, 3);
        assert_eq!(
            d.base_equal_rows + d.base_chebyshev_rows + d.base_quadrature_rows + d.tail_rows,
            d.rows
        );
    }

    #[test]
    fn structural_errors_precede_disabled_or_unsupported_admission() {
        assert_eq!(
            select(&[], &[5.0], &[0.0; 48], &[1.0; 48], false, || panic!(
                "not called"
            ))
            .unwrap_err(),
            Error::Shape
        );
        assert_eq!(
            select(&[], &[], &[f64::NAN; 48], &[1.0; 48], false, || panic!(
                "not called"
            ))
            .unwrap_err(),
            Error::Quadrature
        );
        assert_eq!(
            select(&[], &[], &[0.0; 48], &[1.0; 47], false, || panic!(
                "not called"
            ))
            .unwrap_err(),
            Error::Shape
        );
    }

    #[test]
    fn size_rule_and_no_high_rows_decline_without_calculation() {
        for size in [0, MIN_SIZE - 1] {
            assert!(select(
                &vec![0.0; size],
                &vec![5.0; size],
                &[0.0; 48],
                &[1.0; 48],
                true,
                || panic!("not called")
            )
            .unwrap()
            .is_none());
        }
        assert!(select(
            &vec![0.0; MIN_SIZE],
            &vec![4.0; MIN_SIZE],
            &[0.0; 48],
            &[1.0; 48],
            true,
            || panic!("not called")
        )
        .unwrap()
        .is_none());
        assert!(select(
            &vec![0.0; MIN_SIZE],
            &vec![5.0; MIN_SIZE],
            &[0.0; 47],
            &[1.0; 47],
            true,
            || panic!("not called")
        )
        .unwrap()
        .is_none());
    }

    #[test]
    fn malformed_or_nonfinite_computed_output_declines() {
        let left = vec![0.0; MIN_SIZE];
        let right = vec![5.0; MIN_SIZE];
        for values in [
            vec![1.0; MIN_SIZE - 1],
            vec![f64::NAN; MIN_SIZE],
            vec![-1.0; MIN_SIZE],
        ] {
            assert!(select(&left, &right, &[0.0; 48], &[1.0; 48], true, || Ok((
                values,
                count(MIN_SIZE, MIN_SIZE)
            )))
            .unwrap()
            .is_none());
        }
    }
}
