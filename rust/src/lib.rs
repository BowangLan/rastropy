//! Pure numeric kernels. Python validates the supported domain before dispatch.
//! No fast-math or aliases into Python-owned mutable data.
//! Explicit EPV00 scopes additionally own bounded exact-byte reuse caches.
mod angle_format;
mod angle_lists;
mod angle_parse;
mod apparent;
mod blocks;
mod bls;
mod bootstrap;
mod convolution;
mod coordinates;
mod cosmology;
mod cosmology_realization;
mod cube_moments;
mod curved_distance;
mod cutouts;
mod default_mean;
mod display;
mod distance_scales;
mod ecsv;
mod ecsv_read;
mod ephemeris_cache;
mod epoch_rows;
mod event_blocks;
mod fft_planes;
mod flat_distance;
mod flat_model;
mod image_limits;
mod interpolate;
mod lacosmic;
mod lens_ensemble;
mod lensing_kde;
mod measure_blocks;
mod plot;
mod pnm06a_cache;
// Retain the byte-identical validation probes; production uses fit/interval only.
#[cfg_attr(not(test), allow(dead_code))]
mod cosmology_realization_fixtures;
#[cfg_attr(not(test), allow(dead_code))]
mod cosmology_realization_math;
mod cosmology_realization_simd;
#[cfg(test)]
mod cosmology_realization_simd_tests;
use cosmology_realization_fixtures as fixtures53;
use cosmology_realization_math as baseline_math;
use cosmology_realization_simd as baseline_simd;
mod asimov;
mod ccd;
mod ccd_arithmetic;
mod cosmology_zero_tail;
mod exposure;
mod fits_bits;
mod fits_columns;
mod fits_fields;
mod fits_getheader;
mod fits_getval;
mod fits_header_copy;
mod fits_image;
mod fits_masks;
mod fits_pack;
mod fits_text;
mod fits_valid;
mod fixed_width;
mod flat_mask;
mod flux_stat;
mod frame_copy;
mod fused_stack;
mod gammapy_covariance;
mod gap_mask;
mod gaussian;
mod gaussian_line;
mod geodetic;
mod geometry;
mod grouped;
mod grouped_clip;
mod grouped_f32;
mod histogram;
mod hstack;
mod index_dense;
mod index_lookup;
mod index_order;
mod jackknife;
mod lomb_scargle;
mod metadata_copy;
mod nan_segmented;
mod nearest;
mod parquet;
mod polynomial;
mod quadrature;
mod quantity;
mod quantity_scalar;
mod record_gather;
mod region_copy;
mod robust;
mod segmented_biweight;
mod separable_median;
mod short_stack_mad;
mod sigma_axis;
mod sigma_state;
mod sky_batch;
mod sky_search;
mod space_motion;
mod spatial_median;
mod spectral;
mod stack;
mod table;
mod table_duplicates;
mod table_rows;
mod table_runs;
mod table_sort;
#[path = "cosmology_zero_tail64.rs"]
mod tail64;
mod time_input;
mod time_objects;
mod time_scale;
mod time_text;
mod timefmt;
mod timeseries_fp;
mod uncertainty;
mod unit_system;
mod unit_text;
mod vincenty;
mod wcs;
mod wcs_axes;
mod wcs_cache;
mod wcs_components;
mod wcs_header;
mod wcs_overlay;
mod wcs_roundtrip;
mod wcs_sample;
mod wstat;
mod zscale;

use numpy::{IntoPyArray, PyArray1, PyReadonlyArray1};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyDict;

/// Verify alignment before numpy-rust creates a Rust slice, then own the data.
/// NumPy allows C-contiguous but unaligned buffers; contiguity alone is unsafe.
pub(crate) fn owned_f64<D: numpy::ndarray::Dimension>(
    array: &numpy::PyReadonlyArray<'_, f64, D>,
) -> PyResult<Vec<f64>> {
    use numpy::PyArrayMethods;
    if array.data().align_offset(std::mem::align_of::<f64>()) != 0 {
        return Err(PyValueError::new_err("native arrays must be aligned"));
    }
    Ok(array.as_slice()?.to_vec())
}

fn exact_median(values: &mut [f64]) -> f64 {
    let n = values.len();
    if n == 0 {
        return f64::NAN;
    }
    let middle = n / 2;
    let (lower, upper, _) = values.select_nth_unstable_by(middle, |a, b| a.total_cmp(b));
    // NumPy median takes a mean of its selected one/two values. The
    // summation identity +0 normalizes selected -0, before division (whose
    // own signed underflow must be preserved).
    if n % 2 == 1 {
        0.0 + *upper
    } else {
        (0.0 + (lower.iter().copied().reduce(f64::max).unwrap() + *upper)) / 2.0
    }
}

#[pyfunction]
fn median_absolute_deviation<'py>(
    py: Python<'py>,
    values: PyReadonlyArray1<'py, f64>,
) -> PyResult<f64> {
    let mut owned = crate::owned_f64(&values)?;
    if owned.is_empty() || owned.iter().any(|x| !x.is_finite() || x.abs() >= 1e100) {
        return Err(PyValueError::new_err(
            "native MAD requires nonempty finite values with absolute value < 1e100",
        ));
    }
    Ok(py.detach(move || {
        let center = exact_median(&mut owned);
        for value in &mut owned {
            *value = (*value - center).abs();
        }
        exact_median(&mut owned)
    }))
}

// Same bounded pairwise structure as NumPy's float64 reduction, without SIMD
// reassociation. The wrapper falls back when a threshold comparison is unstable.
fn pairwise_sum(values: &[f64]) -> f64 {
    let n = values.len();
    if n < 8 {
        return values.iter().fold(-0.0, |sum, value| sum + value);
    }
    if n <= 128 {
        let mut accum = [0.0; 8];
        accum.copy_from_slice(&values[..8]);
        let stop = n - n % 8;
        for chunk in values[8..stop].chunks_exact(8) {
            for i in 0..8 {
                accum[i] += chunk[i];
            }
        }
        let mut result = ((accum[0] + accum[1]) + (accum[2] + accum[3]))
            + ((accum[4] + accum[5]) + (accum[6] + accum[7]));
        for value in &values[stop..] {
            result += value;
        }
        result
    } else {
        let middle = (n / 2) - (n / 2) % 8;
        pairwise_sum(&values[..middle]) + pairwise_sum(&values[middle..])
    }
}

struct Clipped {
    mask: Vec<bool>,
    lower: f64,
    upper: f64,
    accepted: Vec<f64>,
}

struct ClipState<T = f64> {
    accepted: Vec<T>,
    lower: T,
    upper: T,
    iterations: usize,
}

// On the supported NumPy profile non-native float64 reductions convert
// blocks of 8192 elements, then add each pairwise subtotal to the accumulator.
// Native, contiguous input reduces the entire sequence in one tree.
fn clip_sum(values: &[f64], swapped: bool) -> f64 {
    if swapped {
        values
            .chunks(8192)
            .fold(0.0, |sum, part| sum + pairwise_sum(part))
    } else {
        0.0 + pairwise_sum(values)
    }
}

fn variance(values: &[f64], mean: f64, ddof: usize, scratch: &mut Vec<f64>, swapped: bool) -> f64 {
    scratch.clear();
    scratch.extend(values.iter().map(|v| (v - mean) * (v - mean)));
    clip_sum(scratch, swapped) / (values.len() - ddof) as f64
}

fn clip_iterative(
    values: &[f64],
    sigma_lower: f64,
    sigma_upper: f64,
    maxiters: usize,
    median_center: bool,
    mad_scale: bool,
) -> Option<Clipped> {
    let ClipState {
        accepted,
        lower,
        upper,
        ..
    } = clip_owned(
        values.to_vec(),
        sigma_lower,
        sigma_upper,
        maxiters,
        median_center,
        mad_scale,
        false,
    )?;
    let mask: Vec<bool> = values.iter().map(|v| *v < lower || *v > upper).collect();
    if mask.iter().filter(|v| !**v).count() != accepted.len() {
        return None;
    }
    Some(Clipped {
        mask,
        lower,
        upper,
        accepted,
    })
}

/// Keep the cumulative survivor sequence and the final interval separately.
/// Astropy uses the former for unmasked results and the latter for masks.
fn clip_owned(
    mut accepted: Vec<f64>,
    sigma_lower: f64,
    sigma_upper: f64,
    maxiters: usize,
    median_center: bool,
    mad_scale: bool,
    swapped: bool,
) -> Option<ClipState> {
    let values = &accepted;
    let scale = values.iter().map(|x| x.abs()).fold(0.0, f64::max);
    let guard = 128.0 * f64::EPSILON * scale * (values.len() as f64).log2().max(1.0);
    let mut scratch = Vec::with_capacity(values.len());
    let (mut lower, mut upper) = (f64::NAN, f64::NAN);
    let mut iterations = 0;
    for iteration in 1..=maxiters {
        iterations = iteration;
        if accepted.is_empty() {
            return None;
        }
        // Selection must not reorder accepted: NumPy std reduction preserves
        // source order, even when median is the clipping center.
        let mean = if median_center && mad_scale {
            0.0
        } else {
            clip_sum(&accepted, swapped) / accepted.len() as f64
        };
        let median = if median_center || mad_scale {
            scratch.clear();
            scratch.extend_from_slice(&accepted);
            exact_median(&mut scratch)
        } else {
            0.0
        };
        let center = if median_center { median } else { mean };
        let std = if mad_scale {
            scratch.clear();
            scratch.extend(accepted.iter().map(|v| (v - median).abs()));
            exact_median(&mut scratch) * 1.482602218505602
        } else {
            variance(&accepted, mean, 0, &mut scratch, swapped).sqrt()
        };
        lower = center - sigma_lower * std;
        upper = center + sigma_upper * std;
        if !lower.is_finite() || !upper.is_finite() {
            return None;
        }
        if accepted
            .iter()
            .any(|v| (*v - lower).abs() <= guard || (*v - upper).abs() <= guard)
        {
            return None;
        }
        let previous = accepted.len();
        accepted.retain(|v| *v >= lower && *v <= upper);
        if previous == accepted.len() {
            break;
        }
    }
    Some(ClipState {
        iterations,
        lower,
        upper,
        accepted,
    })
}

fn validate_clipping(values: &[f64], lower: f64, upper: f64, maxiters: usize) -> PyResult<()> {
    if values.is_empty()
        || maxiters == 0
        || !lower.is_finite()
        || !upper.is_finite()
        || lower <= 0.0
        || upper <= 0.0
        || values.iter().any(|x| !x.is_finite() || x.abs() >= 1e100)
    {
        return Err(PyValueError::new_err(
            "native clipping requires bounded finite nonempty inputs",
        ));
    }
    Ok(())
}

type ClipResult<'py> = (Bound<'py, PyArray1<bool>>, f64, f64);

#[pyfunction(signature=(values, sigma_lower, sigma_upper, maxiters, median_center=false, mad_scale=false))]
fn sigma_clip_mean<'py>(
    py: Python<'py>,
    values: PyReadonlyArray1<'py, f64>,
    sigma_lower: f64,
    sigma_upper: f64,
    maxiters: usize,
    median_center: bool,
    mad_scale: bool,
) -> PyResult<Option<ClipResult<'py>>> {
    let owned = crate::owned_f64(&values)?;
    validate_clipping(&owned, sigma_lower, sigma_upper, maxiters)?;
    Ok(py
        .detach(move || {
            clip_iterative(
                &owned,
                sigma_lower,
                sigma_upper,
                maxiters,
                median_center,
                mad_scale,
            )
        })
        .map(|result| (result.mask.into_pyarray(py), result.lower, result.upper)))
}

#[pyfunction]
#[allow(clippy::too_many_arguments)] // mirrors the supported clipping controls
fn sigma_clipped_stats(
    py: Python<'_>,
    values: PyReadonlyArray1<'_, f64>,
    sigma_lower: f64,
    sigma_upper: f64,
    maxiters: usize,
    median_center: bool,
    mad_scale: bool,
    ddof: usize,
) -> PyResult<Option<(f64, f64, f64)>> {
    let owned = crate::owned_f64(&values)?;
    validate_clipping(&owned, sigma_lower, sigma_upper, maxiters)?;
    Ok(py.detach(move || {
        let mut clipped = clip_iterative(
            &owned,
            sigma_lower,
            sigma_upper,
            maxiters,
            median_center,
            mad_scale,
        )?;
        if clipped.accepted.len() <= ddof {
            return None;
        }
        let mean = pairwise_sum(&clipped.accepted) / clipped.accepted.len() as f64;
        let mut scratch = Vec::with_capacity(clipped.accepted.len());
        let std = variance(&clipped.accepted, mean, ddof, &mut scratch, false).sqrt();
        let median = exact_median(&mut clipped.accepted);
        Some((mean, median, std))
    }))
}

#[pyfunction]
fn median_absolute_deviation_axis<'py>(
    py: Python<'py>,
    values: PyReadonlyArray1<'py, f64>,
    outer: usize,
    length: usize,
    inner: usize,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let owned = crate::owned_f64(&values)?;
    let expected = outer.checked_mul(length).and_then(|n| n.checked_mul(inner));
    if expected != Some(owned.len())
        || length == 0
        || outer == 0
        || inner == 0
        || owned.iter().any(|x| !x.is_finite() || x.abs() >= 1e100)
    {
        return Err(PyValueError::new_err(
            "invalid native MAD reduction dimensions or data",
        ));
    }
    Ok(py
        .detach(move || {
            let mut result = Vec::with_capacity(outer * inner);
            let mut scratch = vec![0.0; length];
            for row in 0..outer {
                for col in 0..inner {
                    for (position, slot) in scratch.iter_mut().enumerate() {
                        *slot = owned[(row * length + position) * inner + col];
                    }
                    let center = exact_median(&mut scratch);
                    for value in &mut scratch {
                        *value = (*value - center).abs();
                    }
                    result.push(exact_median(&mut scratch));
                }
            }
            result
        })
        .into_pyarray(py))
}

fn interval_integral(
    left: f64,
    right: f64,
    om0: f64,
    w0: f64,
    nodes: &[f64],
    weights: &[f64],
) -> f64 {
    // Stable even when the two redshifts are adjacent representable numbers.
    let half = ((right - left) / (1.0 + left)).ln_1p() / 2.0;
    let start = left.ln_1p();
    let mut total = 0.0;
    for (&node, &weight) in nodes.iter().zip(weights) {
        let t = start + half * (node + 1.0);
        let inv_e =
            1.0 / (om0 * (3.0 * t).exp() + (1.0 - om0) * (3.0 * (1.0 + w0) * t).exp()).sqrt();
        total += weight * t.exp() * inv_e;
    }
    half * total
}

fn validate_quadrature(
    z: &[f64],
    om0: f64,
    w0: f64,
    nodes: &[f64],
    weights: &[f64],
) -> PyResult<()> {
    if nodes.len() != weights.len() || nodes.is_empty() {
        return Err(PyValueError::new_err("incompatible quadrature arrays"));
    }
    if !om0.is_finite()
        || !(0.05..=1.0).contains(&om0)
        || !w0.is_finite()
        || !(-2.0..=-0.3).contains(&w0)
        || z.iter()
            .any(|v| !v.is_finite() || !(0.0..=20.0).contains(v))
        || nodes
            .iter()
            .any(|v| !v.is_finite() || !(-1.0..=1.0).contains(v))
        || weights.iter().any(|v| !v.is_finite() || *v <= 0.0)
    {
        return Err(PyValueError::new_err(
            "quadrature arguments outside the validated native domain",
        ));
    }
    Ok(())
}

#[pyfunction]
fn wcdm_interval_integrals<'py>(
    py: Python<'py>,
    left: PyReadonlyArray1<'py, f64>,
    right: PyReadonlyArray1<'py, f64>,
    om0: f64,
    w0: f64,
    nodes: PyReadonlyArray1<'py, f64>,
    weights: PyReadonlyArray1<'py, f64>,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let left = crate::owned_f64(&left)?;
    let right = crate::owned_f64(&right)?;
    let nodes = crate::owned_f64(&nodes)?;
    let weights = crate::owned_f64(&weights)?;
    if left.len() != right.len() {
        return Err(PyValueError::new_err("incompatible redshift arrays"));
    }
    validate_quadrature(&left, om0, w0, &nodes, &weights)?;
    validate_quadrature(&right, om0, w0, &nodes, &weights)?;
    Ok(py
        .detach(move || {
            left.iter()
                .zip(&right)
                .map(|(&a, &b)| interval_integral(a, b, om0, w0, &nodes, &weights))
                .collect::<Vec<_>>()
        })
        .into_pyarray(py))
}

#[pyfunction]
fn wcdm_integrals<'py>(
    py: Python<'py>,
    z: PyReadonlyArray1<'py, f64>,
    om0: f64,
    w0: f64,
    nodes: PyReadonlyArray1<'py, f64>,
    weights: PyReadonlyArray1<'py, f64>,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let z = crate::owned_f64(&z)?;
    let nodes = crate::owned_f64(&nodes)?;
    let weights = crate::owned_f64(&weights)?;
    validate_quadrature(&z, om0, w0, &nodes, &weights)?;
    Ok(py
        .detach(move || {
            z.iter()
                .map(|&right| interval_integral(0.0, right, om0, w0, &nodes, &weights))
                .collect::<Vec<_>>()
        })
        .into_pyarray(py))
}

#[pyfunction]
fn build_info(py: Python<'_>) -> PyResult<Bound<'_, PyDict>> {
    let info = PyDict::new(py);
    #[cfg(rastropy_bls_dense_trial)]
    info.set_item(
        "bls_dense_trials",
        bls::DENSE_TRIALS.load(std::sync::atomic::Ordering::Relaxed),
    )?;
    #[cfg(rastropy_bls_wide_trial)]
    info.set_item(
        "bls_wide_trials",
        bls::WIDE_TRIALS.load(std::sync::atomic::Ordering::Relaxed),
    )?;
    info.set_item("crate_version", env!("CARGO_PKG_VERSION"))?;
    info.set_item("debug_assertions", cfg!(debug_assertions))?;
    info.set_item("profile", env!("RASTROPY_PROFILE"))?;
    info.set_item("opt_level", env!("RASTROPY_OPT_LEVEL"))?;
    info.set_item("target", env!("RASTROPY_TARGET"))?;
    // Retain the legacy count for serial kernels. A build-level dictionary
    // cannot report the number of threads used by an individual call.
    info.set_item("kernel_threads", 1)?;
    info.set_item("jackknife_variance_lanes", jackknife::variance_lanes())?;
    info.set_item("jackknife_variance_min_rows", jackknife::SIMD_MIN)?;
    info.set_item("lens_ensemble_default_workers", 1)?;
    info.set_item("lens_ensemble_max_workers", lens_ensemble::MAX_WORKERS)?;
    info.set_item(
        "threading",
        "serial kernels, with per-call parallelism for geometry, BLS and lens ensembles",
    )?;
    info.set_item("fast_math", false)?;
    Ok(info)
}

#[pymodule]
fn _native(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(gaussian::gaussian_xy, module)?)?;
    module.add_function(wrap_pyfunction!(gaussian_line::gaussian_line, module)?)?;
    module.add_function(wrap_pyfunction!(
        gaussian_line::gaussian_line_derivatives,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(quadrature::gaussian_nodes, module)?)?;
    module.add_function(wrap_pyfunction!(quadrature::gaussian_integrals, module)?)?;
    module.add_function(wrap_pyfunction!(cutouts::stamp_intervals, module)?)?;
    module.add_function(wrap_pyfunction!(cutouts::centroid_stamps, module)?)?;
    module.add_function(wrap_pyfunction!(gaussian::gaussian_stamps, module)?)?;
    module.add_function(wrap_pyfunction!(gaussian::gaussian_image, module)?)?;
    module.add_function(wrap_pyfunction!(
        separable_median::separable_median,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(spatial_median::reflected_median, module)?)?;
    module.add_function(wrap_pyfunction!(ccd::ccd_deviation, module)?)?;
    module.add_function(wrap_pyfunction!(ccd::ccd_clean, module)?)?;
    module.add_function(wrap_pyfunction!(lacosmic::lacosmic, module)?)?;
    module.add_function(wrap_pyfunction!(
        spatial_median::reflected_median_info,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(uncertainty::stddev_factor, module)?)?;
    module.add_function(wrap_pyfunction!(uncertainty::independent_stddev, module)?)?;
    module.add_function(wrap_pyfunction!(ccd_arithmetic::ccd_arithmetic, module)?)?;
    module.add_function(wrap_pyfunction!(polynomial::polynomial_jacobian, module)?)?;
    module.add_function(wrap_pyfunction!(polynomial::polynomial_basis, module)?)?;
    module.add_function(wrap_pyfunction!(polynomial::polynomial_values, module)?)?;
    module.add_class::<unit_system::UnitNamespace>()?;
    module.add_function(wrap_pyfunction!(cube_moments::cube_moment, module)?)?;
    module.add_function(wrap_pyfunction!(unit_text::unit_expression, module)?)?;
    module.add_function(wrap_pyfunction!(unit_text::unit_candidates, module)?)?;
    module.add_function(wrap_pyfunction!(unit_text::unit_keys_match, module)?)?;
    module.add_function(wrap_pyfunction!(frame_copy::frame_info_copy, module)?)?;
    module.add_function(wrap_pyfunction!(
        wcs_components::wcs_components_copy,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(region_copy::region_copy, module)?)?;
    module.add_function(wrap_pyfunction!(metadata_copy::metadata_copy, module)?)?;
    module.add_function(wrap_pyfunction!(
        default_mean::default_nanmean_prepare,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(asimov::asimov_counts, module)?)?;
    module.add_function(wrap_pyfunction!(asimov::asimov_grid, module)?)?;
    module.add_function(wrap_pyfunction!(wcs_overlay::overlay_radians, module)?)?;
    module.add_function(wrap_pyfunction!(wcs_overlay::overlay_angles, module)?)?;
    module.add_function(wrap_pyfunction!(flux_stat::flux_statistics, module)?)?;
    module.add_function(wrap_pyfunction!(wstat::wstat_profile, module)?)?;
    module.add_function(wrap_pyfunction!(wstat::wstat_total, module)?)?;
    module.add_function(wrap_pyfunction!(
        gammapy_covariance::covariance_update,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        gammapy_covariance::covariance_extract,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(gap_mask::downsample_gap_keep, module)?)?;
    module.add_function(wrap_pyfunction!(index_dense::index_dense_relabel, module)?)?;
    module.add_function(wrap_pyfunction!(index_dense::table_list_positions, module)?)?;
    module.add_function(wrap_pyfunction!(
        record_gather::table_gather_records,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(index_lookup::index_lookup, module)?)?;
    module.add_function(wrap_pyfunction!(index_lookup::index_lookup_ascii, module)?)?;
    module.add_function(wrap_pyfunction!(index_lookup::time_index_bounds, module)?)?;
    module.add_function(wrap_pyfunction!(index_lookup::time_index_ordered, module)?)?;
    module.add_function(wrap_pyfunction!(index_order::index_order, module)?)?;
    module.add_function(wrap_pyfunction!(index_order::index_byte_order, module)?)?;
    module.add_function(wrap_pyfunction!(build_info, module)?)?;
    module.add_function(wrap_pyfunction!(angle_lists::angle_numbers, module)?)?;
    module.add_function(wrap_pyfunction!(angle_parse::skycoord_text_rows, module)?)?;
    module.add_function(wrap_pyfunction!(
        angle_parse::skycoord_decimal_degrees,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        angle_parse::skycoord_sexagesimal_components,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        angle_parse::angle_sexagesimal_components,
        module
    )?)?;
    ephemeris_cache::register(module)?;
    pnm06a_cache::register(module)?;
    module.add_function(wrap_pyfunction!(
        short_stack_mad::short_stack_mad_axis0,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        short_stack_mad::short_stack_fp_supported,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        timeseries_fp::arm_timeseries_fp_supported,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(grouped::segmented_reduce, module)?)?;
    module.add_function(wrap_pyfunction!(grouped_clip::segmented_sigma_f32, module)?)?;
    module.add_function(wrap_pyfunction!(grouped_clip::segmented_sigma_f64, module)?)?;
    module.add_function(wrap_pyfunction!(
        nan_segmented::masked::segmented_masked_reduce,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(grouped_f32::segmented_reduce_f32, module)?)?;
    module.add_function(wrap_pyfunction!(
        nan_segmented::segmented_nan_reduce_f64,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        nan_segmented::segmented_nan_reduce_f32,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(histogram::histogram_uniform, module)?)?;
    module.add_function(wrap_pyfunction!(bls::bls_likelihood, module)?)?;
    module.add_function(wrap_pyfunction!(stack::stack_bytes, module)?)?;
    module.add_function(wrap_pyfunction!(stack::stack_array, module)?)?;
    module.add_function(wrap_pyfunction!(geodetic::geodetic_xyz, module)?)?;
    module.add_function(wrap_pyfunction!(space_motion::motion_components, module)?)?;
    module.add_function(wrap_pyfunction!(hstack::hstack_names, module)?)?;
    module.add_function(wrap_pyfunction!(hstack::hstack_fields, module)?)?;
    module.add_function(wrap_pyfunction!(hstack::record_fields, module)?)?;
    module.add_function(wrap_pyfunction!(lomb_scargle::lomb_grid, module)?)?;
    module.add_function(wrap_pyfunction!(lomb_scargle::lomb_systems, module)?)?;
    module.add_function(wrap_pyfunction!(robust::biweight_estimate, module)?)?;
    module.add_function(wrap_pyfunction!(
        segmented_biweight::segmented_biweight,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(robust::bayesian_events, module)?)?;
    module.add_function(wrap_pyfunction!(measure_blocks::bayesian_measures, module)?)?;
    module.add_function(wrap_pyfunction!(measure_blocks::bayesian_visits, module)?)?;
    module.add_function(wrap_pyfunction!(table::table_group_indices, module)?)?;
    module.add_function(wrap_pyfunction!(table_runs::table_group_runs, module)?)?;
    module.add_function(wrap_pyfunction!(parquet::parquet_leaf, module)?)?;
    module.add_function(wrap_pyfunction!(parquet::visits::parquet_visits, module)?)?;
    module.add_function(wrap_pyfunction!(
        parquet::visits::parquet_masked_visits,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(parquet::select_visits, module)?)?;
    module.add_function(wrap_pyfunction!(table_runs::table_gather_runs, module)?)?;
    module.add_function(wrap_pyfunction!(table::table_group_indices_multi, module)?)?;
    module.add_function(wrap_pyfunction!(table_sort::table_argsort, module)?)?;
    module.add_function(wrap_pyfunction!(table::table_join_indices, module)?)?;
    module.add_function(wrap_pyfunction!(
        table_duplicates::table_join_ranked_linear,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(time_input::datetime64_parts, module)?)?;
    module.add_function(wrap_pyfunction!(time_objects::time_objects, module)?)?;
    module.add_function(wrap_pyfunction!(time_objects::delta_objects, module)?)?;
    module.add_function(wrap_pyfunction!(time_objects::time_fields, module)?)?;
    module.add_function(wrap_pyfunction!(time_objects::delta_fields, module)?)?;
    module.add_function(wrap_pyfunction!(time_scale::time_scale, module)?)?;
    module.add_function(wrap_pyfunction!(time_scale::exposure_index, module)?)?;
    module.add_function(wrap_pyfunction!(epoch_rows::epoch_rows, module)?)?;
    module.add_class::<epoch_rows::EpochIndex>()?;
    module.add_function(wrap_pyfunction!(apparent::apparent_directions, module)?)?;
    module.add_function(wrap_pyfunction!(time_scale::exposure_subset, module)?)?;
    module.add_function(wrap_pyfunction!(time_scale::exposure_values, module)?)?;
    module.add_function(wrap_pyfunction!(time_scale::mjd_parts, module)?)?;
    module.add_function(wrap_pyfunction!(time_scale::mjd_values, module)?)?;
    module.add_function(wrap_pyfunction!(time_scale::julian::julian_parse, module)?)?;
    module.add_function(wrap_pyfunction!(time_scale::julian::julian_render, module)?)?;
    module.add_function(wrap_pyfunction!(time_scale::day_parts, module)?)?;
    module.add_function(wrap_pyfunction!(
        time_scale::arithmetic::day_scalar,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        time_scale::arithmetic::day_scaled,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(time_scale::epoch_offsets, module)?)?;
    module.add_function(wrap_pyfunction!(time_scale::shift_epochs, module)?)?;
    module.add_function(wrap_pyfunction!(timefmt::format_calendar, module)?)?;
    module.add_function(wrap_pyfunction!(time_text::time_text_groups, module)?)?;
    module.add_function(wrap_pyfunction!(time_text::time_text_parse, module)?)?;
    module.add_function(wrap_pyfunction!(time_text::time_text_format, module)?)?;
    module.add_function(wrap_pyfunction!(timefmt::datetime64_calendar, module)?)?;
    module.add_function(wrap_pyfunction!(wcs::tan_transform, module)?)?;
    module.add_class::<wcs_cache::WcsGridCache>()?;
    module.add_function(wrap_pyfunction!(geometry::wcs_frame_rows, module)?)?;
    module.add_function(wrap_pyfunction!(
        wcs_roundtrip::wcs_roundtrip_close,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(wcs_sample::reproject_sample, module)?)?;
    module.add_function(wrap_pyfunction!(sky_search::sparse_radius_pairs, module)?)?;
    module.add_function(wrap_pyfunction!(sky_search::finite_sky_catalog, module)?)?;
    module.add_function(wrap_pyfunction!(nearest::nearest_rows, module)?)?;
    module.add_function(wrap_pyfunction!(jackknife::jackknife_rows, module)?)?;
    module.add_function(wrap_pyfunction!(bootstrap::bootstrap_rows, module)?)?;
    module.add_function(wrap_pyfunction!(ecsv::ecsv_rows, module)?)?;
    module.add_function(wrap_pyfunction!(ecsv_read::ecsv_columns, module)?)?;
    module.add_function(wrap_pyfunction!(angle_format::render_angles, module)?)?;
    module.add_function(wrap_pyfunction!(fits_getheader::fits_local_header, module)?)?;
    module.add_function(wrap_pyfunction!(
        fits_getheader::info::fits_info_hdu,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        fits_getheader::info::fits_image_hdu,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        fits_getheader::info::fits_unsigned_hdu,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        fits_getheader::info::fits_delayed_image,
        module
    )?)?;
    module.add_class::<fits_getval::PrimaryHeader>()?;
    module.add_function(wrap_pyfunction!(fits_image::fits_cards, module)?)?;
    module.add_function(wrap_pyfunction!(fits_pack::fits_pack, module)?)?;
    module.add_function(wrap_pyfunction!(fits_valid::fits_all_valid, module)?)?;
    module.add_function(wrap_pyfunction!(fits_masks::fits_numeric_masks, module)?)?;
    module.add_function(wrap_pyfunction!(fits_fields::fits_card_fields, module)?)?;
    module.add_function(wrap_pyfunction!(
        fits_header_copy::fits_header_copy,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        fits_header_copy::fits_header_compact,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        wcs_axes::wcs_celestial_components,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(wcs_axes::wcs_pixel_scales, module)?)?;
    module.add_function(wrap_pyfunction!(wcs_header::wcs_header, module)?)?;
    module.add_function(wrap_pyfunction!(fits_columns::fits_column_cards, module)?)?;
    module.add_function(wrap_pyfunction!(fits_image::fits_image_sum, module)?)?;
    module.add_function(wrap_pyfunction!(fits_image::fits_pixels, module)?)?;
    module.add_function(wrap_pyfunction!(fits_image::fits_decode_owned, module)?)?;
    module.add_function(wrap_pyfunction!(flat_mask::prepare_ccd, module)?)?;
    module.add_function(wrap_pyfunction!(fits_bits::fits_bits, module)?)?;
    module.add_function(wrap_pyfunction!(fits_text::fits_decode, module)?)?;
    module.add_function(wrap_pyfunction!(fits_text::fits_encode, module)?)?;
    module.add_function(wrap_pyfunction!(fits_text::fits_numbers, module)?)?;
    module.add_function(wrap_pyfunction!(fixed_width::fixed_width_columns, module)?)?;
    module.add_function(wrap_pyfunction!(fixed_width::fixed_width_source, module)?)?;
    module.add_function(wrap_pyfunction!(sky_batch::sky_collect, module)?)?;
    module.add_function(wrap_pyfunction!(sky_batch::sky_degrees, module)?)?;
    module.add_function(wrap_pyfunction!(sky_batch::sky_degree_words, module)?)?;
    module.add_function(wrap_pyfunction!(quantity::quantity_collect, module)?)?;
    module.add_function(wrap_pyfunction!(quantity::quantity_row, module)?)?;
    module.add_function(wrap_pyfunction!(quantity_scalar::quantity_scalar, module)?)?;
    module.add_function(wrap_pyfunction!(table_rows::table_row_indices, module)?)?;
    module.add_function(wrap_pyfunction!(table_rows::table_row_columns, module)?)?;
    module.add_function(wrap_pyfunction!(spectral::spectral_convert, module)?)?;
    module.add_function(wrap_pyfunction!(coordinates::angle_pairs, module)?)?;
    module.add_function(wrap_pyfunction!(geometry::cartesian_rows, module)?)?;
    module.add_function(wrap_pyfunction!(geometry::cartesian_product, module)?)?;
    module.add_function(wrap_pyfunction!(geometry::cartesian_translate, module)?)?;
    module.add_function(wrap_pyfunction!(geometry::wrap_longitudes, module)?)?;
    module.add_function(wrap_pyfunction!(geometry::spherical_rows, module)?)?;
    module.add_function(wrap_pyfunction!(geometry::polar_rows, module)?)?;
    module.add_function(wrap_pyfunction!(geometry::sky_offsets, module)?)?;
    module.add_function(wrap_pyfunction!(blocks::block_sum, module)?)?;
    module.add_function(wrap_pyfunction!(blocks::block_expand, module)?)?;
    module.add_function(wrap_pyfunction!(vincenty::vincenty_f32, module)?)?;
    module.add_function(wrap_pyfunction!(vincenty::vincenty_f64, module)?)?;
    module.add_function(wrap_pyfunction!(coordinates::rotate_spherical, module)?)?;
    module.add_function(wrap_pyfunction!(cosmology::flcdm_integrals, module)?)?;
    module.add_function(wrap_pyfunction!(flat_distance::flat_distance_grid, module)?)?;
    module.add_function(wrap_pyfunction!(
        curved_distance::curved_integral_grid,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(flat_model::flat_model_terms, module)?)?;
    module.add_function(wrap_pyfunction!(distance_scales::hubble_scales, module)?)?;
    module.add_function(wrap_pyfunction!(distance_scales::lensing_distance, module)?)?;
    module.add_function(wrap_pyfunction!(image_limits::image_limit_ranks, module)?)?;
    module.add_function(wrap_pyfunction!(zscale::zscale_sample, module)?)?;
    module.add_function(wrap_pyfunction!(display::display_normalize, module)?)?;
    module.add_function(wrap_pyfunction!(display::display_colors, module)?)?;
    module.add_function(wrap_pyfunction!(plot::count_inside_box, module)?)?;
    module.add_function(wrap_pyfunction!(distance_scales::lens_predictions, module)?)?;
    module.add_class::<lens_ensemble::LensWorkers>()?;
    module.add_function(wrap_pyfunction!(lens_ensemble::ensemble_grids, module)?)?;
    module.add_function(wrap_pyfunction!(lens_ensemble::ensemble_density, module)?)?;
    module.add_function(wrap_pyfunction!(lensing_kde::lensing_kde, module)?)?;
    module.add_function(wrap_pyfunction!(
        lensing_kde::lensing_samples_match,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        cosmology_zero_tail::flcdm_zero_tail_integrals,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        cosmology_realization::flcdm_realization_integrals,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        convolution::convolve_fft_weighted,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(convolution::convolve_fft, module)?)?;
    module.add_function(wrap_pyfunction!(fft_planes::fft_plane, module)?)?;
    module.add_function(wrap_pyfunction!(interpolate::interpolate_f32, module)?)?;
    module.add_function(wrap_pyfunction!(interpolate::interpolate_f64, module)?)?;
    module.add_function(wrap_pyfunction!(median_absolute_deviation, module)?)?;
    module.add_function(wrap_pyfunction!(sigma_clip_mean, module)?)?;
    module.add_function(wrap_pyfunction!(exposure::exposure_reduce, module)?)?;
    module.add_function(wrap_pyfunction!(fused_stack::fused_exposures, module)?)?;
    module.add_function(wrap_pyfunction!(sigma_axis::sigma_clip_stack, module)?)?;
    module.add_function(wrap_pyfunction!(sigma_state::sigma_clip_state, module)?)?;
    module.add_function(wrap_pyfunction!(sigma_state::sigma_clip_state_f32, module)?)?;
    module.add_function(wrap_pyfunction!(sigma_clipped_stats, module)?)?;
    module.add_function(wrap_pyfunction!(median_absolute_deviation_axis, module)?)?;
    module.add_function(wrap_pyfunction!(wcdm_integrals, module)?)?;
    module.add_function(wrap_pyfunction!(wcdm_interval_integrals, module)?)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn median_even_and_odd() {
        assert_eq!(exact_median(&mut [4.0, 1.0, 3.0, 2.0]), 2.5);
        assert_eq!(exact_median(&mut [3.0, 2.0, 1.0]), 2.0);
        assert!(!exact_median(&mut [-0.0]).is_sign_negative());
        assert!(!exact_median(&mut [-0.0, -0.0]).is_sign_negative());
        assert!(exact_median(&mut [-f64::from_bits(1), -0.0]).is_sign_negative());
    }
    #[test]
    fn quadrature_zero_and_reversal() {
        let nodes = [-0.5773502691896257, 0.5773502691896257];
        let weights = [1.0, 1.0];
        assert_eq!(
            interval_integral(0.0, 0.0, 0.3, -1.0, &nodes, &weights),
            0.0
        );
        let a = interval_integral(0.1, 0.2, 0.3, -1.0, &nodes, &weights);
        let b = interval_integral(0.2, 0.1, 0.3, -1.0, &nodes, &weights);
        assert!((a + b).abs() < 1e-15);
    }
    #[test]
    fn pairwise_and_clip() {
        assert_eq!(
            pairwise_sum(&(0..1000).map(|x| x as f64).collect::<Vec<_>>()),
            499500.0
        );
        let mut data = (0..100).map(|x| x as f64 * 0.01).collect::<Vec<_>>();
        data.push(100.0);
        let result = clip_iterative(&data, 3.0, 3.0, 5, false, false).unwrap();
        let mask = result.mask;
        assert!(mask[100]);
        assert_eq!(mask.iter().filter(|v| **v).count(), 1);
        assert!(clip_iterative(&[1.0; 100], 3.0, 3.0, 5, false, false).is_none());
        let result = clip_iterative(&data, 3.0, 3.0, 5, true, false).unwrap();
        assert!(result.mask[100]);
    }
}
