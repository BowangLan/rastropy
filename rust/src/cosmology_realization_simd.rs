//! Unexecuted guarded AVX2 proposal. No production binding, FMA, or result cache.
use crate::baseline_math::{tiny_interval, Model, Polynomial, SAMPLES};

#[cfg(target_arch = "x86")]
use std::arch::x86::*;
#[cfg(target_arch = "x86_64")]
use std::arch::x86_64::*;

pub fn avx2_available() -> bool {
    #[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
    {
        std::is_x86_feature_detected!("avx2")
    }
    #[cfg(not(any(target_arch = "x86", target_arch = "x86_64")))]
    {
        false
    }
}

pub struct ZeroAnchor51<'a> {
    polynomial: &'a Polynomial,
    a: [f64; SAMPLES + 3],
    twice_a: [f64; SAMPLES + 3],
    vector_coefficients_finite: bool,
}

#[cfg(test)]
#[derive(Debug, Default, PartialEq, Eq)]
pub struct ArithmeticCounts {
    pub rows: usize,
    pub vector_blocks: usize,
    pub vector_rows: usize,
    pub scalar_rows: usize,
    pub avx2_detected: bool,
}

#[derive(Debug, Default, PartialEq, Eq)]
pub struct Counts {
    pub rows: usize,
    pub equal_rows: usize,
    pub tiny_rows: usize,
    pub quadrature_rows: usize,
    pub chebyshev_rows: usize,
    pub invalid_candidate_rows: usize,
    pub zero_anchor_setups: usize,
    pub vector_blocks: usize,
    pub vector_candidate_rows: usize,
    pub scalar_candidate_rows: usize,
    pub avx2_detected: bool,
}

impl<'a> ZeroAnchor51<'a> {
    pub fn new(polynomial: &'a Polynomial) -> Self {
        let mut a = [0.0; SAMPLES + 3];
        let mut twice_a = [0.0; SAMPLES + 3];
        let u = -1.0;
        for k in (1..polynomial.antiderivative.len()).rev() {
            a[k] = polynomial.antiderivative[k] + 2.0 * u * a[k + 1] - a[k + 2];
        }
        for k in 1..a.len() {
            // Hoist precisely the old rounded 2.0*A operand, not a reassociation.
            twice_a[k] = 2.0 * a[k];
        }
        let vector_coefficients_finite = a.iter().chain(&twice_a).all(|v| v.is_finite());
        Self {
            polynomial,
            a,
            twice_a,
            vector_coefficients_finite,
        }
    }

    pub fn zero_supported(left: f64, right: f64) -> bool {
        left.is_finite()
            && right.is_finite()
            && (0.0..=4.0).contains(&left)
            && (0.0..=4.0).contains(&right)
            && (left == 0.0 || right == 0.0)
    }

    pub fn vector_row_supported(left: f64, right: f64) -> bool {
        Self::zero_supported(left, right) && left != right && !tiny_interval(left, right)
    }

    pub fn interval(&self, left: f64, right: f64) -> f64 {
        if left == right {
            return 0.0;
        }
        if !Self::zero_supported(left, right) {
            return self.polynomial.interval(left, right);
        }
        let b = if left < right { right } else { left };
        let v = b / 2.0 - 1.0;
        let mut d1 = 0.0;
        let mut d2 = 0.0;
        for k in (1..self.polynomial.antiderivative.len()).rev() {
            let dk = 2.0 * v * d1 + self.twice_a[k + 1] - d2;
            d2 = d1;
            d1 = dk;
        }
        (right - left) * (self.a[1] + v * d1 - d2)
    }

    // Only called by the checked safe wrapper after runtime feature detection.
    #[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
    #[target_feature(enable = "avx2")]
    unsafe fn vector_four(&self, v: &[f64; 4], width: &[f64; 4]) -> [f64; 4] {
        let mut output = [0.0; 4];
        // SAFETY: both inputs and output are initialized owned [f64;4] arrays;
        // loadu/storeu access exactly their four elements and need no32B alignment.
        // The caller checked CPU+OS AVX2 availability. No FMA intrinsic is used.
        unsafe {
            let v4 = _mm256_loadu_pd(v.as_ptr());
            let w4 = _mm256_loadu_pd(width.as_ptr());
            let two = _mm256_set1_pd(2.0);
            let mut d1 = _mm256_setzero_pd();
            let mut d2 = _mm256_setzero_pd();
            for k in (1..self.polynomial.antiderivative.len()).rev() {
                let product = _mm256_mul_pd(_mm256_mul_pd(two, v4), d1);
                let sum = _mm256_add_pd(product, _mm256_set1_pd(self.twice_a[k + 1]));
                let dk = _mm256_sub_pd(sum, d2);
                d2 = d1;
                d1 = dk;
            }
            let first = _mm256_add_pd(_mm256_set1_pd(self.a[1]), _mm256_mul_pd(v4, d1));
            let value = _mm256_mul_pd(w4, _mm256_sub_pd(first, d2));
            _mm256_storeu_pd(output.as_mut_ptr(), value);
        }
        output
    }

    fn try_four(&self, left: &[f64; 4], right: &[f64; 4], allow_avx2: bool) -> Option<[f64; 4]> {
        if !allow_avx2
            || !self.vector_coefficients_finite
            || !left
                .iter()
                .zip(right)
                .all(|(&a, &b)| Self::vector_row_supported(a, b))
        {
            return None;
        }
        #[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
        if avx2_available() {
            let mut v = [0.0; 4];
            let mut width = [0.0; 4];
            for lane in 0..4 {
                let b = if left[lane] < right[lane] {
                    right[lane]
                } else {
                    left[lane]
                };
                // Same scalar endpoint/width expressions as the original.
                v[lane] = b / 2.0 - 1.0;
                width[lane] = right[lane] - left[lane];
            }
            // SAFETY: the checked arrays and feature detection satisfy vector_four.
            return Some(unsafe { self.vector_four(&v, &width) });
        }
        None
    }

    // Raw polynomial candidates are exposed separately so negative/basis tests
    // cannot hide a vector arithmetic discrepancy behind quadrature fallback.
    #[cfg(test)]
    pub fn candidates(
        &self,
        left: &[f64],
        right: &[f64],
        allow_avx2: bool,
    ) -> (Vec<f64>, ArithmeticCounts) {
        assert_eq!(left.len(), right.len());
        let mut count = ArithmeticCounts {
            rows: left.len(),
            avx2_detected: avx2_available(),
            ..ArithmeticCounts::default()
        };
        let mut output = Vec::with_capacity(left.len());
        for (aa, bb) in left.chunks_exact(4).zip(right.chunks_exact(4)) {
            let a: [f64; 4] = aa.try_into().expect("exact four-element chunk");
            let b: [f64; 4] = bb.try_into().expect("exact four-element chunk");
            if let Some(value) = self.try_four(&a, &b, allow_avx2) {
                output.extend(value);
                count.vector_blocks += 1;
                count.vector_rows += 4;
            } else {
                output.extend(a.iter().zip(&b).map(|(&a, &b)| self.interval(a, b)));
                count.scalar_rows += 4;
            }
        }
        let start = left.len() - left.len() % 4;
        for (&a, &b) in left[start..].iter().zip(&right[start..]) {
            output.push(self.interval(a, b));
            count.scalar_rows += 1;
        }
        (output, count)
    }
}

#[allow(clippy::too_many_arguments)]
fn finish_candidate(
    candidate: f64,
    a: f64,
    b: f64,
    model: &Model,
    nodes: &[f64],
    weights: &[f64],
    lookback: bool,
    count: &mut Counts,
) -> f64 {
    if candidate.is_finite() && candidate.signum() == (b - a).signum() {
        count.chebyshev_rows += 1;
        candidate
    } else {
        count.invalid_candidate_rows += 1;
        count.quadrature_rows += 1;
        model.quadrature(a, b, nodes, weights, lookback)
    }
}

#[allow(clippy::too_many_arguments)]
fn scalar_row(
    zero: &ZeroAnchor51<'_>,
    a: f64,
    b: f64,
    model: &Model,
    nodes: &[f64],
    weights: &[f64],
    lookback: bool,
    count: &mut Counts,
) -> f64 {
    if a == b {
        count.equal_rows += 1;
        0.0
    } else if tiny_interval(a, b) {
        count.tiny_rows += 1;
        count.quadrature_rows += 1;
        model.quadrature(a, b, nodes, weights, lookback)
    } else {
        count.scalar_candidate_rows += 1;
        finish_candidate(
            zero.interval(a, b),
            a,
            b,
            model,
            nodes,
            weights,
            lookback,
            count,
        )
    }
}

// Standalone integration CONCEPT: existing row decisions, not a new native ABI.
#[allow(clippy::too_many_arguments)]
pub fn rows(
    polynomial: &Polynomial,
    model: &Model,
    left: &[f64],
    right: &[f64],
    nodes: &[f64],
    weights: &[f64],
    lookback: bool,
    allow_avx2: bool,
) -> (Vec<f64>, Counts) {
    assert_eq!(left.len(), right.len());
    let zero = ZeroAnchor51::new(polynomial);
    let mut count = Counts {
        rows: left.len(),
        zero_anchor_setups: 1,
        avx2_detected: avx2_available(),
        ..Counts::default()
    };
    let mut output = Vec::with_capacity(left.len());
    for (aa, bb) in left.chunks_exact(4).zip(right.chunks_exact(4)) {
        let a: [f64; 4] = aa.try_into().expect("exact four-element chunk");
        let b: [f64; 4] = bb.try_into().expect("exact four-element chunk");
        if let Some(value) = zero.try_four(&a, &b, allow_avx2) {
            count.vector_blocks += 1;
            count.vector_candidate_rows += 4;
            for lane in 0..4 {
                output.push(finish_candidate(
                    value[lane],
                    a[lane],
                    b[lane],
                    model,
                    nodes,
                    weights,
                    lookback,
                    &mut count,
                ));
            }
        } else {
            for (&a, &b) in a.iter().zip(&b) {
                output.push(scalar_row(
                    &zero, a, b, model, nodes, weights, lookback, &mut count,
                ));
            }
        }
    }
    let start = left.len() - left.len() % 4;
    for (&a, &b) in left[start..].iter().zip(&right[start..]) {
        output.push(scalar_row(
            &zero, a, b, model, nodes, weights, lookback, &mut count,
        ));
    }
    (output, count)
}
