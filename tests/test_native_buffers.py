"""NumPy permits unaligned buffers; native Rust slices must never borrow those."""

import datetime as dt

import numpy as np
import pytest
from astropy import convolution, cosmology
from astropy import units as u
from astropy.table import Row, Table
from scipy.special import roots_legendre

from rastropy import _native, capture_dispatch
from rastropy import convolution as fast_convolution
from rastropy import cosmology as fast_cosmology


def unaligned(values):
    # Retain each binding's dtype. Coercing an int64/int32 input to float64
    # would test Python dtype rejection rather than the Rust alignment guard.
    values = np.asarray(values)
    assert values.dtype.alignment > 1
    if values.dtype.hasobject:
        # NumPy must initialize and release every reference, including in the
        # intentionally unaligned view. Let an owning structured array do it.
        storage = np.empty(1, dtype=[("pad", "u1"), ("data", values.dtype, values.shape)])
        result = storage["data"][0]
    else:
        storage = np.empty(values.nbytes + 1, dtype=np.uint8)
        result = np.ndarray(values.shape, dtype=values.dtype, buffer=storage, offset=1)
    result[...] = values
    assert result.flags.c_contiguous and not result.flags.aligned
    return result


def _planck18_realization_case(nodes, weights):
    model = cosmology.Planck18
    info = model._nu_info
    assert info.has_massive_nu
    physics_key = [
        float(model.H0.value),
        float(model.Om0),
        float(model.Tcmb0.value),
        float(model.Neff),
        *(float(value) for value in model.m_nu.value),
    ]
    return (
        _native.flcdm_realization_integrals,
        [
            np.zeros(4096, dtype=np.float64),
            np.linspace(0.1, 4.0, 4096),
            float(model.Om0),
            float(model.Ode0),
            float(model.Ogamma0),
            float(info.neff_per_nu),
            int(info.n_massless_nu),
            np.array(info.nu_y, dtype=np.float64, copy=True),
            nodes,
            weights,
            False,
            physics_key,
            True,
        ],
    )


def _planck18_zero_tail_case(nodes, weights):
    _, args = _planck18_realization_case(nodes, weights)
    args[1] = np.linspace(0.1, 6.0, 4096)
    return _native.flcdm_zero_tail_integrals, args


def native_cases():
    source = Table({"z": [1.1, 2.5]})
    x = np.linspace(0.1, 1, 256)
    nodes, weights = roots_legendre(48)
    image = np.ones((32, 32))
    kernel = np.ones((3, 3))
    ids = np.arange(256, dtype=np.int64)
    calendar = [np.full(256, value, dtype=np.int32) for value in [2001, 1, 1, 0, 0, 0, 0]]
    tan_state = np.array(
        [
            -0.001,
            0.0,
            0.0,
            0.001,
            64.0,
            64.0,
            180.0,
            np.sin(np.pi / 4),
            np.cos(np.pi / 4),
            180 / np.pi,
        ]
    )
    ephemerides = _native.EphemerisCache()
    precession = _native.Pnm06aCache()
    plane = (True, [1.0, 1.0], [-0.0003, 0.0, 0.0, 0.0003], [180.0, 30.0])
    grids = _native.WcsGridCache(65536, 4)
    grid_y, grid_x = np.indices((8, 8), dtype=np.float64)
    assert grids.store_columns(b"regular", grid_x.ravel(), grid_y.ravel(), np.ones((64, 2)))
    precession_state = _native._pnm_capture_state()
    jd1, jd2 = np.full(256, 2461383.0), np.zeros(256)
    pv = np.zeros(256 * 48, dtype=np.uint8)
    stamp = np.array([[0.0, 2.0, 0.0, 2.0, 0.0, 0.0, 0.5, 0.0, 0.5, 1.0, 0.0]])
    return [
        (_native.gaussian_xy, [np.zeros((2, 2)), np.ones((2, 2)), [0.0, 0.0, 0.5, 0.0, 0.5]]),
        (_native.gaussian_stamps, [stamp, 2, 2]),
        (_native.gaussian_line, [np.zeros(4096), 0.0, 1.0, 1.0, False]),
        (_native.gaussian_line_derivatives, [x, x.copy(), (0, len(x)), [1.0] * 4]),
        (_native.gaussian_nodes, [np.arange(4.0)]),
        (_native.centroid_stamps, [np.ones((8, 8)), np.ones(2), np.ones(2), (3, 3)]),
        (_native.centroid_stamps, [np.ones((8, 8), dtype="f4"), np.ones(2), np.ones(2), (3, 3)]),
        (_native.gaussian_integrals, [np.linspace(0.1, 0.9, 21).reshape(1, 21)]),
        (_native.gaussian_image, [stamp, np.ones(4), 2, 2]),
        (_native.lacosmic, [np.ones((17, 17), dtype="f4"), None, [1, 5, 5, 0.3, 5, 65535], 4]),
        (
            _native.lacosmic,
            [np.ones((17, 17)), np.zeros((17, 17), dtype="u1"), [1, 5, 5, 0.3, 5, 65535], 4],
        ),
        (_native.separable_median, [np.ones((17, 17), dtype="f4"), 7]),
        (_native.reflected_median, [np.ones((3, 3)), 3]),
        (_native.reflected_median_info, [np.ones((3, 3)), 3]),
        (_native.ccd_deviation, [np.ones((3, 3)), 1.0, 25.0, False]),
        (_native.ccd_clean, [np.ones((3, 3)), np.ones((3, 3)), np.ones((3, 3)), 5.0, 5, True]),
        (_native.stddev_factor, [x, True]),
        (_native.ccd_arithmetic, [x, x, x, x, x**4, [16, 16], 3, 1.0]),
        (_native.independent_stddev, [x, x, x, x, x**4, [16, 16]]),
        (_native.polynomial_jacobian, [np.ones(64), 0, 3, np.ones(64)]),
        (_native.polynomial_basis, [np.ones(64), 0, 3]),
        (_native.polynomial_values, [np.ones(64), 0, [1.0, 2.0, 3.0, 4.0]]),
        (
            _native.downsample_gap_keep,
            [
                np.ones(256, dtype=np.bool_),
                np.array([8, 40], dtype=np.intp),
                np.array([16, 48], dtype=np.intp),
            ],
        ),
        (
            _native.index_dense_relabel,
            [np.arange(256, dtype=np.intp), np.arange(255, -1, -1, dtype=np.intp)],
        ),
        (
            _native.geodetic_xyz,
            [np.array([-35.0, 90.0]), np.array([55.0, 0.0]), np.array([123.0, 2.0]), 0, 0],
        ),
        (
            _native.motion_components,
            [np.arange(16.0), np.ones(16), True, np.zeros(16), np.full(16, -0.1)],
        ),
        (
            _native.skycoord_decimal_degrees,
            [np.full(256, "359.0 -0.25", dtype="U16").view(np.uint32).reshape(256, 16)],
        ),
        (
            _native.skycoord_sexagesimal_components,
            [np.full(256, "J235959+002400", dtype="U16").view(np.uint32).reshape(256, 16), True],
        ),
        (
            _native.angle_sexagesimal_components,
            [np.array(["01:02:03.4"] * 256, dtype="U12").view(np.uint32).reshape(256, 12), False],
        ),
        (_native.median_absolute_deviation, [x]),
        (_native.short_stack_mad_axis0, [np.arange(42.0).reshape(3, 2, 7)]),
        (_native.median_absolute_deviation_axis, [x, 1, 256, 1]),
        (_native.sigma_clip_mean, [x, 3.0, 3.0, 5]),
        (_native.sigma_clip_state, [x, 3.0, 3.0, 5, True, False, True]),
        (_native.exposure_reduce, [np.ones((4, 1024)), "stats", 0, np.zeros((4, 1024), "u1")]),
        (_native.fused_exposures, [[np.ones(1024) for _ in range(4)], [], "stats", 0, None]),
        (_native.sigma_clip_stack, [np.ones((4, 1024), dtype="f8"), 2.0, 2.0, 1]),
        (_native.sigma_clip_stack, [np.ones((4, 1024), dtype="f4"), 2.0, 2.0, 5]),
        (_native.sigma_clip_state_f32, [x.astype("f4"), 3.0, 3.0, 5, True, False, True]),
        (_native.sigma_clipped_stats, [x, 3.0, 3.0, 5, True, False, 0]),
        (_native.wcdm_integrals, [x, 0.3, -0.9, nodes, weights]),
        (_native.flat_distance_grid, [np.linspace(0, 1, 32), 0.3, 0.7, None]),
        (_native.curved_integral_grid, [np.linspace(0, 1, 32), 0.3, 0.65, 0.05, 0.0, 1]),
        (_native.lensing_distance, [np.linspace(0, 1, 32), np.arange(32.0), 0.3, 0.7]),
        (_native.lens_predictions, [np.linspace(0, 1, 32), np.arange(32.0), 0.3, 0.7, 0.1]),
        (
            _native.ensemble_grids,
            [
                np.linspace(0, 1, 32),
                np.array([[70.0, 0.3]]),
                np.array([[0.3, 0.7, 0.1]]),
                _native.LensWorkers(1),
            ],
        ),
        (
            _native.ensemble_density,
            [
                np.ones((128, 2)),
                np.ones(128) / 128,
                np.ones((3, 2)),
                [1.0, 1.0],
                _native.LensWorkers(1),
            ],
        ),
        (_native.image_limit_ranks, [np.arange(32, dtype="u1"), "u2", True, [0.1, 0.9]]),
        (_native.zscale_sample, [np.arange(32, dtype="u1"), "u2", True, 4, np.zeros(16, "u1")]),
        (_native.lensing_samples_match, [np.zeros((2, 128), np.uint8), bytes(256)]),
        (_native.asimov_counts, [np.ones(8), np.ones(8), np.ones(2), 1.25]),
        (_native.asimov_grid, [np.ones(8), np.ones(8), np.ones(2), np.array([0.5, 1.25])]),
        (_native.overlay_radians, [np.ones((4, 2))]),
        (_native.overlay_angles, [x, x.copy()]),
        (_native.wstat_profile, [np.ones((4, 8)), 1.25]),
        (_native.wstat_total, [np.ones((3, 8)), np.ones((3, 8)), np.ones((2, 4), dtype="u1")]),
        (_native.flux_statistics, [np.ones((8, 3)), np.arange(8, dtype="f8")]),
        (_native.covariance_extract, [np.eye(4), [2, 1]]),
        (_native.covariance_update, [np.eye(4), np.ones((2, 2)), [2, 1]]),
        (_native.lensing_kde, [np.zeros((128, 2)), np.ones(128) / 128, 0.5, 1.0, 2.0, 3.0]),
        (_native.wcdm_interval_integrals, [x, x, 0.3, -0.9, nodes, weights]),
        (
            _native.flcdm_integrals,
            [x, x, 0.3, 0.6999, 0.0001, 1.0, 2, np.array([300.0]), nodes, weights, False],
        ),
        _planck18_realization_case(nodes, weights),
        (_native.angle_pairs, [x, x, x, x, False]),
        (
            _native.render_angles,
            [x, x, *((False, 2, 3, False, True, (":", ":", ""), False),) * 2],
        ),
        (_native.cartesian_rows, [x, x, x, np.eye(3).ravel().tolist(), np.empty((256, 3))]),
        (_native.cartesian_product, [x, x, x, x, x, x, np.empty(256), "dot"]),
        (
            _native.cartesian_translate,
            [
                [x, x, x],
                [np.ones(1) for _ in range(3)],
                [np.empty(256) for _ in range(3)],
                [1.0, 0.5, 2.0],
                False,
            ],
        ),
        (_native.wrap_longitudes, [x.copy(), 180.0, 360.0]),
        (_native.sky_offsets, [x, x, np.eye(3), [1.0, 1.0], 1]),
        (_native.nearest_rows, [np.eye(3), np.eye(3), np.arange(3, dtype=np.int64), 1]),
        (_native.jackknife_rows, [x, False]),
        (_native.bootstrap_rows, [x, np.arange(64, dtype=np.int64), 8, "median"]),
        (_native.spherical_rows, [x, x, x, [1.0, 1.0], np.empty((256, 3))]),
        (_native.spherical_rows, [x, x, None, [1.0, 1.0], np.empty((256, 3))]),
        (_native.polar_rows, [x, x, x, np.empty(256), np.empty(256), np.empty(256)]),
        (_native.polar_rows, [x, x, x, np.empty(256), np.empty(256), None]),
        (
            _native.block_sum,
            [np.arange(16, dtype="i2"), np.zeros(4, dtype="u8"), [1, 4, 4], [1, 2, 2]],
        ),
        (
            _native.block_expand,
            [np.arange(8, dtype="u1"), np.zeros(32, dtype="u1"), [1, 2, 2], [1, 2, 2], 2],
        ),
        (_native.cube_moment, [np.zeros((4, 64), dtype="u1"), np.arange(4.0), 1.0, 0, 0, 1]),
        (_native.vincenty_f32, [x.astype("f4")] * 6),
        (_native.vincenty_f64, [x] * 6),
        (_native.finite_sky_catalog, [x, x]),
        (_native.datetime64_parts, [ids, 86400, 0, np.array([86400.0])]),
        (_native.day_parts, [jd1, jd2, 0]),
        (_native.shift_epochs, [jd1, jd2, jd1.view("u8"), 86400, False, False]),
        (_native.epoch_rows, [jd1, jd2, jd1[:1], jd2[:1]]),
        (_native.EpochIndex().extend, [jd1, jd2]),
        (
            _native.apparent_directions,
            [
                np.tile([1.0, 0.0, 0.0], 256),
                np.zeros(256, dtype=np.int32),
                np.array([1.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]),
            ],
        ),
        (_native.index_lookup, [ids[None, :], ids, ids[None, :]]),
        (
            _native.index_lookup_ascii,
            [np.full((len(ids), 2), 65, dtype="u1"), ids, np.array([[65, 65]], "u1"), False, False],
        ),
        (_native.time_index_bounds, [jd1, jd2, np.column_stack((jd1, jd2))]),
        (_native.time_index_ordered, [jd1, jd2]),
        (_native.index_order, [ids, np.zeros_like(ids), 0]),
        (_native.index_byte_order, [np.zeros((len(ids), 3), "u1"), np.zeros_like(ids)]),
        (_native.delta_objects, [jd1, jd2]),
        (_native.delta_fields, [np.full(256, dt.timedelta(seconds=1))]),
        (_native.time_objects, [*calendar[:3], np.column_stack(calendar[3:]), True]),
        (_native.time_fields, [np.full(256, dt.datetime(2001, 1, 1))]),
        (_native.epoch_offsets, [jd1.view("u8"), (2451545.0, 0.0), 86400, False, False]),
        (_native.time_scale, [jd1, jd2, 2461382, np.full(4, 37.0), "taiutc"]),
        (_native.day_scaled, [jd1, jd2, np.full(256, 2.0), 2]),
        (_native.exposure_index, [jd1, jd2]),
        (
            _native.exposure_subset,
            [np.arange(256, dtype=np.intp), np.arange(256, dtype="u2"), jd1, jd2],
        ),
        (_native.exposure_values, [np.arange(256, dtype="u2"), jd1, jd2, jd2]),
        (_native.mjd_parts, [jd1]),
        (_native.mjd_values, [jd1, jd2]),
        (_native.julian_parse, [jd1.view("u1").reshape(-1, 8), False, False]),
        (_native.julian_render, [jd1, jd2, True, False]),
        (_native.sparse_radius_pairs, [np.repeat(x, 3), np.repeat(x, 3), x * 0.001, ids, True]),
        (_native.sky_collect, [[], (), 0]),
        (_native.sky_degree_words, [x.view("u8"), x.view("u8"), False]),
        (_native.sky_degree_words, [x.astype("u4"), x.astype("u4"), True]),
        (_native.sky_degrees, [x, x]),
        (_native.sky_degrees, [x.astype("f4"), x.astype("f4")]),
        (_native.angle_numbers, [[1.5, 2.75]]),
        (_native.quantity_collect, [[1 * u.m, 2 * u.m], u.Quantity, False]),
        (_native.quantity_row, [x * u.m, x[:2], u.Quantity, (type(u.m),)]),
        (_native.table_list_positions, [list(np.arange(256, dtype=np.intp)), 256]),
        (_native.table_row_indices, [[source[1], source[0]], Row, source, len(source)]),
        (
            _native.hstack_fields,
            [
                [np.zeros((8, 2), dtype="u1"), np.zeros((8, 1), dtype="u1")],
                [np.empty(16, dtype="u1"), np.empty(8, dtype="u1")],
            ],
        ),
        (
            _native.record_fields,
            [
                [np.zeros((8, 296), dtype="u1"), np.zeros((8, 1), dtype="u1")],
                [np.empty(2368, dtype="u1"), np.empty(8, dtype="u1")],
            ],
        ),
        (_native.table_row_columns, [[{"z": 1.1}, {"z": 2.5}], False]),
        (_native.spectral_convert, [x, x, "f_la_to_f_nu", (1.0, 1.0, 2.998e18, 1.0)]),
        (
            _native.spectral_convert,
            [x.astype("f4"), x, "f_la_from_f_nu", (1.0, 1.0, 2.998e18, 1.0)],
        ),
        (_native.ecsv_rows, [[("u", 1, np.arange(10, dtype="u1"), None)], 10, " "]),
        (_native.ecsv_columns, ["1\n" * 4096, 0, ["int8"], " ", 1024, True]),
        (
            _native.fits_pixels,
            [np.arange(16, dtype="u1"), np.empty(16, dtype="u1"), 2, True, False],
        ),
        (_native.fits_image_sum, [np.arange(16, dtype="u1"), 2, True, True, 0]),
        (_native.fits_decode_owned, [np.arange(16, dtype="u1"), 2]),
        (_native.fits_pack, [[(2, True, np.arange(16, dtype="u1"))], 8]),
        (_native.fits_all_valid, [np.zeros(16, "u1"), 8, [(8, 8)]]),
        (_native.fits_numeric_masks, [np.zeros(16, "u1"), 8, [(0, 8, 8, False)]]),
        (
            _native.prepare_ccd,
            [
                np.ones((4, 8), "u2"),
                np.arange(32, dtype="u2").reshape(4, 8),
                np.zeros((4, 4), "f4"),
                (0, 4),
                (4, 8),
                (0, 4, 0, 4),
                (0.8, 1.2),
                False,
            ],
        ),
        (_native.fits_cards, [b"SIMPLE  = T".ljust(80)]),
        (_native.fits_card_fields, [b"SIMPLE  = T".ljust(80)]),
        (_native.wcs_header, [b"SIMPLE  = T".ljust(80)]),
        (_native.fits_column_cards, [b"TTYPE1  = 'X'".ljust(80) + b"TFORM1  = 'D'".ljust(80), 1]),
        (_native.stack_bytes, [[np.arange(32, dtype=np.uint8)] * 2, 4]),
        (_native.stack_array, [[np.arange(32, dtype=np.uint8)] * 2, [True, False], "f", (16,)]),
        (_native.lomb_grid, [x, x, 1024, False]),
        (_native.lomb_systems, [np.ones((14, 512)), 2, True, 0, 128]),
        (_native.fits_bits, [np.zeros((4, 3), dtype="u1"), np.empty((4, 22), "u1"), False]),
        (_native.fits_bits, [np.zeros((4, 22), dtype="u1"), np.empty((4, 3), "u1"), True]),
        (_native.fits_decode, [np.zeros((4, 3), dtype="u1"), np.empty(12, dtype="u4")]),
        (_native.fits_encode, [np.zeros(10, dtype="u4")]),
        (_native.fits_numbers, [np.full((4, 3), 49, dtype="u1"), "i4", b""]),
        (_native.fixed_width_source, [b" 7  .45\n" * 128, 0, None]),
        (_native.fixed_width_columns, [[" 7  .45"] * 128, [(0, 3, True), (3, None, True)]]),
        (_native.rotate_spherical, [x, x, np.eye(3).reshape(-1)]),
        (_native.convolve_fft, [image, kernel, [1, 1], [32, 32]]),
        (
            _native.fft_plane,
            [
                image.view("u1"),
                [32, 32],
                [35, 36],
                False,
                bytes(32 * 32),
                np.zeros((32, 32), dtype="u1"),
            ],
        ),
        (_native.interpolate_f64, [image, kernel, "fill", 0.0]),
        (_native.interpolate_f32, [image.astype("f4"), kernel, "fill", 0.0]),
        (_native.convolve_fft_weighted, [image, image, kernel, [1, 1], [32, 32], 9.0, 0.05]),
        (_native.table_group_indices, [ids]),
        (_native.parquet_leaf, [b"", False, 4, 2, 3, 0, np.array([2], dtype="i8")]),
        (
            _native.parquet_visits,
            [np.array([2], dtype="i8"), 1, 1, [(np.zeros(4, dtype="u1"), False, 3, 4)] * 4],
        ),
        (
            _native.parquet_masked_visits,
            [np.array([2], dtype="i8"), 1, 1, [(np.zeros(4, dtype="u1"), False, 3, 4)] * 4],
        ),
        (
            _native.select_visits,
            [
                np.array([2], dtype="i8"),
                np.zeros(2),
                np.ones(2, dtype="f4"),
                np.ones(2, dtype="f4"),
                np.zeros(2, dtype="i4"),
                1,
            ],
        ),
        (_native.table_group_runs, [np.repeat(ids, 16).view(np.uint8), 8, True, False]),
        (
            _native.table_gather_records,
            [
                np.arange(128, dtype=np.uint8),
                np.array([8, 0], dtype=np.intp),
                [np.zeros(6, dtype="u1"), np.zeros(10, dtype="u1")],
            ],
        ),
        (
            _native.table_gather_runs,
            [
                np.arange(128, dtype=np.uint8),
                np.array([8, 0], dtype=np.intp),
                np.array([0, 8, 16], dtype=np.intp),
                np.zeros(128, dtype=np.uint8),
            ],
        ),
        (_native.table_argsort, [[(ids.view("u1"), ids.dtype.str)], "stable"]),
        (_native.table_group_indices_multi, [np.vstack((ids, ids % 5)).astype(np.uint64)]),
        (_native.table_join_indices, [ids, ids + 128, "inner"]),
        (
            _native.table_join_ranked_linear,
            [np.array([1, 0, 1, 2, 0], dtype=np.uint64), 3, "outer"],
        ),
        (_native.format_calendar, [*calendar, 3, 1, 0]),
        (_native.datetime64_calendar, [*calendar, 0]),
        (_native.time_text_groups, [jd1.view("u1").reshape(-1, 8), jd2.view("u1").reshape(-1, 8)]),
        (
            _native.time_text_parse,
            [np.full(256, b"2001-01-01").view("u1").reshape(-1, 10), 1, "%Y-%m-%d"],
        ),
        (_native.time_text_format, [np.stack(calendar), 3, "%Y-%j"]),
        (_native.histogram_uniform, [x, np.linspace(0.0, 2.0, 17)]),
        (_native.segmented_reduce, [x, np.array([0, 128, 256], dtype=np.intp), "median"]),
        (
            _native.segmented_masked_reduce,
            [x, np.array([0, 128], dtype=np.intp), np.zeros(256, dtype=np.uint8), "median"],
        ),
        (
            _native.default_nanmean_prepare,
            [x, np.array([0, 128], dtype=np.intp), np.zeros(256, dtype=np.bool_)],
        ),
        (_native.segmented_nan_reduce_f64, [x, np.array([0, 128], dtype=np.intp), "nanmedian"]),
        (_native.segmented_sigma_f64, [x, np.array([0, 128, 256], dtype=np.intp)]),
        (
            _native.segmented_sigma_f32,
            [x.astype(np.float32), np.array([0, 128, 256], dtype=np.intp)],
        ),
        (
            _native.segmented_nan_reduce_f32,
            [x.astype(np.float32), np.array([0, 128], dtype=np.intp), "nanmean"],
        ),
        (
            _native.segmented_reduce_f32,
            [x.astype(np.float32), np.array([0, 128, 256], dtype=np.intp), "median"],
        ),
        (_native.tan_transform, [np.ones((256, 2)), tan_state, 1, False]),
        (_native.wcs_pixel_scales, [np.ones(3), np.eye(3)]),
        (_native.wcs_frame_rows, [np.ones((256, 2)), None]),
        (
            _native.display_normalize,
            [np.zeros((3, 16), "u1"), "f8", True, [0.0, 1.0, -1.0], False, True],
        ),
        (_native.display_colors, [np.zeros((32, 32)), np.zeros((259, 4), "u1"), True]),
        (_native.count_inside_box, [np.ones((256, 2)), [0.0, 0.0, 2.0, 2.0]]),
        (
            _native.wcs_roundtrip_close,
            [x, x.copy(), np.column_stack((x, x)), plane, plane, np.eye(3).ravel().tolist()],
        ),
        (
            _native.reproject_sample,
            [image.view(np.uint8), np.zeros((2, 256)), False, False, True],
        ),
        (_native.biweight_estimate, [x, 6.0, None, False, False]),
        (
            _native.segmented_biweight,
            [x, np.array([0, 128, 256], dtype=np.intp), "groups", True, False, False],
        ),
        (_native.bayesian_events, [np.linspace(2.0, 0.0, 257), np.ones(256), 4.0]),
        (_native.bayesian_measures, [np.ones(256), np.linspace(-1.0, 1.0, 256), 4.0]),
        (_native.bayesian_visits, [np.arange(18.0), np.linspace(-1.0, 1.0, 18), np.ones(18), 2.0]),
        (
            _native.bls_likelihood,
            [
                np.arange(256.0) / 16,
                x,
                np.ones(256),
                np.linspace(1.0, 3.0, 8),
                np.array([0.125, 0.25]),
                10,
            ],
        ),
        _planck18_zero_tail_case(nodes, weights),
        (ephemerides.probe, [jd1, jd2]),
        (ephemerides.store, [jd1, jd2, pv, pv.copy()]),
        (precession.probe, [jd1, jd2]),
        (grids.lookup, [b"model", False, np.ones((64, 2))]),
        (grids.lookup_columns, [b"pair", np.ones(64), np.ones(64)]),
        (
            grids.sample_grid,
            [b"regular", (8, 8), np.ones((4, 4), dtype="f8").view("u1"), (False, False, True)],
        ),
        (grids.store_columns, [b"pair", np.ones(64), np.ones(64), np.ones((64, 2))]),
        (grids.store, [b"model", False, np.ones((64, 2)), np.ones((64, 2))]),
        (precession.store, [jd1, jd2, np.zeros(256 * 72, dtype=np.uint8)]),
        (precession.probe_state, [jd1, jd2, precession_state]),
        (
            precession.store_state,
            [jd1, jd2, precession_state, precession_state, np.zeros(256 * 72, dtype=np.uint8)],
        ),
    ]


@pytest.mark.parametrize(
    "function,args", native_cases(), ids=lambda v: getattr(v, "__name__", None)
)
def test_every_native_input_array_is_checked_before_forming_a_slice(function, args):
    function(*args)  # Ensure unrelated invalid fixture data cannot mask a guard.
    for index, value in enumerate(args):
        if function is _native.cartesian_translate and index < 3:
            # Triples are passed as one argument. Check all nine component buffers.
            for axis, coordinate in enumerate(value):
                invalid = args.copy()
                invalid[index] = value.copy()
                invalid[index][axis] = unaligned(coordinate)
                with pytest.raises(ValueError, match="invalid coordinate buffer"):
                    function(*invalid)
            continue
        if isinstance(value, np.ndarray) and value.dtype.alignment > 1:
            invalid = args.copy()
            invalid[index] = unaligned(value)
            if function is _native.quantity_row:
                # No Rust slice is created. The exact ndarray row goes
                # through NumPy's view API with its alignment unchanged.
                result = function(*invalid)
                if index == 0:
                    assert result is None  # stripped of its Quantity class
                else:
                    assert result.unit is u.m and not result.flags.aligned
                    assert np.shares_memory(result, invalid[index])
                    assert result.value.tobytes() == value.tobytes()
                continue
            if function is _native.stddev_factor:
                assert function(*invalid) is False
                continue
            if function in (
                _native.reproject_sample,
                _native.geodetic_xyz,
                _native.motion_components,
                _native.separable_median,
                _native.lacosmic,
                _native.cube_moment,
                _native.gaussian_nodes,
                _native.centroid_stamps,
                _native.gaussian_integrals,
                _native.ccd_arithmetic,
                _native.independent_stddev,
                _native.day_scaled,
                _native.delta_fields,
                _native.time_fields,
                _native.time_index_bounds,
                _native.time_index_ordered,
                _native.delta_objects,
                _native.time_objects,
                _native.bayesian_visits,
            ):
                assert function(*invalid) is None
                continue
            if function is _native.table_gather_records:
                with pytest.raises(ValueError, match="record gather buffers"):
                    function(*invalid)
                continue
            if function is _native.block_sum:
                message = "incompatible block buffers"
            elif function in (_native.reflected_median, _native.reflected_median_info):
                message = "unsupported spatial median layout"
            elif function in (
                _native.cartesian_rows,
                _native.cartesian_product,
                _native.wrap_longitudes,
                _native.sky_offsets,
                _native.spherical_rows,
                _native.polar_rows,
                _native.wcs_frame_rows,
            ):
                message = "invalid coordinate buffer"
            else:
                message = "aligned"
            with pytest.raises(ValueError, match=message):
                function(*invalid)


@pytest.mark.parametrize("itemsize", [4, 8])
def test_reproject_sample_requires_complete_pixel_and_coordinate_planes(itemsize):
    image = np.arange(16, dtype=f">f{itemsize}").reshape(4, 4).view("u1")
    coords = np.array([[1.5, 3.0], [0.0, 1.0]])
    args = (itemsize == 4, True, True)
    sample = _native.reproject_sample
    if _native.short_stack_fp_supported():
        np.testing.assert_array_equal(sample(image, coords, *args), [6.0, 13.0])
    for invalid in (image[:, :-1].copy(), image[::-1], image[:1], image[:, ::2]):
        assert sample(invalid, coords, *args) is None
    for invalid in (coords[:1], coords.T, coords[:, ::-1], coords[:, :0]):
        assert sample(image, invalid, *args) is None


@pytest.mark.parametrize("dtype", ["f4", "f8"])
def test_lacosmic_checks_all_image_and_mask_buffers(dtype):
    image = np.full((17, 19), 2, dtype)
    mask = np.zeros(image.shape, dtype="u1")
    args = ([1, 5, 5, 0.3, 5, 65535], 4)
    flags, cleaned, iterations = _native.lacosmic(image, mask, *args)
    assert not flags.any() and iterations == 1
    np.testing.assert_array_equal(cleaned, image)
    for bad in (
        image[:, ::-1],
        image.T,
        image.astype(">f8"),
        image[:8],
        image[:, :8].copy(),
        unaligned(image),
    ):
        assert _native.lacosmic(bad, None, *args) is None
    for bad in (mask[::-1], mask.T, mask[1:], mask[:, ::2], np.full_like(mask, 2)):
        assert _native.lacosmic(image, bad, *args) is None
    assert _native.lacosmic(image, np.ones_like(mask), *args) is None


def test_row_kernels_decline_array_inputs_and_own_their_results():
    source = Table({"z": [1.1, 2.5]})
    rows = [source[1], source[0]]
    positions = _native.table_row_indices(rows, Row, source, 2)
    names, columns = _native.table_row_columns([{"z": 2.5}, {"z": 1.1}], False)
    np.testing.assert_array_equal(positions, [1, 0])
    assert names == ["z"] and columns[0].flags.owndata
    np.testing.assert_array_equal(columns[0], [2.5, 1.1])
    positions[0] = 0
    columns[0][0] = 0
    assert rows[0].index == 1 and rows[0]["z"] == 2.5
    invalid = unaligned(np.arange(8.0))
    invalid.flags.writeable = False
    before = invalid.tobytes()
    assert _native.table_row_indices(invalid, Row, source, 2) is None
    assert _native.table_row_indices([rows[0], invalid], Row, source, 2) is None
    assert _native.table_row_columns(invalid, True) is None
    assert _native.table_row_columns([{"z": 1.0}, {"z": invalid}], False) is None
    assert _native.table_row_columns([(invalid,)], True) is None
    assert invalid.tobytes() == before


def test_native_buffer_inventory_covers_all_exported_array_bindings():
    cases = native_cases()
    cache_types = (
        _native.EphemerisCache,
        _native.Pnm06aCache,
        _native.WcsGridCache,
        _native.EpochIndex,
    )
    covered = {
        function.__name__
        for function, arguments in cases
        if not isinstance(getattr(function, "__self__", None), cache_types)
    }
    for cache_type in cache_types:
        cache_covered = {
            function.__name__
            for function, arguments in cases
            if isinstance(getattr(function, "__self__", None), cache_type)
        }
        cache_exports = {
            name
            for name, value in vars(cache_type).items()
            if not name.startswith("_") and callable(value)
        }
        assert cache_covered == cache_exports - {"clear", "stats"}
    exported = {
        name
        for name in dir(_native)
        if not name.startswith("_") and callable(getattr(_native, name))
    }
    assert covered == exported - {
        "build_info",
        "day_scalar",  # Three floats and an operation code.
        "quantity_scalar",  # Exact numbers only. Arrays take the Astropy path, tested below.
        "stamp_intervals",  # Three scalar pairs and two integer codes.
        "LensWorkers",  # Only the worker count.
        "UnitNamespace",  # Only accepts dicts, as checked below.
        "unit_candidates",  # Text and a list of lowercased names.
        "unit_expression",  # Text and a format flag.
        "unit_keys_match",  # Two tuples, compared by object identity.
        "hstack_names",  # Column names and table labels, no array data.
        "skycoord_text_rows",  # Exact list or tuple of strings. See test_coordinate_text.
        "flat_model_terms",  # Two binary64 scalars and two dictionaries.
        "hubble_scales",  # One scalar.
        "wcs_components_copy",  # Python cache tuple, memo and type controls only.
        "wcs_celestial_components",  # WCS metadata and Wcsprm, no raw array access.
        "frame_info_copy",  # Dicts and class objects only. See the rejection test below.
        "fits_header_copy",  # Only a list of cards and their type. No array buffers.
        "fits_header_compact",  # Python cards, indices and owned positions. No array buffers.
        "PrimaryHeader",  # Only bytes and strings. See rejection checks below.
        "fits_delayed_image",  # Immutable bytes, remaining length, primary flag.
        "fits_image_hdu",  # Immutable bytes, remaining length, primary flag.
        "fits_unsigned_hdu",  # Immutable bytes, remaining length, primary flag.
        "fits_info_hdu",  # Immutable bytes, remaining length, primary flag.
        "fits_local_header",  # A bytes object and two scalar sizes.
        "region_copy",  # Python graph and a tuple of types. Only NumPy copies array data.
        "metadata_copy",  # Two dictionaries and the copy module.
        "short_stack_fp_supported",
        "arm_timeseries_fp_supported",  # Reads FPCR without accepting any input.
        "ephemeris_rounding_nearest",
        "ephemeris_cache_info",
        "EphemerisCache",
        "WcsGridCache",
        "EpochIndex",
        "Pnm06aCache",
    }


@pytest.mark.parametrize("shape", [(), (1,), (7,), (3, 2)])
@pytest.mark.parametrize("readonly", [True, False])
def test_quantity_constructor_delegates_unaligned_array_values(shape, readonly):
    from rastropy import accelerate_quantities

    array = unaligned(np.full(shape, -0.0))
    array.flags.writeable = not readonly
    reference = u.Quantity(array, u.deg)
    with accelerate_quantities(scalars=True), capture_dispatch() as trace:
        value = u.Quantity(array, u.deg)
    assert not trace
    assert value.shape == shape and value.dtype == reference.dtype
    assert value.flags.num == reference.flags.num
    assert type(value.base) is type(reference.base) is np.ndarray
    assert value.unit is reference.unit and not np.shares_memory(value, array)
    assert (
        value.view(np.ndarray).tobytes() == reference.view(np.ndarray).tobytes() == array.tobytes()
    )
    assert array.flags.writeable is not readonly


def test_primary_header_rejects_array_arguments():
    reader = _native.PrimaryHeader()
    array = unaligned(np.arange(16, dtype=np.float64))
    with pytest.raises(TypeError, match="data"):
        reader.lookup(array, "SIMPLE")
    with pytest.raises(TypeError, match="keyword"):
        reader.lookup(b"", array)
    with pytest.raises(TypeError, match="keyword"):
        reader.snapshot(array)


@pytest.mark.parametrize("position", range(3))
def test_local_header_reader_rejects_arrays(position):
    args = [b" " * 2880, 2880, 0]
    args[position] = unaligned(np.arange(16, dtype=np.float64))
    with pytest.raises(TypeError):
        _native.fits_local_header(*args)


@pytest.mark.parametrize("position", range(3))
@pytest.mark.parametrize(
    "function", ["fits_info_hdu", "fits_image_hdu", "fits_delayed_image", "fits_unsigned_hdu"]
)
def test_hdu_summary_rejects_arrays(position, function):
    args = [b" " * 2880, 2880, True]
    args[position] = unaligned(np.arange(16, dtype=np.float64))
    with pytest.raises(TypeError):
        getattr(_native, function)(*args)


@pytest.mark.parametrize(
    "function,arguments",
    [
        (_native.unit_candidates, ("ms", ["m", "s"])),
        (_native.unit_expression, ("m / s", False)),
        (_native.unit_keys_match, (("m", "s"), ("s", "m"))),
    ],
)
@pytest.mark.parametrize("position", [0, 1])
def test_unit_text_bindings_reject_array_arguments(function, arguments, position):
    args = list(arguments)
    args[position] = unaligned(np.arange(16, dtype=np.float64))
    with pytest.raises(TypeError):
        function(*args)


@pytest.mark.parametrize("position", range(4))
def test_day_scalar_rejects_vectors(position):
    args = [1.0, 0.0, 2.0, 2]
    args[position] = unaligned(np.arange(16, dtype=np.float64))
    with pytest.raises(TypeError):
        _native.day_scalar(*args)


def test_hubble_scales_rejects_vectors():
    with pytest.raises(TypeError):
        _native.hubble_scales(unaligned(np.arange(16, dtype=np.float64)))


@pytest.mark.parametrize("position", range(4))
def test_flat_model_terms_do_not_borrow_arrays(position):
    args = [70.0, 0.3, {}, {}]
    data = unaligned(np.arange(16, dtype=np.float64))
    before = data.tobytes()
    args[position] = data[::2]
    with pytest.raises(TypeError):
        _native.flat_model_terms(*args)
    assert data.tobytes() == before


def test_unit_namespace_takes_no_array_arguments():
    methods = {
        name
        for name, value in vars(_native.UnitNamespace).items()
        if not name.startswith("_") and callable(value)
    }
    assert methods == {"matches"}
    array = np.arange(8, dtype=np.float64)
    with pytest.raises(TypeError):
        _native.UnitNamespace(array)
    guard = _native.UnitNamespace({"array": array})
    with pytest.raises(TypeError):
        guard.matches(array)
    assert guard.matches({"array": array})
    assert not guard.matches({"array": array.copy()})


@pytest.mark.parametrize("position", range(3))
def test_metadata_copy_takes_no_array_arguments(position):
    import copy

    args = [{}, {}, copy]
    args[position] = np.arange(10)[::2]
    with pytest.raises(TypeError):
        _native.metadata_copy(*args)


@pytest.mark.parametrize("strided", [False, True])
def test_region_copy_declines_array_roots_and_children(strided):
    values = np.arange(10, dtype=np.float64)
    array = values[::2] if strided else unaligned(values)
    kinds = ((list,), (), (), (), dict, (), type, object.__new__)
    assert _native.region_copy(array, kinds) is None
    assert _native.region_copy([array], kinds) is None
    with pytest.raises(TypeError):
        _native.region_copy([], array)
    np.testing.assert_array_equal(array, values[::2] if strided else values)


@pytest.mark.parametrize("position", [0, 1])
def test_fits_header_copy_rejects_array_arguments(position):
    from astropy.io.fits import Card

    args = [[Card("X", 1)] * 8, Card]
    args[position] = np.arange(10)[::2]
    with pytest.raises(TypeError):
        _native.fits_header_copy(*args)


@pytest.mark.parametrize("position", range(3))
def test_wcs_components_rejects_arrays(position):
    args = [(), {}, ()]
    args[position] = np.arange(10)[::2]
    with pytest.raises(TypeError):
        _native.wcs_components_copy(*args)


@pytest.mark.parametrize("position", range(5))
def test_frame_copy_takes_no_array_arguments(position):
    args = [{}, {}, type, type, type]
    args[position] = np.arange(10)[::2]
    with pytest.raises(TypeError):
        _native.frame_info_copy(*args)


@pytest.mark.parametrize("position", [2, 3])
def test_ephemeris_cache_rejects_strided_byte_payloads_before_storing(position):
    for function, arguments in native_cases():
        if function.__name__ == "store":
            invalid = arguments.copy()
            storage = np.zeros(arguments[position].size * 2, dtype=np.uint8)
            invalid[position] = storage[::2]
            assert not invalid[position].flags.c_contiguous
            with pytest.raises(TypeError, match="not contiguous"):
                function(*invalid)
            assert function.__self__.stats()["entries"] == 0
            break
    else:
        pytest.fail("EPV00 store fixture missing")


@pytest.mark.parametrize("method,position", [("store", 2), ("store_state", 4)])
def test_precession_cache_rejects_strided_matrix_payload_before_storing(method, position):
    for function, arguments in native_cases():
        if (
            isinstance(getattr(function, "__self__", None), _native.Pnm06aCache)
            and function.__name__ == method
        ):
            invalid = arguments.copy()
            invalid[position] = np.zeros(arguments[position].size * 2, dtype=np.uint8)[::2]
            with pytest.raises(TypeError, match="not contiguous"):
                function(*invalid)
            assert function.__self__.stats()["entries"] == 0
            break
    else:
        pytest.fail("PNM06A store binding is absent from the native buffer inventory")


def test_realization_buffer_fixture_exercises_canonical_native_chebyshev_branch():
    nodes, weights = roots_legendre(48)
    function, arguments = _planck18_realization_case(nodes, weights)
    values, counts = function(*arguments)
    assert values.shape == (4096,) and values.dtype == np.dtype(np.float64)
    assert np.isfinite(values).all() and (values > 0).all()
    assert counts["supported_physics_key"]
    assert counts["rows"] == counts["chebyshev_rows"] == 4096
    assert counts["setup_attempts"] == 1 and counts["setup_integrand_samples"] == 49
    assert not counts["setup_failed"]
    assert counts["quadrature_rows"] == counts["equal_rows"] == counts["tiny_interval_rows"] == 0
    assert counts["nonfinite_or_wrong_sign_rows"] == 0


@pytest.mark.parametrize(
    "function,args", native_cases(), ids=lambda v: getattr(v, "__name__", None)
)
def test_every_native_binding_accepts_readonly_snapshots_without_input_mutation(function, args):
    readonly = []
    saved = []
    for i, argument in enumerate(args):
        if function is _native.cartesian_translate and i < 3:
            components = [a.copy() for a in argument]
            if i < 2:
                for component in components:
                    component.flags.writeable = False
                    saved.append((component, component.copy()))
            readonly.append(components)
            continue
        if (
            (
                i == 1
                and function
                in (
                    _native.block_sum,
                    _native.block_expand,
                    _native.bayesian_visits,
                    _native.fits_bits,
                    _native.fits_decode,
                    _native.fits_pixels,
                    _native.index_order,
                    _native.index_byte_order,
                )
            )
            or (i == 4 and function in (_native.cartesian_rows, _native.spherical_rows))
            or (i == 6 and function is _native.cartesian_product)
            or (i >= 3 and function is _native.polar_rows and argument is not None)
            or (i == 0 and function in (_native.wrap_longitudes, _native.fits_decode_owned))
            or (i == 2 and function is _native.prepare_ccd)
            or (i == 3 and function is _native.table_gather_runs)
        ):
            # Explicit writable destination or in-place operation.
            readonly.append(argument.copy())
            continue
        if isinstance(argument, np.ndarray):
            snapshot = argument.copy()
            snapshot.flags.writeable = False
            readonly.append(snapshot)
            saved.append((snapshot, snapshot.copy()))
        else:
            readonly.append(argument)
    function(*readonly)
    for actual, expected in saved:
        np.testing.assert_array_equal(actual, expected)
        assert not actual.flags.writeable


@pytest.mark.parametrize("missing", [False, True])
def test_public_image_accepts_unaligned_array_and_kernel_without_mutating(missing):
    rng = np.random.default_rng(7)
    image = unaligned(rng.normal(100, 3, (64, 64)))
    kernel = unaligned(np.ones((25, 25)))
    if missing:
        image[30, 30] = np.nan
    image_before, kernel_before = image.copy(), kernel.copy()
    with capture_dispatch() as routes:
        actual = fast_convolution.convolve(image, kernel)
    expected = convolution.convolve(image, kernel)
    np.testing.assert_allclose(
        actual, expected, rtol=0, atol=64 * np.finfo(float).eps * np.nanmax(abs(image))
    )
    assert any(k[1] == "rust" for k in routes)
    np.testing.assert_array_equal(image, image_before)
    np.testing.assert_array_equal(kernel, kernel_before)


@pytest.mark.parametrize("planck", [False, True])
def test_public_cosmology_accepts_unaligned_redshift(planck):
    z = unaligned(np.linspace(0, 4, 256))
    if planck:
        fast, reference = fast_cosmology.Planck18, cosmology.Planck18
    else:
        fast = fast_cosmology.FlatwCDM(70, 0.3, w0=-0.9)
        reference = cosmology.FlatwCDM(70, 0.3, w0=-0.9)
    original = z.copy()
    with capture_dispatch() as routes:
        output = fast.comoving_distance(z)
    expected = reference.comoving_distance(z)
    np.testing.assert_allclose(output.value, expected.value, rtol=2e-11, atol=2e-8)
    assert any(k[1] == "rust" for k in routes)
    np.testing.assert_array_equal(z, original)


def test_native_tan_rejects_column_major_coordinates_instead_of_reinterpreting_rows():
    for function, arguments in native_cases():
        if function is _native.tan_transform:
            arguments[0] = np.asfortranarray(np.arange(512.0).reshape(256, 2))
            with pytest.raises(ValueError, match="C-contiguous"):
                function(*arguments)
            break
    else:
        pytest.fail("TAN fixture missing")


@pytest.mark.parametrize("key_count", [0, 9])
def test_composite_grouping_rejects_unsupported_key_counts(key_count):
    with pytest.raises(ValueError, match="1..=8"):
        _native.table_group_indices_multi(np.zeros((key_count, 3), dtype=np.uint64))


def test_composite_grouping_rejects_reinterpretable_layouts_and_wrong_dtypes():
    keys = np.arange(24, dtype=np.uint64).reshape(3, 8)
    for invalid in [np.asfortranarray(keys), keys[:, ::2]]:
        with pytest.raises(ValueError, match="C-contiguous"):
            _native.table_group_indices_multi(invalid)
    for invalid in [
        keys.astype(np.int64),
        keys.astype(np.float64),
        keys.reshape(-1),
        keys.astype(keys.dtype.newbyteorder("S")),
    ]:
        with pytest.raises(TypeError):
            _native.table_group_indices_multi(invalid)


@pytest.mark.parametrize("key_count", [1, 8])
def test_composite_grouping_empty_has_exact_intp_output(key_count):
    order, boundaries = _native.table_group_indices_multi(np.empty((key_count, 0), dtype=np.uint64))
    assert order.shape == boundaries.shape == (0,)
    assert order.dtype == boundaries.dtype == np.dtype(np.intp)


def test_index_byte_order_declines_bad_layouts_and_rejects_overlap():
    kernel = _native.index_byte_order
    raw = np.zeros((100, 16), "u1")
    out = np.full(100, -1, "i8")
    for bad in (raw[::-1], raw[:, ::2], raw[:, :0], np.broadcast_to(raw[:1], raw.shape)):
        assert kernel(bad, out) is False
    assert kernel(raw, out[:99]) is False
    with pytest.raises((ValueError, TypeError)):
        kernel(raw, out.astype(">i8"))
    with pytest.raises(ValueError, match="overlapping"):
        kernel(raw[:, 8:], raw.view("i8").ravel()[:100])
    out.flags.writeable = False
    with pytest.raises((ValueError, TypeError, RuntimeError)):
        kernel(raw, out)
    assert (out == -1).all()
