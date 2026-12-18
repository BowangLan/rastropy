//! Matplotlib BboxBase.count_contains on packed display coordinates.
//! No aggregation or reordering of floating-point values, just an integer sum.
use crate::wcs_cache::matrix;
use numpy::PyReadonlyArray2;
use pyo3::prelude::*;

fn scalar(points: &[f64], [left, bottom, right, top]: [f64; 4]) -> usize {
    points
        .chunks_exact(2)
        .map(|p| ((left < p[0]) & (p[0] < right) & (bottom < p[1]) & (p[1] < top)) as usize)
        .sum()
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2")]
unsafe fn packed(points: &[f64], bounds: [f64; 4]) -> usize {
    use std::arch::x86_64::*;
    let low = _mm256_setr_pd(bounds[0], bounds[1], bounds[0], bounds[1]);
    let high = _mm256_setr_pd(bounds[2], bounds[3], bounds[2], bounds[3]);
    let mut totals = _mm256_setzero_si256();
    let mut chunks = points.chunks_exact(4);
    for pair in &mut chunks {
        // SAFETY: each chunk has exactly four aligned f64s. The 256-bit
        // load itself needs no additional alignment.
        let xy = unsafe { _mm256_loadu_pd(pair.as_ptr()) };
        let gt = _mm256_cmp_pd::<_CMP_LT_OQ>(low, xy);
        let lt = _mm256_cmp_pd::<_CMP_LT_OQ>(xy, high);
        let ok = _mm256_and_pd(gt, lt);
        // In each 128-bit half, copy the y mask into the x lane.
        let y = _mm256_permute_pd::<0b1111>(ok);
        let both = _mm256_castpd_si256(_mm256_and_pd(ok, y));
        // True is all ones (-1). Count only lanes 0 and 2 at the end.
        totals = _mm256_sub_epi64(totals, both);
    }
    let a = _mm256_extract_epi64::<0>(totals) as usize;
    let b = _mm256_extract_epi64::<2>(totals) as usize;
    a + b + scalar(chunks.remainder(), bounds)
}

#[pyfunction]
pub(crate) fn count_inside_box(
    points: PyReadonlyArray2<'_, f64>,
    bounds: [f64; 4],
) -> PyResult<Option<usize>> {
    let points = matrix(&points)?;
    if !crate::short_stack_mad::short_stack_fp_supported() {
        return Ok(None);
    }
    #[cfg(target_arch = "x86_64")]
    if is_x86_feature_detected!("avx2") {
        // SAFETY: CPU feature checked here, length at most 2^24 pairs.
        return Ok(Some(unsafe { packed(points, bounds) }));
    }
    Ok(Some(scalar(points, bounds)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ordered_open_intervals() {
        let tiny = f64::from_bits(1);
        let bounds = [-1., 0., 1., 1.];
        let cases = [
            f64::NAN,
            -f64::INFINITY,
            -1.,
            -tiny,
            -0.,
            0.,
            tiny,
            0.5,
            1.,
            f64::INFINITY,
        ];
        let mut points = Vec::new();
        for x in cases {
            for y in cases {
                points.extend([x, y]);
                #[cfg(target_arch = "x86_64")]
                if is_x86_feature_detected!("avx2") {
                    // SAFETY: feature checked above.
                    assert_eq!(unsafe { packed(&points, bounds) }, scalar(&points, bounds));
                }
            }
        }
        assert_eq!(scalar(&points, bounds), 10);
        assert_eq!(scalar(&points, [0., 0., 0., 1.]), 0);
    }
}
