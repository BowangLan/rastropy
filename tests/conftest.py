"""Optional CI profiles for suites that require a particular accelerated backend.

An ordinary pytest invocation always collects the complete suite. The portable
profile reports module-level skips explicitly. New tests run everywhere by default.
"""

import sys

import numpy as np
import pytest

# These suites also contain controls and negative cases. Run them together
# with the native positive controls on the primary interpreter.
CPYTHON_312 = frozenset(
    """
    binning_pipeline binning_preparation_cache coordinate_text coordinate_text_benchmarks
    cosmology_brent_api cosmology_brent_lowz cosmology_brent_original
    cosmology_brent_reference cosmology_inverse_observed default_mean_benchmarks
    default_mean_runtime_state default_mean_scope fits_image fits_owned guard_ambient
    lomb_scargle pipeline_observables spectral timeseries_benchmarks201
    timeseries_buffered_mean timeseries_facade timeseries_fenv_hardware
    timeseries_gap_entry vstack
    """.split()
)
NUMPY_255 = frozenset(
    """
    blocks ccd_prepare coordinate_formatting ecsv ecsv_read exposure fits_text
    fixed_width fixed_width_benchmarks fused_stack geometry geometry_conversion
    image_blocks_benchmarks interpolate kepler_clipping quantity_benchmarks
    quantity_clip quantity_collection sigma_axis sigma_mask_storage_ownership
    sigma_scope sky_batch sky_batch_benchmarks sky_degree_columns sky_match
    sky_match_benchmarks sky_search sky_search_alignment sky_search_benchmarks
    sky_table_columns table_sort transit_extremes transit_finite transit_objectives
    transit_search vincenty
    """.split()
)


def pytest_addoption(parser):
    parser.addoption(
        "--portable",
        action="store_true",
        help="Report native qualification suites outside the runtime profile as skipped.",
    )


def pytest_collection_modifyitems(config, items):
    if not config.getoption("--portable"):
        return
    for item in items:
        module = item.path.stem.removeprefix("test_")
        if sys.version_info[:2] != (3, 12) and module in CPYTHON_312:
            item.add_marker(pytest.mark.skip(reason="CPython 3.12 native qualification suite"))
        elif np.__version__ != "2.5.5" and module in NUMPY_255:
            item.add_marker(pytest.mark.skip(reason="NumPy 2.5.5 native qualification suite"))
