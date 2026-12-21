"""Astropy-compatible imports with guarded Rust acceleration.

Change ``astropy`` imports to ``rastropy``. Unaccelerated namespaces are the
original Astropy modules and retain their class identities and registries.
"""

import importlib as _importlib

import astropy as _astropy

from ._compat import install_aliases as _install_aliases
from ._config import capture_dispatch as capture_dispatch
from ._config import use_backend as use_backend
from ._table_scope import accelerate_tables as accelerate_tables

__version__ = "0.13.0"
__astropy_version__ = _astropy.__version__
_TIMESERIES_REFERENCE = "7.2.4"
__all__ = list(_astropy.__all__) + [
    "accelerate_absorption_distance",
    "accelerate_angle_lists",
    "accelerate_angle_parsing",
    "accelerate_geodetic",
    "accelerate_space_motion",
    "accelerate_bayesian_blocks",
    "accelerate_binning_pipeline",
    "accelerate_blocks",
    "accelerate_bootstrap",
    "accelerate_cutouts",
    "accelerate_ccdproc",
    "accelerate_biweight",
    "accelerate_column_sort",
    "accelerate_coordinate_formatting",
    "accelerate_coordinates",
    "accelerate_cosmology",
    "accelerate_curved_distances",
    "accelerate_datetime",
    "accelerate_datetime64",
    "accelerate_downsampling",
    "accelerate_ecsv",
    "accelerate_fits",
    "accelerate_fits_bits",
    "accelerate_fits_cards",
    "accelerate_fits_close",
    "accelerate_fits_getdata",
    "accelerate_fits_getheader",
    "accelerate_fits_getval",
    "accelerate_fits_info",
    "accelerate_fits_open",
    "accelerate_fits_columns",
    "accelerate_fits_header_copies",
    "accelerate_fits_header_edits",
    "accelerate_fits_tables",
    "accelerate_fits_text",
    "accelerate_flat_models",
    "accelerate_frame_copies",
    "accelerate_gammapy_covariance",
    "accelerate_gammapy_fits",
    "accelerate_gammapy_regions",
    "accelerate_gammapy_sensitivity",
    "accelerate_gaussian_integration",
    "accelerate_gaussians",
    "accelerate_geometry",
    "accelerate_hstack",
    "accelerate_hubble_scales",
    "accelerate_image_limits",
    "accelerate_image_rendering",
    "accelerate_plot_legends",
    "accelerate_lensing",
    "accelerate_lensing_distances",
    "accelerate_lens_predictions",
    "accelerate_lens_ensembles",
    "accelerate_lensing_kde",
    "accelerate_index_lookup",
    "accelerate_indexed_slicing",
    "accelerate_jackknife",
    "accelerate_lomb_scargle",
    "accelerate_metadata_copies",
    "accelerate_observing",
    "accelerate_polynomial_fits",
    "accelerate_quantities",
    "accelerate_sigma_clip",
    "accelerate_spectral",
    "accelerate_spectral_cube",
    "accelerate_table_records",
    "accelerate_table_rows",
    "accelerate_table_sort",
    "accelerate_tables",
    "accelerate_uncertainties",
    "accelerate_unit_parsing",
    "accelerate_vstack",
    "accelerate_time_order",
    "accelerate_time_scales",
    "accelerate_time_strings",
    "accelerate_transit_search",
    "accelerate_wcs_axes",
    "accelerate_wcs_copies",
    "accelerate_wcs_headers",
    "accelerate_wcs_overlays",
    "capture_dispatch",
    "reuse_density_units",
    "reuse_ephemerides",
    "reuse_fft_kernels",
    "reuse_precession_nutation",
    "reuse_unit_systems",
    "reuse_wcs_transforms",
    "reuse_pixel_mappings",
    "accelerate_pixel_mappings",
    "use_backend",
]
_install_aliases()


def accelerate_datetime():
    """Batch Python datetime and timedelta conversions on original Astropy classes."""
    from .time._objects import scope

    return scope()


def accelerate_time_strings():
    """Batch numeric Time.strptime and Time.strftime, including ISO string output."""
    from .time._text import scope

    return scope()


def accelerate_observing():
    """Share exact Earth positions and rotation matrices across observation times.

    Within a synchronous main-thread scope the original ERFA routines compute
    new dates. A bounded per-function table reuses exact date pairs on
    later calls. The standard ICRS to GCRS transform can also reuse
    astrometric parameters across sources with the same observation time.
    Repeated solar and lunar observations can share light-time iterations.
    The scope temporarily wraps the registered transform's function,
    the apparent body position helper and four top-level ERFA functions.
    Existing Astropy imports remain usable.
    """
    from ._observing import scope

    return scope()


def accelerate_bayesian_blocks():
    """Prune event and Gaussian point-measure searches on existing Astropy imports."""
    from .stats._events import scope

    return scope()


def accelerate_bootstrap():
    """Batch eligible astropy.stats.bootstrap draws on the main thread."""
    from .stats._bootstrap import scope

    return scope()


def accelerate_jackknife():
    """Accelerate supported statistics looked up inside this main-thread scope."""
    from .stats.jackknife import scope

    return scope()


def accelerate_biweight():
    """Accelerate array-axis reductions in Astropy and loaded Photutils backgrounds."""
    from .stats._biweight import scope

    return scope()


def accelerate_frame_copies():
    """Accelerate coordinate frame and WCS deep copies in existing Astropy code."""
    from ._frame_copy import scope

    return scope()


def accelerate_column_sort():
    """Use stable numeric and byte string ordering on Astropy tables and indices."""
    from .table._order import scope

    return scope()


def accelerate_table_sort():
    """Accelerate multi-key argsort and in-place sort on original Table and QTable.

    Enter once on the main thread. Astropy retains column mutation and indices.
    """
    from .table._sort import SortScope

    return SortScope()


def accelerate_cutouts(*, photutils=False):
    """Use Rust for Astropy's 2D overlap geometry on the main thread.

    With photutils=True also accelerate Centroid of Mass measurements
    through photutils.centroids.centroid_sources in the tested runtime.
    Enter before importing that function by name.
    """
    from .nddata.utils import _scope

    return _scope(photutils)


def accelerate_blocks():
    """Temporarily accelerate Astropy block sums, means and replication.

    Wraps the package and blocks module on the main thread, including the
    original block_replicate alias in Photutils Background2D when loaded.
    Other pre-existing aliases remain unchanged.
    """
    from .nddata.blocks import _scope

    return _scope()


def accelerate_uncertainties(*, ccd_arithmetic=False):
    """Fuse independent StdDevUncertainty arithmetic on ordinary float64 planes.

    With ccd_arithmetic=True, also accelerate default CCDData arithmetic
    and copies of simple float64 images. Use on the main thread.
    Unsupported calls go to Astropy.
    """
    from ._uncertainty import UncertaintyScope

    if type(ccd_arithmetic) is not bool:
        raise TypeError("ccd_arithmetic must be a bool")
    return UncertaintyScope(ccd_arithmetic=ccd_arithmetic)


def accelerate_ccdproc(*, lacosmic=True, fused_lacosmic=False):
    """Accelerate CCDProc stacks, spatial medians, detector noise and cosmic-ray cleaning.

    Enter on the main thread with CCDProc installed. The scope includes
    accelerate_sigma_clip and tracks accepted reductions in `combinations`.
    Use `ccdproc.combine` inside the scope for whole-list acceleration.
    `fused` counts whole-list calls. Earlier aliases use the Combiner hooks.
    `spatial_medians` counts supported median_filter and cosmicray_median
    calls, including the inner array operation for CCDData inputs.
    `separable_medians` counts supported Astro-SCRAPPY filters inside
    `cosmicray_lacosmic`. Pass lacosmic=False to leave those filters alone.
    With fused_lacosmic=True the scope can also run the whole detector
    in Rust. `detectors` counts these calls and `detector_iterations`
    counts their executed iterations. Earlier detect_cosmics aliases
    continue through the individual filter hooks.
    `palette_medians` counts the subset using compressed histograms.
    `deviations` counts native noise planes in create_deviation.
    `resolved_windows` counts windows that required exact selection
    from the original pixels because a bin had no unique inverse.
    """
    from ._sigma_scope import _SigmaScope

    if type(lacosmic) is not bool:
        raise TypeError("lacosmic must be a bool")
    if type(fused_lacosmic) is not bool:
        raise TypeError("fused_lacosmic must be a bool")
    if fused_lacosmic and not lacosmic:
        raise ValueError("fused_lacosmic requires lacosmic=True")
    return _SigmaScope(ccdproc=True, lacosmic=lacosmic, fused_lacosmic=fused_lacosmic)


def accelerate_coordinate_formatting():
    """Batch original SkyCoord.to_string and Angle.to_string calls on catalogs."""
    from .coordinates._format import scope

    return scope()


def accelerate_angle_lists():
    """Collect homogeneous lists of numbers or scalar angles in Rust.

    Keep the original Astropy classes for Angle, Longitude, Latitude,
    SkyCoord and QTable. Other inputs retain the Astropy constructors.
    """
    from .coordinates._angle_lists import scope

    return scope()


def accelerate_space_motion():
    """Batch position and proper-motion representation changes for large catalogs.

    Apply the scope around SkyCoord.apply_space_motion on ordinary
    unit-spherical directions. Astropy and ERFA keep the frame, epoch,
    actual propagation, warnings and output coordinate construction.
    """
    from .coordinates._space_motion import scope

    return scope()


def accelerate_geodetic():
    """Convert observatory coordinates and tracks with EarthLocation.from_geodetic.

    Look up the classmethod inside this scope. Numeric degrees, degree or
    radian quantities and heights in m or km can run in Rust. Astropy
    handles other inputs and provides the public EarthLocation class.
    """
    from .coordinates._geodetic import scope

    return scope()


def accelerate_coordinates():
    """Accelerate degree pairs, separations, SkyCoord lists, stack and concatenate.

    Temporarily wraps the original SkyCoord constructor, NumPy dispatch and
    the frame separation helper on the main thread. Aliases retain identity.
    """
    from .coordinates._batch import scope

    return scope()


def accelerate_ecsv():
    """Temporarily accelerate scalar ECSV reads and writes on original Astropy tables."""
    from .table._ecsv import read_write_scope

    return read_write_scope()


def accelerate_fits():
    """Accelerate FITS headers, columns, table output, integer images, checksums, text and bits.

    Include lazy data access and close in the main-thread context. Works
    with existing Astropy HDU classes, functions and CCDData readers.
    """
    from ._fits_image import scope

    return scope()


def accelerate_fits_cards():
    """Accelerate scalar Card indexing and unpacking in Astropy FITS tables."""
    from ._fits_fields import scope

    return scope()


def accelerate_fits_getdata(*, unsigned=False):
    """Read image arrays with fits.getdata on ordinary local paths.

    Rust locates the image. Astropy still maps or reads the pixels.
    Pass unsigned=True to also decode eligible FITS pseudo-unsigned
    integer arrays in Rust with the same native dtype and ownership.
    Unsupported calls and files use the original convenience function.
    """
    from ._fits_getdata import scope

    return scope(unsigned=unsigned)


def accelerate_fits_getheader():
    """Read independent, editable primary and first-extension Astropy FITS headers.

    Call fits.getheader through the module in this context. Supported local
    files are reread on each call. Unsupported inputs use the original reader.
    """
    from ._fits_getheader import scope

    return scope()


def accelerate_fits_info():
    """Summarize local image and binary table files through fits.info.

    Rust reads the header fields needed for the summary. Astropy formats
    and writes the results. Unsupported files use the original reader.
    """
    from ._fits_info import scope

    return scope()


def accelerate_fits_open():
    """Locate delayed images while Astropy opens and traverses local FITS files.

    Include open, data and header access, and close inside the context.
    Astropy retains the HDU classes, file objects, indexing and array reads.
    Unsupported HDUs use the original reader.
    """
    from ._fits_open import scope

    return scope()


def accelerate_fits_getval(*, assume_immutable=False):
    """Accelerate fits.getval on ordinary local FITS files with empty primary arrays.

    The default rechecks header bytes on every call. Set assume_immutable=True
    only when files, paths and read permissions remain fixed throughout the
    block. This allows reuse of up to 64 validated primary headers.
    """
    from ._fits_getval import scope

    return scope(assume_immutable=assume_immutable)


def accelerate_fits_close():
    """Gather retained binary table columns in Rust during FITS close.

    Use with ordinary read-only memory-mapped FITS files. Include the
    close in this scope. Astropy decides when data views are released.
    """
    from ._fits_detach import scope

    return scope()


def accelerate_fits_columns():
    """Batch fixed numeric column definitions, retaining Astropy's FITS objects."""
    from ._fits_columns import scope

    return scope()


def accelerate_fits_bits():
    """Accelerate FITS binary table X fields on original Astropy objects.

    Include field access, edits and any flush or close in the same scope.
    """
    from ._fits_bits import scope

    return scope()


def accelerate_fits_header_copies():
    """Batch shallow copies of ordinary FITS cards and rebuild their keyword indices."""
    from ._fits_header_copy import scope

    return scope()


def accelerate_fits_header_edits():
    """Compact ordinary FITS headers during strip, slice and wildcard deletion.

    Use on the main thread with exclusive access to the headers. Also covers
    structural stripping when a new HDU reuses an existing table header.
    """
    from ._fits_header_edits import scope

    return scope()


def accelerate_fits_tables(*, masks=False):
    """Check packed FITS fields on read and pack scalar fields on write.

    Pass masks=True to scan floating and complex fields for missing values
    together. Astropy still creates the table and handles integer and text masks.
    """
    from ._fits_pack import scope

    return scope(masks=masks)


def accelerate_fits_text():
    """Accelerate fixed-width FITS text fields on original Astropy records.

    Include column access and any update or close in the main-thread scope.
    Includes fixed-width ASCII table numbers. Raw bytes, unsupported fields
    and earlier cache hits stay upstream.
    """
    from ._fits_text import scope

    return scope()


def accelerate_flat_models():
    """Accelerate repeated FlatLambdaCDM(H0, Om0) construction.

    Use on the main thread around repeated model construction. The first
    eligible model uses Astropy. Explicit optional parameters, nonstandard
    units and unsupported values retain the original constructor.
    """
    from ._flat_models import scope

    return scope()


def accelerate_geometry(*, workers=None):
    """Accelerate spherical conversions, Cartesian arithmetic and longitude wrapping.

    Temporarily wrap the original coordinate representation and angle methods
    in the owning main-thread context. Existing class aliases remain usable.
    Large coordinate conversions, rotations and translations can use up to eight
    workers. Set workers=1 for serial execution. When omitted the worker
    limit also respects OMP_NUM_THREADS and RAYON_NUM_THREADS.
    Other inputs use the original Astropy behavior.
    """
    from ._geometry import scope

    if workers is not None and (type(workers) is not int or not 1 <= workers <= 8):
        raise ValueError("workers must be None or an integer between 1 and 8")
    return scope(workers)


def accelerate_datetime64(*, format_strings=False):
    """Accelerate eligible NumPy timestamps on the original Astropy Time class.

    The main-thread scope temporarily wraps TimeDatetime64.set_jds, including
    for previously imported aliases. Other contexts use the original parser.
    With format_strings=True, also accelerate ISO, ISOT and YDAY output.
    This temporarily wraps the original TimeString.value property.
    """
    from .time import _accelerate_datetime64

    return _accelerate_datetime64(format_strings)


def accelerate_lomb_scargle():
    """Accelerate regular-frequency Lomb-Scargle searches on the main thread.

    Includes previously imported Astropy classes and Lightkurve calls.
    Astropy retains method selection, units, time handling and FFTs.
    """
    from ._lomb_scargle import scope

    return scope()


def accelerate_quantities(*, scalars=False):
    """Batch lists and tuples of ordinary measurements on the original Quantity.

    A main-thread context temporarily wraps Quantity.__new__,
    Quantity.__iter__ and Quantity.__array_function__. Iteration yields
    ordinary Quantity views or independent scalars, one at a time.
    Quantity construction, np.stack and supported concatenations can use
    Rust to collect same-shape floating measurements. With scalars=True
    the constructor also handles individual numbers in ordinary units.
    Other calls delegate.
    """
    from ._quantity_scope import QuantityScope

    return QuantityScope(scalars=scalars)


def accelerate_sigma_clip():
    """Accelerate global and exposure-stack clipping on Astropy's SigmaClip class.

    A main-thread scope covers previously imported aliases and downstream
    consumers such as SigmaClippedStats. See docs/sigma-clip.md for limits.
    """
    from ._sigma_scope import _SigmaScope

    return _SigmaScope()


def accelerate_spectral():
    """Fuse selected spectral and flux density conversions on large arrays.

    Wrap UnitBase.to on the main thread. Astropy resolves unit scales,
    equivalencies and Quantity return types, including downstream aliases.
    """
    from ._spectral import scope

    return scope()


def accelerate_gaussian_integration():
    """Batch Gaussian kernel and source integration with Astropy's original models.

    Covers mode="integrate" in discretize_model and Gaussian kernels.
    Adaptive bins, unsupported grids and other models use SciPy.
    """
    from ._quadrature import scope

    return scope()


def accelerate_spectral_cube():
    """Stream velocity-axis moments on standard masked SpectralCube data.

    Requires spectral-cube 0.7.0. Use on the main thread around existing
    moment, moment0, moment1, moment2 and linewidth calls. The original
    package retains its projection, unit, WCS and warning handling.
    """
    from ._cube_moments import scope

    return scope()


def accelerate_time_order():
    """Detect already ordered split dates during TimeSeries index construction."""
    from .time._order import scope

    return scope()


def accelerate_time_scales():
    """Accelerate two-part date arithmetic, scale conversions and observer corrections."""
    from .time._scales import scope

    return scope()


def accelerate_transit_search(*, workers=None):
    """Accelerate eligible fast BoxLeastSquares likelihood or SNR searches.

    Independent periods can use up to eight threads. An explicit workers
    limit (1 through 8) overrides the automatic environment limits.

    Enter on the main thread. The original public class handles units, input
    validation and formatting. The scope temporarily replaces the low-level
    fast helper and restores it on exit. See docs/transit-search.md.
    """
    from ._bls_scope import _TransitSearch

    return _TransitSearch(workers)


def accelerate_polynomial_fits(*, models=False):
    """Build 1D polynomial Jacobians in Rust for compatible Astropy fitters.

    Set models=True to also evaluate polynomial series and build the
    basis matrices used by LinearLSQFitter.
    This temporary scope preserves existing imports and fitter instances.
    Enter on the main thread. See docs/polynomial-fits.md for exact limits.
    """
    from ._polynomial import PolynomialFitScope

    return PolynomialFitScope(models=models)


def accelerate_gaussians(*, photutils=False):
    """Accelerate Gaussian1D profiles and derivatives and Gaussian2D evaluation.

    Set photutils=True to also batch ordinary unitless Gaussian catalogs
    passed to photutils.datasets.make_model_image. Use on the main thread.
    """
    from ._gaussian import GaussianScope

    return GaussianScope(photutils)


def accelerate_pixel_mappings(
    *,
    reproject=False,
    max_bytes=0,
    max_entries=64,
    workers=None,
    interpolate=True,
    bounded_roundtrip=False,
):
    """Project large, matching celestial frames in blocks with WCSLIB and Rust.

    Use astropy.wcs.utils.pixel_to_pixel through the module in this scope.
    No cache by default. Set max_bytes to also retain complete mappings for
    repeats. Set reproject=True to include Reproject's interpolation bindings.
    Use workers=1 for serial projection or request up to eight workers.
    The default limits large grids to four workers and respects CPU affinity.
    With reproject=True, nearest and bilinear sampling of supported image
    planes also run in Rust. Set interpolate=False for mapping only.
    With reproject=True, bounded_roundtrip=True permits a conservative
    plane residual check on small TAN/SIN fields. Coordinates still use
    the same WCSLIB forward path. Uncertain tiles use the full reverse
    transform. See the numerical assumptions in development352/PROOF.md.
    """
    from .wcs._mapping import MappingScope

    return MappingScope(
        reproject,
        max_bytes,
        max_entries,
        project=True,
        workers=workers,
        interpolate=interpolate,
        bounded_roundtrip=bounded_roundtrip,
    )


def reuse_fft_kernels():
    """Reuse a kernel transform and interpolation weights across real image planes.

    Inside this main-thread scope use rastropy.convolution.convolve_fft
    or pass the yielded callable to a consumer such as spatial_smooth.
    The original Astropy namespace and its previously bound callbacks stay intact.
    """
    from .convolution._planes import scope

    return scope()


def reuse_pixel_mappings(*, reproject=False, max_bytes=256 * 2**20, max_entries=64):
    """Reuse full pixel-to-pixel mappings for repeated celestial image grids.

    Use astropy.wcs.utils.pixel_to_pixel through the module in this scope.
    Set reproject=True to include Reproject's interpolation and roundtrip
    check. No image data, interpolated values or masks are stored.
    """
    from .wcs._mapping import MappingScope

    return MappingScope(reproject, max_bytes, max_entries)


def accelerate_wcs_axes():
    """Select celestial axes and measure projected pixel scales on ordinary WCS objects.

    Access WCS.celestial or look up astropy.wcs.utils.proj_plane_pixel_scales
    inside the block. WCSLIB still selects and normalizes the axes.
    """
    from .wcs._axes import scope

    return scope()


def accelerate_wcs_copies():
    """Deep-copy WCS objects without installing global coordinate frame copiers."""
    from ._wcs_components import scope

    return scope()


def accelerate_wcs_headers():
    """Prepare standard celestial FITS headers and SIP arrays before WCSLIB calls."""
    from .wcs._header import scope

    return scope()


def accelerate_wcs_overlays():
    """Accelerate WCSAxes overlays between Galactic, ICRS and scalar TT FK5.

    Requires Matplotlib. Use on the main thread with a fixed frame graph
    and standard units. Only the small rotation matrices are retained.
    """
    from ._wcs_overlay import scope

    return scope()


def reuse_wcs_transforms(*, max_bytes=640 * 2**20, max_entries=64):
    """Reuse repeated 2D SIN and TAN grids on original Astropy WCS objects.

    Each scope retains at most max_bytes of coordinate and model payloads.
    Matching checks every input bit and returns a new writable output.
    WCSLIB computes misses. Use on the main thread with stable inputs and
    WCS state during each call. Closing the scope releases all entries.
    """
    from .wcs._reuse import GridScope

    return GridScope(max_bytes, max_entries)


def accelerate_unit_parsing():
    """Recognize ordinary compound units and speed up unknown-name diagnostics."""
    from ._unit_text import scope

    return scope()


def reuse_unit_systems():
    """Reuse Astropy's SI and CGS searches for repeated composite units.

    Use on the main thread with stable built-in units and definitions. This
    temporarily shadows two inherited cached properties on CompositeUnit.
    Quantity arithmetic and the instance caches remain Astropy's own.
    """
    from ._unit_system import UnitSystemScope

    return UnitSystemScope()


def accelerate_metadata_copies():
    """Batch nested metadata copies in Astropy tables, columns and NDData."""
    from ._metadata_copy import MetadataScope

    return MetadataScope()


def accelerate_absorption_distance():
    """Batch eligible original FlatLambdaCDM.absorption_distance vectors."""
    from ._flat_distance import DistanceScope

    return DistanceScope()


def accelerate_hubble_scales():
    """Accelerate lazy h, Hubble distance and Hubble time on standard FLRW models."""
    from ._hubble_scales import scope

    return scope()


def accelerate_gammapy_covariance(*, shared_model=False):
    """Accelerate Gammapy 2.2 covariance blocks in a fixed, Ray-free environment.

    Use on the main thread with exclusive access to the model. Keep the
    installation, import machinery and working directory fixed in the scope.
    Set shared_model=True for spectra sharing a single normalization parameter.
    """
    from ._gammapy_covariance import scope

    return scope(shared_model=shared_model)


def accelerate_gammapy_regions(*, maps=False):
    """Copy celestial circles and their coordinate caches during Gammapy 2.2 slices.

    Use on the main thread with standard Astropy, regions and copy protocols.
    Give the scope exclusive access to the map geometry and its nested state.
    Set maps=True to include ordinary RegionNDMap copies with numeric axes.
    Use unmodified copy protocols and no callbacks that inspect the memo.
    """
    if maps:
        from ._gammapy_maps import scope
    else:
        from ._gammapy_regions import scope

    return scope()


def accelerate_gammapy_fits(*, flux_points=False, joint=False, batch=False, minuit_batch=False):
    """Accelerate WStat trials in synchronous Gammapy 2.2 spectrum fits.

    Use on the main thread with exclusive access to the fitted datasets
    and no callbacks. The response and ON/OFF maps must stay fixed.
    For a single fixed flux-point dataset use flux_points=True to reuse
    reference fluxes during Fit.run. Keep its data and reference model fixed.
    With joint=True, Fit.run can integrate one spectrum for several ON/OFF
    datasets on identical energy grids. Fit.stat_profile also supports
    explicit float64 scans without reoptimization. Keep masks and exposures fixed.
    Use batch=True to combine ON/OFF observations with a shared scale
    during fixed profiles and SciPy confidence searches. minuit_batch=True
    enables the same reduction inside Fit.optimize's Minuit trials for one
    shared normalization. Keep the model, counts, covariance and response
    maps fixed between solver trials.
    """
    from ._gammapy_fits import scope

    return scope(flux_points=flux_points, joint=joint, batch=batch, minuit_batch=minuit_batch)


def accelerate_gammapy_sensitivity(*, batch=False):
    """Reuse fixed ON/OFF inputs within Gammapy 2.2 normalization searches.

    Requires the optional Gammapy profile. Use on the main thread with
    exclusive access to the fitted model and its datasets. Pass batch=True
    to precompute eligible trial grids within one synchronous search.
    """
    from ._gammapy_sensitivity import scope

    return scope(batch=batch)


def accelerate_lensing_distances():
    """Accelerate scalar angular diameter queries on lenstronomy flat distance grids."""
    from ._lensing_distances import scope

    return scope()


def accelerate_plot_legends():
    """Accelerate automatic legend placement on dense scatter plots and lines.

    Requires Matplotlib. The scope preserves its choice of location, leaving
    plotting and transforms in Matplotlib. See docs/benchmarks/development353.
    """
    from ._plot_legends import scope

    return scope()


def accelerate_image_rendering(*, fused=False):
    """Accelerate linear and square-root image normalization and color lookup.

    Use with the pinned Matplotlib stack on the main thread. Covers eligible
    two-dimensional ImageNormalize and Matplotlib colormap calls in the scope.
    Set fused=True to also combine Matplotlib's plain linear Normalize and
    color lookup on finite unmasked float64 images with a ready palette.
    """
    from ._image_rendering import scope

    return scope(fused=fused)


def accelerate_image_limits():
    """Accelerate exact percentiles and select ZScale samples for Astropy's fit."""
    from ._image_limits import scope

    return scope()


def accelerate_lens_ensembles(*, workers=1):
    """Batch independent emcee proposals for flat hierArc time-delay posteriors.

    Use on the main thread with the standard hierArc 1.1.2 two-parameter
    model. Rust workers (1 to 8) operate on independent proposals. The
    sampler, proposal moves, backend and NumPy random state stay in Python.
    """
    from ._lens_ensembles import scope

    return scope(workers)


def accelerate_lens_predictions():
    """Combine flat-grid distance predictions in hierArc lens likelihoods."""
    from ._lens_predictions import scope

    return scope()


def accelerate_lensing_kde():
    """Reuse whitened posterior samples in lenstronomy's two-distance KDE."""
    from ._lensing_kde import scope

    return scope()


def accelerate_lensing():
    """Batch adjacent Astropy distance integrals in lenstronomy's CosmoInterp.

    This optional integration requires lenstronomy. Combine with
    reuse_density_units() to also reuse the CGS search across models.
    """
    from ._flat_distance import DistanceScope

    return DistanceScope(lens=True)


def reuse_density_units():
    """Reuse Astropy's CGS unit search across original FlatLambdaCDM models.

    An explicit main-thread scope for samplers that construct many models.
    Shadows one inherited cached property, retaining per-model arithmetic
    and the original constructor. See docs/cosmology.md for eligibility.
    """
    from ._density import DensityScope

    return DensityScope()


def accelerate_curved_distances():
    """Batch eligible LambdaCDM distance and time integrals for real redshift arrays.

    Astropy handles analytic solutions and public units. Rust evaluates
    only scalar quadrature loops on the qualified stack.
    """
    from ._curved_distances import scope

    return scope()


def accelerate_cosmology():
    """Explicitly accelerate bounded vectors on original FlatLambdaCDM objects.

    Original models, public classes and realization/default-object identities
    remain unchanged. Three inherited private integral methods are temporarily
    wrapped in one main-thread Context. Plain numeric arrays and certified
    ordinary unitless Columns in distance calls can use the existing native
    integral engine. Column age/lookback, custom metadata/classes and unsupported
    domains retain original calls. No model or result cache is introduced.

    Numerical agreement is tolerance-based, not bitwise or formally uniform.
    Private reflection, allocations, complete floating-point/errno state and
    asynchronous behavior remain outside the validated contract.
    """
    from ._cosmology_scope import _CosmologyScope

    return _CosmologyScope()


def accelerate_binning_pipeline(*, mean=True):
    """Accelerate admitted gaps, index work and default-mean preparation.

    This explicit context owns original aggregate code and a guarded reduction
    binding. It preserves classes and the default mean's NumPy division/mask
    reconstruction. Use mean=False for gap/index work alone. Scope exit
    restores owned bindings; imports install no patches.
    """
    from ._binning_pipeline import accelerate_binning_pipeline as factory

    return factory(mean=mean)


def accelerate_downsampling():
    """Batch supported explicit mean/median bins using original Astropy classes.

    Only the segmented reduction helper is temporarily owned. Original Time,
    bin selection, Quantity construction and BinnedTimeSeries state remain in
    Astropy. Unsupported calls retain the original reducer. General private
    state, allocation and reflection equivalence are not established.
    """
    from ._timeseries_scope import accelerate_downsampling as factory

    return factory()


def accelerate_index_lookup(*, dense_names=True, direct=True):
    """Accelerate integer and ASCII batches and Time points or windows on loc and loc_indices.

    Dense ASCII name requests can use an in-memory hash table of equal-name
    runs (up to 64 MiB). Set dense_names=False to use ordered search alone.
    With accelerate_indexed_slicing(), ordinary Table.loc batch selections
    can pass row numbers directly to slicing. Pass direct=False to keep the
    intermediate list. Public loc_indices results retain Astropy's types.
    """
    from .table._lookup import scope

    if type(dense_names) is not bool:
        raise TypeError("dense_names must be a bool")
    if type(direct) is not bool:
        raise TypeError("direct must be a bool")
    return scope(dense_names=dense_names, direct=direct)


def accelerate_indexed_slicing(*, lists=True, records=True):
    """Reduce relabeling memory for supported original indexed table gathers.

    Convert ordinary row-number lists once. For packed scalar records, split
    selected rows into separate columns in Rust. Pass records=False to use
    Astropy column slicing or lists=False for the array-only relabeler.
    Unsupported gathers, metadata, callbacks and runtimes use Astropy. Full
    private-state, allocation and reflection equivalence remain unproved.
    """
    from ._index_scope import accelerate_index_relabeling as factory

    if type(lists) is not bool:
        raise TypeError("lists must be a bool")
    if type(records) is not bool:
        raise TypeError("records must be a bool")
    return factory(lists=lists, records=records)


def accelerate_angle_parsing():
    """Explicitly batch-parse canonical sexagesimal catalogs using original classes.

    The bounded native parser extracts integer components; original NumPy/Angle
    code handles arithmetic and objects. Ordinary 1D Unicode arrays and standard
    byte-string Columns with degree/hour units can accelerate. The scope also
    wraps SkyCoord.__init__ for combined ICRS text batches. Unsupported calls
    retain original construction. The scope preserves selected parser/unit-cache
    transitions; complete hidden-state and reflection equivalence are unproved.
    """
    from ._angle_scope import accelerate_angle_parsing as factory

    return factory()


def reuse_ephemerides(*, max_bytes=64 * 2**20, max_entries=16):
    """Explicitly reuse identical EPV00 arrays in a bounded owning context.

    Original ERFA computes every miss; hits return fresh owned result arrays.
    No binding changes until entry. Only the ordinary validated CPython3.12/
    Astropy7.2.4/NumPy2.5.5/PyERFA2.0.1.5 Linux release context is admitted.
    Other runtimes and use_backend('astropy')/disable-env entry pass through.
    Supported inputs are equal-shape aligned contiguous plain float64 1D arrays,
    length3/100 or256..131072, integral JD1 in2415021..2488069 and finite
    normal-or-signed-zero abs(JD2)<=0.5. Other calls use original ERFA.

    Install/exit on the main thread and owning Context; nesting/reuse is refused.
    Entries clear on exit, including exceptions. Only top-level erfa.epv00 is
    temporarily wrapped; prebound aliases bypass reuse and reflection can see
    that wrapper. FENV sticky flags and complete hidden-state parity are not
    promised. Scope.counts/fallbacks/cache.stats() expose selected raw outcomes.
    """
    from ._ephemeris import _EphemerisReuse

    return _EphemerisReuse(max_bytes=max_bytes, max_entries=max_entries)


def reuse_precession_nutation(*, max_bytes=64 * 2**20, max_entries=16):
    """Explicitly reuse original ERFA matrices on identical ordinary TT grids.

    Original ERFA computes every miss. Hits return fresh owned, writable arrays;
    only the top-level erfa.pnm06a binding is temporarily owned by this scope.
    The guarded runtime and one-dimensional date domain match reuse_ephemerides.
    The two scopes can be composed; their retained-storage budgets are additive.
    Unsupported calls use original ERFA, and older native builds enter passively.
    Sticky floating status, traps and complete hidden-state parity are unproved.
    """
    from ._precession_nutation import reuse_precession_nutation as factory

    return factory(max_bytes=max_bytes, max_entries=max_entries)


def __getattr__(name):
    if name.startswith("_") and name not in _astropy.__all__:
        raise AttributeError(f"module 'rastropy' has no attribute {name!r}")
    try:
        result = _importlib.import_module(f"rastropy.{name}")
    except ModuleNotFoundError as exc:
        if exc.name not in {f"rastropy.{name}", f"astropy.{name}"}:
            raise
        result = getattr(_astropy, name)
    globals()[name] = result
    return result


def __dir__():
    return sorted(set(globals()) | set(dir(_astropy)))


def accelerate_table_records():
    """Gather independent columns from large structured arrays in Table and QTable.

    Use on the main thread with stable inputs. Astropy still resolves FITS
    fields and handles column types, units, names, metadata and non-copying views.
    """
    from .table._records import scope

    return scope()


def accelerate_table_rows():
    """Batch scalar records and same-table Row selections on Table and QTable.

    Use on the main thread with stable inputs. Astropy still builds columns,
    copies metadata and handles masks, mixed records and unsupported dtypes.
    """
    from .table._rows import scope

    return scope()


def accelerate_hstack():
    """Combine equal-length tables of numeric or fixed-width text columns.

    The reversible main-thread context covers existing Astropy hstack imports.
    Astropy validates arguments, converts inputs and merges table metadata.
    """
    from .table._horizontal import scope

    return scope()


def accelerate_vstack():
    """Stack homogeneous numeric columns and unmasked times on original Tables.

    The reversible main-thread context covers previously imported vstack aliases.
    Astropy validates arguments and merges the table metadata.
    """
    from .table._stack import scope

    return scope()
