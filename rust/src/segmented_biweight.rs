//! Tukey biweight reductions for variable-length catalog groups and image boxes.
//! NumPy uses a pairwise tree for fast axes and scalar adds for a slow axis.
//! Astropy squares a scalar denominator for groups and an array for axes.
use numpy::{IntoPyArray, PyArray1, PyReadonlyArray1};
use pyo3::{exceptions::PyValueError, prelude::*};

const MAX_WIDTH: usize = 4096;
const MAX_VALUES: usize = 32_000_000;
const MAX_GROUPS: usize = 4_000_000;

#[derive(Clone, Copy, PartialEq)]
enum Mode {
    Groups,
    Contiguous,
    Strided,
}

#[derive(Clone, Copy)]
struct Reduction {
    variance: bool,
    modified: bool,
    skip_nan: bool,
    mode: Mode,
}

#[derive(Default)]
struct Work {
    scratch: Vec<f64>,
    first: Vec<f64>,
    second: Vec<f64>,
}

impl Reduction {
    fn sum(self, x: &[f64]) -> f64 {
        if self.mode == Mode::Strided {
            x.iter().fold(0.0, |a, b| a + b)
        } else {
            0.0 + crate::pairwise_sum(x)
        }
    }

    fn segment(self, x: &[f64], tmp: &mut Work) -> Option<f64> {
        if x.is_empty() || x.len() > MAX_WIDTH {
            return None;
        }
        tmp.scratch.clear();
        for &v in x {
            if self.skip_nan && v.is_nan() {
                continue;
            }
            if !v.is_finite() || (v != 0.0 && !(1e-30..=1e30).contains(&v.abs())) {
                return None;
            }
            tmp.scratch.push(v);
        }
        let n = tmp.scratch.len();
        if n == 0 {
            // np.nanmedian has an observable all-NaN warning.
            return None;
        }
        let center = crate::exact_median(&mut tmp.scratch);
        for v in tmp.scratch.iter_mut() {
            *v = (*v - center).abs();
        }
        let mad = crate::exact_median(&mut tmp.scratch);
        if mad == 0.0 {
            return Some(if self.variance { 0.0 } else { center });
        }
        if mad < 1e-40 {
            return None;
        }
        let scale = if self.variance { 9.0 } else { 6.0 } * mad;
        tmp.first.clear();
        tmp.second.clear();
        let mut accepted = 0usize;
        for &value in x {
            let (a, b) = if value.is_nan() {
                (0.0, 0.0)
            } else {
                let d = value - center;
                let u = d / scale;
                // The reference computes powers before masking. Don't omit
                // operations that could overflow or warn.
                if u.abs() > 1e20 {
                    return None;
                }
                if u.abs() >= 1.0 {
                    (0.0, 0.0)
                } else {
                    accepted += 1;
                    let z = u * u;
                    let w = 1.0 - z;
                    if self.variance {
                        // Match the audited NumPy power ufunc. Don't allow
                        // LLVM to substitute a repeated-squaring expression.
                        let fourth = w.powf(std::hint::black_box(4.0));
                        (d * d * fourth, w * (1.0 - 5.0 * z))
                    } else {
                        let square = w * w;
                        (d * square, square)
                    }
                }
            };
            // Keep every lane, even for excluded or NaN values. Removing
            // them changes the reduction tree.
            tmp.first.push(a);
            tmp.second.push(b);
        }
        let p = self.sum(&tmp.first);
        let q = self.sum(&tmp.second);
        if q.abs() < 1e-10 {
            return None;
        }
        let answer = if self.variance {
            let count = if self.modified { accepted } else { n };
            let denominator = if self.mode == Mode::Groups {
                q.abs().powf(std::hint::black_box(2.0))
            } else {
                q * q
            };
            count as f64 * p / denominator
        } else {
            center + p / q
        };
        answer.is_finite().then_some(answer)
    }

    fn run(self, data: &[f64], indices: &[isize]) -> Option<Vec<f64>> {
        let mut tmp = Work::default();
        let mut out = Vec::with_capacity(indices.len() - 1);
        for w in indices.windows(2) {
            out.push(self.segment(&data[w[0] as usize..w[1] as usize], &mut tmp)?);
        }
        Some(out)
    }
}

#[pyfunction]
pub fn segmented_biweight<'py>(
    py: Python<'py>,
    values: PyReadonlyArray1<'py, f64>,
    boundaries: PyReadonlyArray1<'py, isize>,
    mode: &str,
    variance: bool,
    modified: bool,
    skip_nan: bool,
) -> PyResult<Option<Bound<'py, PyArray1<f64>>>> {
    let mode = match mode {
        "groups" => Mode::Groups,
        "contiguous" => Mode::Contiguous,
        "strided" => Mode::Strided,
        _ => return Err(PyValueError::new_err("unknown biweight reduction order")),
    };
    use numpy::PyUntypedArrayMethods;
    if !crate::short_stack_mad::short_stack_fp_supported()
        || values.len() > MAX_VALUES
        || boundaries.len() > MAX_GROUPS + 1
    {
        return Ok(None);
    }
    let data = crate::owned_f64(&values)?;
    let indices = crate::grouped::owned_indices(&boundaries)?;
    if indices.len() < 2
        || indices[0] != 0
        || indices.last().copied() != Some(data.len() as isize)
        || indices.windows(2).any(|w| w[0] < 0 || w[0] >= w[1])
    {
        return Err(PyValueError::new_err(
            "biweight boundaries must strictly partition all rows",
        ));
    }
    let reduction = Reduction {
        variance,
        modified,
        skip_nan,
        mode,
    };
    Ok(py
        .detach(move || reduction.run(&data, &indices))
        .map(|v| v.into_pyarray(py)))
}

#[cfg(test)]
mod tests {
    use super::*;
    fn grouped(variance: bool) -> Reduction {
        Reduction {
            variance,
            modified: false,
            skip_nan: false,
            mode: Mode::Groups,
        }
    }
    #[test]
    fn zero_mad_and_reusable_work() {
        let data = [-0.0, 2.0, 2.0, 2.0, 90.0, 0.0, 1.0, 2.0, 3.0];
        for (var, expected) in [
            (false, vec![0.0_f64, 2.0, 1.5]),
            (true, vec![0.0, 0.0, 1.3647687640097386]),
        ] {
            let out = grouped(var).run(&data, &[0, 1, 5, 9]).unwrap();
            for (x, y) in out.iter().zip(expected) {
                assert_eq!(x.to_bits(), y.to_bits());
            }
        }
    }
    #[test]
    fn bad_segment_declines_entire_partition() {
        for v in [f64::NAN, f64::INFINITY, -1e55, 1e-108] {
            assert!(grouped(true).run(&[1.0, 2.0, 3.0, v], &[0, 2, 4]).is_none());
        }
        let skip = Reduction {
            skip_nan: true,
            ..grouped(false)
        };
        assert_eq!(skip.run(&[1., f64::NAN, 3.], &[0, 3]).unwrap(), [2.0]);
        assert!(skip.run(&[1., f64::NAN], &[0, 1, 2]).is_none());
        assert!(grouped(false).run(&[1.; 4097], &[0, 4097]).is_none());
    }
    #[test]
    fn exact_cutoff_and_rejection_do_not_shift_lanes() {
        let mut work = Work::default();
        let data = [0., -1., 1., -2., 9., -9., 0., 0., 1.];
        assert_eq!(
            grouped(false).segment(&[-1., 0., 1., 6., -6.], &mut work),
            Some(0.0)
        );
        let normal = grouped(true).segment(&data, &mut work).unwrap();
        assert_eq!(work.first.len(), data.len());
        assert_eq!(work.first[4..6], [0., 0.]);
        let modified = Reduction {
            modified: true,
            ..grouped(true)
        }
        .segment(&data, &mut work)
        .unwrap();
        assert!(modified < normal && modified > 0.);
    }
}
