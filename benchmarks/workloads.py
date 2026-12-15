"""Astronomy workflow fixtures, shared identically by both implementations.

Generated data model survey use cases; they are NOT observations. Optional FITS
inputs let the exact same harness measure observed images and redshift catalogs.
"""

from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .ccd_reduction import CCD_CASES, build_ccd
from .ccd_reduction import GUIDE as CCD_GUIDE
from .clipping import CLASS_CASES, PHOTO_CASES, clipping_workload
from .coordinate_text import TEXT_CASES, build_text
from .cosmology_inverse import INVERSE_CASES
from .fixed_width import READ_CASES, build_read
from .gaussian import GAUSSIANS, GUIDE, build_gaussian
from .image_blocks import BLOCK_CASES, build_blocks
from .join_workloads import JOIN_CASES
from .kepler_clipping import FLUX_CASES, KEPLER_CASES, flux_case, kepler_case
from .linear_join_workloads import LINEAR_JOIN_CASES
from .model_grid import CASE as MODEL_GRID
from .model_grid import build_model_grid
from .quantity_collection import QUANTITY_CASES, build_quantities
from .sky_batch import BATCH_CASES, build_batch
from .sky_match import MATCH_CASES, build_match
from .sky_search import SEARCH_CASES, build_search
from .spectroscopy import GUIDE as SPEC_GUIDE
from .spectroscopy import SPECTRA, build_spectroscopy
from .time_input import CASE as TIME_INPUT
from .time_input import build_time_input
from .unit_system import SYSTEM_CASES, build_system

TIERS = {
    "smoke": (2_000, 128, 17),
    "medium": (100_000, 512, 65),
    "large": (1_000_000, 2048, 129),
    "super": (10_000_000, 4096, 257),
    "huge": (100_000_000, 16384, 257),
    "extreme": (1_000_000_000, 32768, 513),
}

# Exact quadratic dynamic programming, unlike the linear-size catalog cases.
EVENT_ROWS = dict(smoke=256, medium=1_000, large=5_000, super=10_000, huge=50_000, extreme=100_000)
GROUP_EPOCHS = dict(smoke=4, medium=4, large=32, super=256, huge=512, extreme=1024)
# Each trial folds the entire light curve, then scans six transit widths.
TRANSIT_GRIDS = {
    "smoke": (2_000, 32),
    "medium": (100_000, 256),
    "large": (1_000_000, 1_024),
    "super": (2_000_000, 4_096),
    "huge": (10_000_000, 10_000),
    "extreme": (100_000_000, 10_000),
}


@dataclass
class Workload:
    name: str
    reference: object
    candidate: object
    elements: int
    rtol: float = 2e-11
    atol: float = 2e-8
    description: str = ""
    resources: object = None
    category: str = ""
    controls: object = None
    fixture_metadata: object = None


CASES = {
    **CLASS_CASES,
    **FLUX_CASES,
    "transit_search": "Box Least Squares likelihood search on a gapped light curve",
    "transit_search_snr": "Box Least Squares signal-to-noise search on a gapped light curve",
    "cosmology_distance": "FlatwCDM survey redshifts to comoving distance",
    "cosmology_catalog": "Distance, luminosity, angular scale and volume catalog",
    "cosmology_planck_distance": "Planck18 survey comoving distances with massive neutrinos",
    "cosmology_planck_lookback": "Planck18 survey lookback times",
    "cosmology_planck_age": "Planck18 cosmic ages",
    "cosmology_original_column_distance": "Original Planck18 distance on a shared ordinary Column",
    "cosmology_original_age_distance": (
        "Original Planck18 ndarray age and distance with full scope cost"
    ),
    "cosmology_lambda": "Analytic radiation-free LambdaCDM control",
    "cosmology_highz": "Redshifts above native domain (fallback control)",
    "image_psf": "Broad Gaussian PSF smoothing of a noisy sky image",
    "image_psf_broad": "Broad 257-pixel Gaussian smoothing (expensive baseline)",
    "image_masked": "Sparse NaN and bad-pixel interpolation",
    "image_dense_mask": "Dense missing-data patch (reference warning control)",
    "image_wavelet": "Signed Ricker wavelet filtering of a noisy source image",
    "image_dog": "Signed difference-of-Gaussians background filtering",
    "imaging_pipeline": "FITS read, bad-pixel smoothing, clipped background, checksum write",
    "robust_mad": "Robust scatter estimate for a photometric light curve",
    "sigma_clip": "Mean/std iterative cosmic-ray rejection",
    "sigma_clip_median": "Default median-centered cosmic-ray rejection",
    "sigma_clipped_stats": "Default clipped background mean, median, std",
    "mad_axis": "Per-source robust scatter across 64 observing epochs",
    "biweight_location": "Robust location of a contaminated photometric light curve",
    "biweight_midvariance": "Biweight variance of a contaminated photometric light curve",
    "biweight_scale": "Biweight scale of a contaminated photometric light curve",
    "bayesian_events": "Adaptive Bayesian Blocks segmentation of photon arrival times",
    "histogram_uniform": "Unweighted photometric-flux histogram with 128 uniform bins",
    "histogram_blocks": "Photon histogram with adaptive Bayesian Blocks edges",
    "histogram_blocks_edges": "Adaptive photon histogram edge calculation",
    "histogram_scott": "Scott histogram rule (reference control)",
    "grouped_median": "Per-source median flux and uncertainty in a grouped epoch catalog",
    "grouped_std": "Per-source scatter in a grouped epoch catalog",
    "grouped_var": "Per-source variance in a grouped epoch catalog",
    "grouped_min": "Per-source minimum flux in a grouped epoch catalog",
    "grouped_max": "Per-source maximum flux in a grouped epoch catalog",
    "grouped_mean": "Per-source mean (already vectorized reference control)",
    "grouped_masked": "Masked per-source median flux and ordinary median uncertainty",
    "grouped_masked_mean": "Mean flux excluding masked visits and mean uncertainty",
    "grouped_nanmedian": "Median per source with missing visits stored as NaN",
    "grouped_nanmean": "Mean per source with missing visits stored as NaN",
    "epoch_catalog_masked": "Group epoch photometry and compute masked median catalog",
    "epoch_catalog": "Group epoch photometry and derive median fluxes and scatter catalog",
    "epoch_catalog_wide": "Grouped photometry pipeline using positive 63-bit source IDs",
    "epoch_catalog_string": "Grouped photometry pipeline with string IDs (reference grouping)",
    "epoch_catalog_multikey": "Photometry catalog grouped by int64 source and uint8 band",
    "epoch_catalog_multikey_wide": "Photometry catalog grouped by full-width source ID and band",
    "ztf_group": "Observed ZTF instrumental object/filter grouping with original float32 payloads",
    "ztf_unique": "Observed ZTF first measurement per instrumental object/filter",
    "ztf_catalog": "Observed ZTF median/scatter catalog with original float32 photometry",
    "ztf_catalog_masked": "Observed ZTF quality-masked median magnitude and uncertainty",
    "ztf_catalog_io": "Warm local Parquet read, quality selection and float32 ZTF summary catalog",
    "coordinates": "ICRS direction catalog transformed to Galactic coordinates",
    "coordinates_separation": "Catalog separations from a reference sky position",
    "coordinates_position_angle": "Catalog position angles from a reference sky position",
    "units": "Spectral wavelength-to-frequency equivalency (fallback)",
    "time": "Survey MJD UTC timestamps to TAI (fallback)",
    "time_iso": "Cold construction and ISO formatting of survey UTC timestamps",
    "time_isot": "Cold construction and ISOT formatting of survey UTC timestamps",
    "time_yday": "Cold construction and year/day-of-year formatting of survey timestamps",
    "time_datetime64": "Cold construction and datetime64 conversion of survey timestamps",
    "time_datetime64_day": "Cold survey timestamp conversion to datetime64 day counts",
    "time_datetime64_minute": "Cold survey timestamp conversion to datetime64 minute counts",
    "table": "Select and sort a flux-limited source catalog (fallback)",
    "table_group": "Stable grouping of repeated int64 source IDs in an epoch catalog",
    "table_unique": "First detection per int64 source ID in an epoch catalog",
    "table_join": "Outer cross-release join of unique int64 source IDs",
    "table_group_wide": "Grouping of synthetic full-width positive int64 source IDs",
    "table_unique_wide": "First detection per synthetic full-width positive int64 source ID",
    "table_join_wide": "Outer synthetic catalog join of unique full-width positive int64 IDs",
    "table_group_multi": "Stable grouping by source ID and observing-band integer keys",
    "table_unique_multi": "First detection per source and observing-band integer tuple",
    "table_group_u64": "Stable grouping of full-range unsigned 64-bit source IDs",
    "table_unique_u64": "First detection per full-range unsigned 64-bit source ID",
    "survey_catalog": "TAN astrometry, UTC strings, unit-aware catalog and calibration join",
    "fits_io": "Read a FITS image with checksum verification (fallback)",
    "wcs": "Detector pixels to celestial TAN coordinates",
    "wcs_inverse": "Celestial TAN coordinates to detector pixels",
}

CASES.update(JOIN_CASES)
CASES.update(LINEAR_JOIN_CASES)
CASES.update(INVERSE_CASES)


def _wide_source_ids(indices):
    """Invertibly scramble compact IDs across positive signed-int64 magnitudes.

    This is synthetic width/distribution stress, not Gaia observations or a
    model of Gaia's HEALPix-correlated identifier encoding. An odd multiplier
    gives a permutation modulo 2**63; unsigned wrap modulo 2**64 followed by a
    low-63-bit mask gives exactly the same residues. No float conversion occurs.

    The only preimage of zero is 3 * 2**61, outside the accepted [0, 2**61)
    compact-index domain. Thus accepted indices yield strictly positive IDs,
    and duplicate/overlap relationships are preserved exactly. The normal
    benchmark row limit (np.intp.max // 8) plus the join offset fits this domain.
    """
    indices = np.asarray(indices, dtype=np.int64)
    if np.any(indices < 0) or np.any(indices >= (1 << 61)):
        raise ValueError("wide source indices must be in [0, 2**61)")
    unsigned = indices.astype(np.uint64)
    mixed = unsigned * np.uint64(6364136223846793005) + np.uint64(1 << 61)
    return (mixed & np.uint64((1 << 63) - 1)).astype(np.int64)


class _NumpyRegularReduction:
    """Existing NumPy axis reduction exposed through Astropy's reduceat hook.

    This algorithm control applies only to regular synthetic cadence, with an
    optional short final group. It is not an accelerator installed in Astropy.
    """

    def __init__(self, function, width):
        self.function = function
        self.width = width

    def __call__(self, values):
        return self.function(values)

    def reduceat(self, values, starts):
        values = np.asarray(values)
        expected = np.arange(0, values.size, self.width)
        if not np.array_equal(starts, expected):
            raise ValueError("regular-cadence control requires equally spaced groups")
        complete = values.size // self.width
        result = self.function(
            values[: complete * self.width].reshape(complete, self.width), axis=1
        )
        if values.size % self.width:
            result = np.concatenate(
                (result, np.atleast_1d(self.function(values[complete * self.width :])))
            )
        return result


class _NumpyPaddedReduction:
    """Finite ragged fixture control, using bounded NaN padding and NumPy axes."""

    def __init__(self, function):
        self.function = function

    def __call__(self, values):
        return self.function(values)

    def reduceat(self, values, starts):
        values, starts = np.asarray(values), np.asarray(starts)
        if (
            values.ndim != 1
            or values.dtype.kind != "f"
            or values.dtype.itemsize != 8
            or not np.isfinite(values).all()
            or starts.ndim != 1
            or starts.dtype.kind not in "iu"
            or not len(starts)
            or np.any(starts >= len(values))
        ):
            raise ValueError("padded control requires finite float64 values and integer starts")
        starts = starts.astype(np.intp, copy=False)
        lengths = np.diff(np.r_[starts, len(values)])
        if not len(lengths) or np.any(lengths <= 0) or starts[0] != 0:
            raise ValueError("padded control requires a nonempty complete partition")
        width = int(lengths.max())
        if len(lengths) * width > 4 * len(values):
            raise ValueError("padded control exceeds four times the input elements")
        columns = np.arange(width)
        valid = columns < lengths[:, None]
        positions = starts[:, None] + columns
        padded = np.full(valid.shape, np.nan)
        padded[valid] = values[positions[valid]]
        return self.function(padded, axis=1)


class _NumpyExactLengthReduction:
    """Vectorized finite ragged control, batching groups of the same exact length.

    No NaN padding or dtype promotion changes the per-group reduction tree.
    It is a named algorithm alternative, not a hook installed in Astropy.
    """

    def __init__(self, function):
        if function is not np.median and function is not np.std:
            raise ValueError("exact-length control supports ordinary median/std only")
        self.function = function

    def __call__(self, values):
        return self.function(values)

    def reduceat(self, values, starts):
        values, starts = np.asarray(values), np.asarray(starts)
        if (
            values.ndim != 1
            or values.dtype.kind != "f"
            or values.dtype.itemsize not in (4, 8)
            or not np.isfinite(values).all()
            or starts.ndim != 1
            or starts.dtype.kind not in "iu"
            or not len(starts)
            or starts[0] != 0
            or np.any(starts >= len(values))
        ):
            raise ValueError("exact-length control requires finite floats and integer starts")
        starts = starts.astype(np.intp, copy=False)
        lengths = np.diff(np.r_[starts, len(values)])
        if np.any(lengths <= 0) or lengths.max() > 4096:
            raise ValueError("exact-length control requires complete groups of 1..4096 rows")
        default_errors = {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}
        bound = 2**50 if values.dtype.itemsize == 4 else 1e100
        if np.geterr() != default_errors or np.max(np.abs(values)) > bound:
            # Batching can coalesce one warning/error callback per group into
            # one per matrix. Preserve the original scalar call order when
            # warning-free bounded arithmetic is not established.
            return np.asarray(
                [
                    self.function(values[start : start + size])
                    for start, size in zip(starts, lengths)
                ],
                dtype=values.dtype.newbyteorder("="),
            )
        order = np.argsort(lengths, kind="stable")
        sorted_lengths = lengths[order]
        cuts = np.flatnonzero(np.r_[True, sorted_lengths[1:] != sorted_lengths[:-1], True])
        output = np.empty(len(starts), dtype=values.dtype.newbyteorder("="))
        for first, stop in zip(cuts[:-1], cuts[1:]):
            groups = order[first:stop]
            width = int(sorted_lengths[first])
            positions = starts[groups, None] + np.arange(width)
            output[groups] = self.function(values[positions], axis=1)
        return output


def _numpy_masked_catalog(grouped):
    """Independent compact-then-batch control for the finite median fixtures."""
    starts = grouped.groups.indices[:-1]
    reducer = _NumpyExactLengthReduction(np.median)
    output = []
    for name, column in grouped.columns.items():
        if name in grouped.groups.key_colnames:
            output.append(column.take(starts))
            continue
        values = np.asarray(column)
        if np.ma.isMaskedArray(column):
            good = ~column.mask
            counts = np.add.reduceat(good, starts, dtype=np.intp)
            if not counts.all():
                raise ValueError("masked control needs a valid visit per group")
            offsets = np.cumsum(counts) - counts
            result = reducer.reduceat(values[good], offsets)
        else:
            result = reducer.reduceat(values, starts)
        out = type(column)(result)
        for attr in ("name", "unit", "format", "description", "meta"):
            setattr(out.info, attr, getattr(column.info, attr))
        output.append(out)
    return type(grouped)(output, meta=grouped.meta)


def _ztf_table(path, row_groups, table_class, batch_objects=65536, *, masked=False):
    """Materialize the selected observation view, preserving float32 values.

    All raw data remain in the read-only original file and bounded reader
    batches. This recipe selects the explicitly recorded proposed quality rule.
    """
    from .ztf import iter_ztf_batches, ztf_layout

    layout = ztf_layout(path, row_groups=row_groups)
    names = ("objectid", "filterid", "mag", "magerr")
    chunks = {name: [] for name in names}
    invalid = []
    representatives, run_lengths = [], []
    raw_count = 0
    for batch in iter_ztf_batches(path, row_groups=row_groups, batch_objects=batch_objects):
        data = batch.arrays
        raw_count += len(data["valid"])
        selected = data["valid"]
        if masked:
            # Batches contain whole published object rows. Preserve every
            # visit of rows with at least one usable measurement.
            first = np.flatnonzero(data["point_row"] == 1)
            keep = np.logical_or.reduceat(selected, first)
            selected = np.repeat(keep, np.diff(np.r_[first, len(selected)]))
            invalid.append(~data["valid"][selected])
        if not selected.any():
            continue
        values = {name: data[name][selected] for name in names}
        for name, array in values.items():
            chunks[name].append(array)
        ids, bands = values["objectid"], values["filterid"]
        starts = np.flatnonzero(np.r_[True, (ids[1:] != ids[:-1]) | (bands[1:] != bands[:-1])])
        reps = np.empty(len(starts), dtype=[("objectid", "i8"), ("filterid", "i1")])
        reps["objectid"], reps["filterid"] = ids[starts], bands[starts]
        representatives.append(reps)
        run_lengths.append(np.diff(np.r_[starts, len(ids)]))
    if raw_count != layout["raw_observations"]:
        raise ValueError("ZTF decoded observation count differs from metadata")
    if not representatives:
        raise ValueError("no ZTF observations satisfy the proposed quality predicate")
    columns = {name: np.concatenate(parts) for name, parts in chunks.items()}
    reps, lengths = np.concatenate(representatives), np.concatenate(run_lengths)
    unique, inverse = np.unique(reps, return_inverse=True)
    sizes = np.zeros(len(unique), dtype=np.intp)
    np.add.at(sizes, inverse, lengths)  # Exact integer counts, never float weights.
    meta = {
        "input": "observed ZTF DR24 light curves",
        "layout": layout,
        "quality_predicate": layout["valid_predicate"],
        "quality_policy_status": "proposed selection; not an official survey policy",
        "raw_observations": raw_count,
        "batch_objects": batch_objects,
        "selected_observations": len(columns["objectid"]),
        "instrumental_object_filter_groups": len(unique),
        "identity": "instrumental object per filter/field/quadrant; no cross-filter star ID",
        "recipe": "selected original measurements; no deduplication, repetition or promotion",
    }
    if masked:
        from astropy.table import MaskedColumn

        mask = np.concatenate(invalid)
        meta.update(
            recipe="All visits of object rows with >=1 valid visit, mask failed measurements",
            masked_observations=int(mask.sum()),
            usable_observations=int((~mask).sum()),
        )
        for name in ("mag", "magerr"):
            columns[name] = MaskedColumn(columns[name], mask=mask.copy(), copy=False)
    table = table_class(columns, copy=False, meta=meta)
    for name in ("mag", "magerr"):
        table[name].unit = "mag"
        table[name].description = "Recorded ZTF float32 photometry"
    description = (
        f"observed ZTF; {len(table)} proposed-quality measurements from {raw_count} raw; "
        f"{len(unique)} instrumental object/filter groups; "
        f"visits/group={sizes.min()}..{sizes.max()}; "
        f"original float32; whole row groups={layout['row_groups']}; "
        f"batch_objects={batch_objects}; no generated observations"
    )
    if masked:
        description = description.replace("proposed-quality", "retained")
        description += f"; {meta['masked_observations']} masked visits; {meta['recipe']}"
    return table, description, int(sizes.max())


def _numpy_group_by(table, keys):
    """Independent lexsort control with reference container/group construction."""
    from astropy.table.groups import TableGroups

    names = [keys] if type(keys) is str else list(keys)
    columns = [np.asarray(table[name]) for name in names]
    # NumPy lexsort distinguishes noncanonical true-byte values. Astropy's
    # structured stable sort groups all nonzero booleans as the same truth value.
    # Canonicalize sort views only; output columns retain their original bytes.
    columns = [
        np.not_equal(values, False) if values.dtype.kind == "b" else values for values in columns
    ]
    order = np.lexsort(tuple(reversed(columns)))
    if len(table):
        change = np.zeros(len(table) - 1, dtype=bool)
        for values in columns:
            sorted_values = values[order]
            change |= sorted_values[1:] != sorted_values[:-1]
        boundaries = np.flatnonzero(np.r_[True, change, True])
    else:
        boundaries = np.array([], dtype=np.intp)
    with table.index_mode("discard_on_copy"):
        table_keys = table.__class__([table[name] for name in names], copy=False)[order]
        out = table.__class__(table[order])
        out_keys = table_keys[boundaries[:-1]] if len(table) else table_keys
        out_keys.meta["grouped_by_table_cols"] = True
        out._groups = TableGroups(out, indices=boundaries, keys=out_keys)
    return out


def catalog_layout(path):
    """Inspect rows and on-disk bytes without allocating the catalog data.

    A catalog redshift is one numeric value per row. Reject vector/string or
    variable-length columns so header-based resource estimates remain honest.
    """
    from astropy.io import fits

    with fits.open(path, memmap=True, lazy_load_hdus=True) as hdus:
        table = hdus[1]
        column = table.columns["z"]
        if (
            column.format.repeat != 1
            or column.format.format not in "BIJKED"
            or column.dim is not None
        ):
            raise ValueError("catalog 'z' must be a scalar numeric column")
        return table.header["NAXIS2"], table.header["NAXIS1"] * table.header["NAXIS2"]


def _observed_photometry_table(path, band, table_class):
    from .photometry import load_photometry_archive

    observed = load_photometry_archive(path)
    data = observed.arrays
    selected = data["valid"].copy()
    if band == "g":
        selected &= data["band"] == 1
    elif band != "all":
        raise ValueError("photometry band must be g or all")
    if not selected.any():
        raise ValueError("no valid observed photometry remains for the requested band")
    columns = {"source_id": data["source_id"][selected]}
    keys = "source_id"
    if band == "all":
        columns["band"] = data["band"][selected]
        keys = ["source_id", "band"]
        partition = np.empty(selected.sum(), dtype=[("source", "i8"), ("band", "u1")])
        partition["source"], partition["band"] = columns["source_id"], columns["band"]
    else:
        partition = columns["source_id"]
    sizes = np.unique(partition, return_counts=True)[1]
    columns["magnitude"] = data["magnitude"][selected]
    columns["magnitude_error"] = data["magnitude_error"][selected]
    table = table_class(
        columns,
        meta={
            "observational_provenance": observed.metadata,
            "selected_band": band,
            "selection": "valid flag; all selected records; no deduplication",
        },
    )
    for name in ("magnitude", "magnitude_error"):
        table[name].unit = "mag"
        table[name].description = "Observed per-band SDSS photometry"
    description = (
        f"observed Sesar 2010 archive; band={band}; {len(table)} measurements; "
        f"{np.unique(columns['source_id']).size} sources; {sizes.size} source/band groups; "
        f"actual visits/group={sizes.min()}..{sizes.max()}; no generated observations"
    )
    return table, keys, description


def build(
    name,
    tier,
    seed=20261206,
    image_fits=None,
    catalog_fits=None,
    rows=None,
    image_side=None,
    kernel_width=None,
    epochs_per_source=None,
    group_distribution="balanced",
    photometry_archive=None,
    photometry_band="g",
    ztf_parquet=None,
    ztf_row_groups=None,
    ztf_batch_objects=65536,
    kepler_dir=None,
    sdss_dr7=None,
    photutils_guide=None,
    ccdproc_guide=None,
    specutils_guide=None,
    sdss_spectrum=None,
    solar_atlas=None,
):
    import astropy as a
    import astropy.coordinates
    import astropy.cosmology
    import astropy.io.fits
    import astropy.stats
    import astropy.table
    import astropy.time
    import astropy.units
    import astropy.wcs

    import rastropy as r
    import rastropy.convolution
    import rastropy.cosmology
    import rastropy.stats

    n, side, width = TIERS[tier]
    n, side = n if rows is None else rows, side if image_side is None else image_side
    width = width if kernel_width is None else kernel_width
    rtol, atol = 2e-11, 2e-8
    rng = np.random.default_rng(seed)
    resources = None
    controls = None
    description = None
    fixture_metadata = None
    if photutils_guide is not None and name != GUIDE:
        raise ValueError("the guide is specific to photutils_aperture")
    if ccdproc_guide is not None and name != CCD_GUIDE:
        raise ValueError("the guide is specific to ccdproc_reduction")
    if (specutils_guide is not None or sdss_spectrum is not None) and name != SPEC_GUIDE:
        raise ValueError("the guide and SDSS spectrum are specific to specutils_quickstart")
    if solar_atlas is not None and (name not in SPECTRA or name == SPEC_GUIDE):
        raise ValueError("the IAG atlas is specific to the solar cases")
    if name in SPECTRA:
        if any(
            v is not None
            for v in (
                image_fits,
                catalog_fits,
                rows,
                image_side,
                kernel_width,
                epochs_per_source,
                photometry_archive,
                ztf_parquet,
                ztf_row_groups,
                kepler_dir,
                sdss_dr7,
            )
        ):
            raise ValueError("spectroscopy workloads have fixed shapes and sources")
        return build_spectroscopy(name, tier, specutils_guide, sdss_spectrum, solar_atlas)
    if name in CCD_CASES:
        if any(
            v is not None
            for v in (
                catalog_fits,
                rows,
                image_side,
                kernel_width,
                epochs_per_source,
                photometry_archive,
                ztf_parquet,
                ztf_row_groups,
                kepler_dir,
                sdss_dr7,
            )
        ):
            raise ValueError("CCDProc workloads use fixed shapes and sources")
        return build_ccd(name, tier, ccdproc_guide, image_fits)
    if name in GAUSSIANS:
        if any(
            v is not None
            for v in (
                image_fits,
                catalog_fits,
                rows,
                image_side,
                kernel_width,
                epochs_per_source,
                photometry_archive,
                ztf_parquet,
                ztf_row_groups,
                kepler_dir,
            )
        ):
            raise ValueError("Gaussian workloads use fixed shapes")
        return build_gaussian(name, tier, seed, sdss_dr7, photutils_guide)
    if name in BLOCK_CASES:
        if any(
            v is not None
            for v in (
                catalog_fits,
                rows,
                kernel_width,
                epochs_per_source,
                photometry_archive,
                ztf_parquet,
                ztf_row_groups,
                kepler_dir,
                sdss_dr7,
            )
        ) or (image_fits is not None and image_side is not None):
            raise ValueError("block cases use either image_fits or a simulated image side")
        return build_blocks(name, tier, seed, side, image_fits)
    if (
        name in READ_CASES
        or name in QUANTITY_CASES
        or name in TEXT_CASES
        or name in BATCH_CASES
        or name in MATCH_CASES
        or name == TIME_INPUT
        or name == MODEL_GRID
        or name in SYSTEM_CASES
    ):
        if any(
            v is not None
            for v in (
                rows,
                image_side,
                kernel_width,
                epochs_per_source,
                image_fits,
                catalog_fits,
                kepler_dir,
                photometry_archive,
                ztf_parquet,
                ztf_row_groups,
            )
        ):
            if name in SYSTEM_CASES:
                raise ValueError("unit system cases use fixed shapes")
            if name == MODEL_GRID:
                raise ValueError("cosmology proposals use fixed, generated shapes")
            if name == TIME_INPUT:
                raise ValueError("timestamp input uses fixed, generated shapes")
            if name in BATCH_CASES:
                raise ValueError("coordinate batches use predefined shapes and SDSS inputs")
            if name in MATCH_CASES:
                raise ValueError("nearest matches use fixed shapes and separate SDSS inputs")
            if name in TEXT_CASES:
                raise ValueError("sky names use fixed shapes and separate SDSS inputs")
            if name in QUANTITY_CASES:
                raise ValueError("Quantity cases use predefined shapes and separate SDSS inputs")
            raise ValueError("fixed-width cases use predefined shapes and separate SDSS inputs")
        if name in SYSTEM_CASES:
            return build_system(name, tier, seed, sdss_dr7)
        if name == MODEL_GRID:
            if sdss_dr7 is not None:
                raise ValueError("cosmology proposals use generated parameters")
            return build_model_grid(tier, seed)
        if name == TIME_INPUT:
            if sdss_dr7 is not None:
                raise ValueError("datetime64 inputs use generated timestamps")
            return build_time_input(tier, seed)
        if name in BATCH_CASES:
            return build_batch(name, tier, seed, sdss_dr7)
        if name in MATCH_CASES:
            return build_match(name, tier, seed, sdss_dr7)
        if name in TEXT_CASES:
            return build_text(name, tier, seed, sdss_dr7)
        if name in QUANTITY_CASES:
            return build_quantities(name, tier, seed, sdss_dr7)
        return build_read(name, tier, seed, sdss_dr7)
    if name in SEARCH_CASES:
        if any(
            v is not None
            for v in (rows, image_fits, catalog_fits, kepler_dir, photometry_archive, ztf_parquet)
        ):
            raise ValueError("sky searches use fixed shapes and separate SDSS inputs")
        return build_search(name, tier, seed, sdss_dr7)
    if name in KEPLER_CASES:
        if rows is not None or image_fits is not None or catalog_fits is not None:
            raise ValueError("Kepler outlier cases use only the complete 17 products")
        return kepler_case(name, kepler_dir)
    if name in FLUX_CASES:
        return flux_case(name, n, rng)
    if name in CLASS_CASES or name in PHOTO_CASES:
        return clipping_workload(name, n, rng, image_fits)
    if name in ("transit_search", "transit_search_snr"):
        from astropy.timeseries import BoxLeastSquares

        n, trials = TRANSIT_GRIDS[tier]
        if rows is not None:
            n = rows
        # Include missing cadences, variable noise and a known periodic dip.
        time = np.cumsum(rng.choice([1.0, 2.0, 16.0], n, p=[0.97, 0.029, 0.001]))
        time *= 1470.0 / time[-1]
        uncertainty = rng.uniform(0.0008, 0.0012, n)
        flux = rng.normal(1.0, uncertainty)
        periods = np.linspace(1.0, 300.0, trials)
        injected = periods[max(0, trials // 20)]
        flux[time % injected < 0.15] -= 0.005
        durations = np.array([0.05, 0.10, 0.15, 0.20, 0.25, 0.33])
        power = BoxLeastSquares(time, flux, uncertainty).power
        objective = "snr" if name == "transit_search_snr" else "likelihood"

        def reference_search():
            # The artifact writer accepts plain mappings. Preserve every result
            # field and array in order. Public class identity is checked in QA.
            return dict(power(periods, durations, objective=objective))

        def scoped_search():
            with r.accelerate_transit_search(workers=1) as scope:
                result = reference_search()
            if (
                not scope.restored
                or scope.accepted != 1
                or scope.declined
                or scope.last_workers != 1
            ):
                raise RuntimeError("expected one single-worker native transit search")
            return result

        return Workload(
            name,
            reference_search,
            scoped_search,
            n,
            rtol=0,
            atol=0,
            description=CASES[name],
            category="timeseries",
            fixture_metadata={
                "rows": n,
                "trial_periods": trials,
                "objective": objective,
                "workers": 1,
                "durations_days": durations.tolist(),
                "sample_period_pairs": n * trials,
                "injected_period_days": float(injected),
                "observations": False,
                "project_votes": 0,
                "scope_constructor_entry_call_exit_inside_candidate_clock": True,
            },
        )
    if name in INVERSE_CASES:
        from .cosmology_inverse import build_inverse_workload

        external_inputs = (image_fits, photometry_archive, ztf_parquet)
        if any(value is not None for value in external_inputs):
            raise ValueError("inverse workloads accept generated derived targets or catalog FITS")
        return build_inverse_workload(name, n, seed, catalog_fits=catalog_fits)
    if name in LINEAR_JOIN_CASES:
        from .linear_join_workloads import build_linear_join_workload

        if ztf_parquet is not None and photometry_archive is not None:
            raise ValueError("ZTF and Sesar photometry inputs are mutually exclusive")
        return build_linear_join_workload(
            name, n, seed, ztf_parquet, ztf_row_groups, ztf_batch_objects
        )
    if name in JOIN_CASES:
        from .join_workloads import build_join_workload

        if ztf_parquet is not None and photometry_archive is not None:
            raise ValueError("ZTF and Sesar photometry inputs are mutually exclusive")
        if name.startswith("ztf_") and ztf_batch_objects != 65536:
            raise ValueError("ztf-batch-objects does not apply to scalar-only ZTF object joins")
        return build_join_workload(name, n, seed, ztf_parquet, ztf_row_groups)
    if name.startswith("ztf_"):
        if ztf_parquet is None:
            raise ValueError("observed ZTF cases require --ztf-parquet")
        if photometry_archive is not None:
            raise ValueError("ZTF and Sesar photometry inputs are mutually exclusive")
        masked_catalog = name == "ztf_catalog_masked"
        table, description, maximum_group = _ztf_table(
            ztf_parquet,
            ztf_row_groups,
            r.table.Table,
            ztf_batch_objects,
            **({"masked": True} if masked_catalog else {}),
        )
        elements = len(table)
        keys = ["objectid", "filterid"]
        io_case = name == "ztf_catalog_io"

        def ztf_call(backend, optimized=False):
            with r.use_backend(backend):
                current = (
                    _ztf_table(ztf_parquet, ztf_row_groups, r.table.Table, ztf_batch_objects)[0]
                    if io_case
                    else table
                )
                if name == "ztf_unique" and not optimized:
                    return r.table.unique(current, keys=keys)
                grouped = _numpy_group_by(current, keys) if optimized else current.group_by(keys)
                if name == "ztf_group":
                    return {
                        "table": grouped,
                        "indices": grouped.groups.indices,
                        "keys": grouped.groups.keys,
                    }
                if name == "ztf_unique":
                    return grouped[grouped.groups.indices[:-1]]
                if masked_catalog:
                    if optimized:
                        return _numpy_masked_catalog(grouped)
                    return grouped.groups.aggregate(np.ma.median)
                median = _NumpyExactLengthReduction(np.median) if optimized else np.median
                std = _NumpyExactLengthReduction(np.std) if optimized else np.std
                medians = grouped.groups.aggregate(median)
                scatter = grouped.groups.aggregate(std)
                medians["mag_scatter"] = scatter["mag"]
                return medians

        calls = lambda: ztf_call("astropy"), lambda: ztf_call("auto")
        if name in {"ztf_group", "ztf_unique"} or maximum_group <= 4096:
            label = (
                "numpy_lexsort"
                if name in {"ztf_group", "ztf_unique"}
                else "numpy_lexsort_exact_length_pipeline"
            )
            if masked_catalog:
                label = "numpy_lexsort_compact_exact_length"
            controls = {label: lambda: ztf_call("astropy", optimized=True)}
        if io_case:
            # Drop the setup table: each timed backend/control constructs its
            # own fresh input from the same local file, with warmed OS cache.
            table = None
            description += "; includes warm file read, validation, selection and input table"
        rtol, atol = 0.0, 0.0
    elif name.startswith("cosmology"):
        if catalog_fits:
            catalog_layout(catalog_fits)
            with a.io.fits.open(catalog_fits, memmap=False) as hdus:
                z = np.array(hdus[1].data["z"], dtype=np.float64).reshape(-1)
            if not np.all(np.isfinite(z)):
                raise ValueError("catalog z must be finite; preprocess missing values explicitly")
        else:
            z = rng.uniform(4.1, 6, n) if name == "cosmology_highz" else rng.uniform(0.001, 3.5, n)
        ref = a.cosmology.FlatwCDM(H0=70, Om0=0.3, w0=-0.9)
        fast = r.cosmology.FlatwCDM(H0=70, Om0=0.3, w0=-0.9)
        if name in {"cosmology_original_column_distance", "cosmology_original_age_distance"}:
            # These methods are bound to genuine Original objects before entry.
            # Both roles consume the same resident fixture. FITS rows are never
            # truncated to --rows; the existing full-file reader above owns setup.
            model = a.cosmology.Planck18
            column_case = name.endswith("column_distance")
            inputs = a.table.Table({"Z": z})["Z"] if column_case else z
            methods = (
                (model.comoving_distance,) if column_case else (model.age, model.comoving_distance)
            )

            def original_calls():
                if column_case:
                    return methods[0](inputs)
                return {"age": methods[0](inputs), "comoving": methods[1](inputs)}

            def scoped_original_calls():
                with r.accelerate_cosmology():
                    return original_calls()

            calls = (original_calls, scoped_original_calls)
            fixture_metadata = {
                "rows": int(z.size),
                "input_kind": "supplied-FITS-redshifts" if catalog_fits else "generated-redshifts",
                "observations": None if catalog_fits else False,
                "observational_provenance_verified": False,
                "all_FITS_rows_retained": bool(catalog_fits),
                "source_FITS": str(Path(catalog_fits).resolve()) if catalog_fits else None,
                "input_carrier": "constructed-ordinary-Column" if column_case else "ndarray",
                "same_prebound_original_public_methods": True,
                "reference_model": "astropy.cosmology.Planck18",
                "candidate_model": "astropy.cosmology.Planck18",
                "scope_constructor_entry_call_exit_inside_candidate_clock": True,
                "input_preparation_and_IO_inside_clock": False,
                "complete_public_project_replay": False,
                "project_votes": 0,
                "named_algorithm_control": "separate development209 frozen NumPy49 matrix",
            }
        elif name.startswith("cosmology_planck"):
            ref, fast = a.cosmology.Planck18, r.cosmology.Planck18
            method = {
                "cosmology_planck_distance": "comoving_distance",
                "cosmology_planck_lookback": "lookback_time",
                "cosmology_planck_age": "age",
            }[name]
            calls = (lambda: getattr(ref, method)(z), lambda: getattr(fast, method)(z))
        elif name == "cosmology_lambda":
            ref = a.cosmology.FlatLambdaCDM(70, 0.3)
            fast = r.cosmology.FlatLambdaCDM(70, 0.3)
            calls = (lambda: ref.comoving_distance(z), lambda: fast.comoving_distance(z))
        elif name in {"cosmology_distance", "cosmology_highz"}:
            calls = (lambda: ref.comoving_distance(z), lambda: fast.comoving_distance(z))
        else:
            # End-to-end work includes table construction, units and four integrals.
            def catalog(cosmology):
                return a.table.QTable(
                    {
                        "z": z,
                        "comoving": cosmology.comoving_distance(z),
                        "luminosity": cosmology.luminosity_distance(z),
                        "angular": cosmology.angular_diameter_distance(z),
                        "volume": cosmology.comoving_volume(z),
                    }
                )

            calls = (lambda: catalog(ref), lambda: catalog(fast))
        elements = z.size
    elif name.startswith("image") or name == "imaging_pipeline":
        if name == "image_psf_broad" and kernel_width is None:
            width = 33 if tier == "smoke" else 257
        if image_fits:
            with a.io.fits.open(image_fits, memmap=False) as hdus:
                image = np.array(hdus[0].data, dtype=np.float64)
            if image.ndim != 2:
                raise ValueError("image FITS primary HDU must contain a 2D image")
        else:
            image = rng.normal(1000, 5, (side, side))
            # A compact source plus Gaussian detector noise and sky background.
            image[side // 2, side // 2] += 5000
        kernel = r.convolution.Gaussian2DKernel(width / 8, x_size=width, y_size=width)
        signed = name in {"image_wavelet", "image_dog"}
        if name == "image_wavelet":
            kernel = r.convolution.RickerWavelet2DKernel(width / 8, x_size=width, y_size=width)
        elif name == "image_dog":
            narrow = r.convolution.Gaussian2DKernel(width / 16, x_size=width, y_size=width)
            kernel = narrow.array - kernel.array
        if name in {"image_masked", "imaging_pipeline"}:
            image[::31, ::29] = np.nan
        elif name == "image_dense_mask":
            h, w = image.shape
            image[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4] = np.nan
        rtol, atol = 0.0, 64 * np.finfo(np.float64).eps * max(1, np.nanmax(np.abs(image)))
        if signed:
            coefficients = kernel.array if isinstance(kernel, r.convolution.Kernel) else kernel
            atol *= np.abs(coefficients).sum()
        calls = (
            lambda: a.convolution.convolve(
                image, kernel, boundary="fill", normalize_kernel=not signed
            ),
            lambda: r.convolution.convolve(
                image, kernel, boundary="fill", normalize_kernel=not signed
            ),
        )
        if signed:
            # FFT trimming returns a strided view. Reconstruct the same owned
            # C-order result as public convolve, including this copy in timing.
            controls = {
                "astropy_convolve_fft": lambda: np.array(
                    a.convolution.convolve_fft(
                        image, kernel, boundary="fill", normalize_kernel=False, nan_treatment="fill"
                    ),
                    order="C",
                    copy=True,
                )
            }
            description = (
                description or CASES[name]
            ) + "; Astropy FFT control includes owned C-order output reconstruction"
        if name == "imaging_pipeline":
            resources = TemporaryDirectory(prefix="rastropy-pipeline-")
            source = Path(resources.name) / "input.fits"
            a.io.fits.writeto(source, image, checksum=True)

            def pipeline(package, label):
                with package.io.fits.open(source, checksum=True, memmap=False) as hdus:
                    observed = hdus[0].data.copy()
                smoothed = package.convolution.convolve(observed, kernel, boundary="fill")
                mean, median, std = package.stats.sigma_clipped_stats(smoothed)
                dest = Path(resources.name) / f"{label}.fits"
                package.io.fits.writeto(dest, smoothed, checksum=True, overwrite=True)
                with package.io.fits.open(dest, checksum=True, memmap=False) as hdus:
                    assert hdus[0].verify_checksum() == 1
                    persisted = hdus[0].data.astype(np.float64, copy=True)
                return {"image": persisted, "background": (mean, median, std)}

            calls = (lambda: pipeline(a, "astropy"), lambda: pipeline(r, "rastropy"))
            # Composition includes a discontinuous clipping operation. Its
            # numerical contract is empirical on this fixture; masks are tested
            # exactly for identical inputs in the standalone clipping cases.
            rtol, atol = 2e-11, max(atol, 2e-9)
        elements = image.size
    elif (
        name.startswith("grouped_")
        or name.startswith("epoch_catalog")
        or name in {"table_group_multi", "table_unique_multi"}
    ):
        epochs = GROUP_EPOCHS[tier] if epochs_per_source is None else epochs_per_source
        keys, value_name = "source_id", "flux"
        masked = name in {"grouped_masked", "grouped_masked_mean", "epoch_catalog_masked"}
        missing = name in {"grouped_nanmean", "grouped_nanmedian"}
        if photometry_archive is not None:
            if name.endswith(("_wide", "_string")) or masked or missing:
                raise ValueError("observed photometry does not use generated IDs or masks")
            table, keys, description = _observed_photometry_table(
                photometry_archive, photometry_band, r.table.Table
            )
            n = len(table)
            value_name = "magnitude"
        else:
            if group_distribution == "balanced":
                source_ids = np.arange(n, dtype=np.int64) // epochs
            elif group_distribution == "geometric":
                # A bounded synthetic cadence distribution, not observed visit counts.
                lengths = []
                total = 0
                while total < n:
                    length = min(int(rng.geometric(1 / epochs)), 4096, n - total)
                    lengths.append(length)
                    total += length
                source_ids = np.repeat(np.arange(len(lengths), dtype=np.int64), lengths)
            else:
                raise ValueError("unknown group distribution")
            multikey = "multikey" in name or name in {"table_group_multi", "table_unique_multi"}
            if multikey:
                bands = (source_ids % 5).astype(np.uint8)
                source_ids //= 5
                keys = ["source_id", "band"]
            if name.endswith("_wide"):
                source_ids = _wide_source_ids(source_ids)
            elif name.endswith("_string"):
                source_ids = source_ids.astype(str)
            order = rng.permutation(n)
            table = r.table.Table(
                {
                    "source_id": source_ids[order],
                    "flux": rng.normal(100, 3, n),
                    "flux_error": rng.uniform(0.01, 0.1, n),
                },
                meta={"survey": "synthetic epoch photometry"},
            )
            if multikey:
                table["band"] = bands[order]
            if masked or missing:
                _, starts, visits = np.unique(source_ids, return_index=True, return_counts=True)
                mask = np.zeros(n, dtype=bool)
                mask[starts[visits > 1]] = True
                if masked:
                    table["flux"] = r.table.MaskedColumn(table["flux"], mask=mask[order])
                else:
                    table["flux"][mask[order]] = np.nan
            for column in ("flux", "flux_error"):
                table[column].unit = "Jy"
                table[column].description = "Per-visit photometry"
            partitions = np.rec.fromarrays([source_ids, bands]) if multikey else source_ids
            groups = np.unique(partitions, return_counts=True)[1]
            description = (
                f"{CASES[name]}; {np.unique(source_ids).size} sources, {n} visits; "
                f"{groups.size} source/band groups; "
                f"{group_distribution} cadence target={epochs}, "
                f"actual visits/source={groups.min()}..{groups.max()}; synthetic"
            )
            if masked or missing:
                description += f"; {mask.sum()} missing fluxes, first visit of nonsingletons"
        if name in {"table_group_multi", "table_unique_multi"}:

            def index_catalog(backend):
                with r.use_backend(backend):
                    if name == "table_unique_multi":
                        return r.table.unique(table, keys=keys)
                    grouped = table.group_by(keys)
                    return {
                        "table": grouped,
                        "indices": grouped.groups.indices,
                        "keys": grouped.groups.keys,
                    }

            def numpy_index_catalog():
                with r.use_backend("astropy"):
                    grouped = _numpy_group_by(table, keys)
                    if name == "table_unique_multi":
                        return grouped[grouped.groups.indices[:-1]]
                    return {
                        "table": grouped,
                        "indices": grouped.groups.indices,
                        "keys": grouped.groups.keys,
                    }

            calls = lambda: index_catalog("astropy"), lambda: index_catalog("auto")
            controls = {"numpy_lexsort": numpy_index_catalog}
            rtol, atol = 0.0, 0.0
        elif name.startswith("grouped_"):
            with r.use_backend("astropy"):
                grouped = a.table.Table.group_by(table, keys)
            if masked:
                function = np.ma.median if name == "grouped_masked" else np.ma.mean
            else:
                function = getattr(np, name.removeprefix("grouped_"))

            def reduce_grouped(backend):
                with r.use_backend(backend):
                    return grouped.groups.aggregate(function)

            calls = lambda: reduce_grouped("astropy"), lambda: reduce_grouped("auto")
            if name in {"grouped_min", "grouped_max"}:
                alternative = np.minimum if name == "grouped_min" else np.maximum

                def compiled_extrema():
                    with r.use_backend("astropy"):
                        return grouped.groups.aggregate(alternative)

                controls = {"astropy_ufunc_reduceat": compiled_extrema}
            elif (
                photometry_archive is None
                and group_distribution == "balanced"
                and name in {"grouped_median", "grouped_std", "grouped_var"}
            ):
                vectorized = _NumpyRegularReduction(function, epochs)

                def compiled_regular():
                    with r.use_backend("astropy"):
                        return grouped.groups.aggregate(vectorized)

                controls = {"numpy_regular_cadence_reduction": compiled_regular}
            if name == "grouped_masked" and groups.max() <= 4096:
                controls = {"numpy_compact_exact_length": lambda: _numpy_masked_catalog(grouped)}
            exact = masked or missing or name in {"grouped_median", "grouped_min", "grouped_max"}
            rtol, atol = (0.0, 0.0) if exact else (2e-12, 2e-12)
        elif name == "epoch_catalog_masked":

            def masked_pipeline(backend, optimized=False):
                with r.use_backend(backend):
                    if optimized:
                        return _numpy_masked_catalog(_numpy_group_by(table, keys))
                    return table.group_by(keys).groups.aggregate(np.ma.median)

            calls = lambda: masked_pipeline("astropy"), lambda: masked_pipeline("auto")
            if groups.max() <= 4096:
                controls = {
                    "numpy_lexsort_compact_exact_length": lambda: masked_pipeline("astropy", True)
                }
            rtol, atol = 0.0, 0.0
        else:

            def epoch_pipeline(backend):
                with r.use_backend(backend):
                    grouped = table.group_by(keys)
                    medians = grouped.groups.aggregate(np.median)
                    scatter = grouped.groups.aggregate(np.std)
                    medians[value_name + "_scatter"] = scatter[value_name]
                    return medians

            calls = lambda: epoch_pipeline("astropy"), lambda: epoch_pipeline("auto")
            if photometry_archive is not None:
                # Only eligibility is setup; controls rebuild grouping/padding
                # on every timed call. No grouped result is reused by a pipeline.
                preview = _numpy_group_by(table, keys)
                sizes = np.diff(preview.groups.indices)
                padded_ok = len(sizes) * sizes.max() <= 4 * n
                del preview
                if padded_ok:

                    def numpy_padded_pipeline():
                        with r.use_backend("astropy"):
                            grouped = _numpy_group_by(table, keys)
                            medians = grouped.groups.aggregate(_NumpyPaddedReduction(np.nanmedian))
                            scatter = grouped.groups.aggregate(_NumpyPaddedReduction(np.nanstd))
                            medians[value_name + "_scatter"] = scatter[value_name]
                            return medians

                    controls = {"numpy_lexsort_padded_pipeline": numpy_padded_pipeline}
            elif group_distribution == "balanced" and n % epochs == 0:
                median_control = _NumpyRegularReduction(np.median, epochs)
                scatter_control = _NumpyRegularReduction(np.std, epochs)

                def vectorized_pipeline():
                    with r.use_backend("astropy"):
                        grouped = _numpy_group_by(table, keys) if multikey else table.group_by(keys)
                        medians = grouped.groups.aggregate(median_control)
                        scatter = grouped.groups.aggregate(scatter_control)
                        medians[value_name + "_scatter"] = scatter[value_name]
                        return medians

                label = (
                    "numpy_lexsort_regular_pipeline"
                    if multikey
                    else "numpy_regular_cadence_pipeline"
                )
                controls = {label: vectorized_pipeline}
            rtol, atol = 2e-12, 2e-12
        elements = n
    elif name in {
        "robust_mad",
        "sigma_clip",
        "sigma_clip_median",
        "sigma_clipped_stats",
        "mad_axis",
        "biweight_location",
        "biweight_midvariance",
        "biweight_scale",
    }:
        values = rng.normal(100, 3, n)
        values[::97] += 50  # Saturation / cosmic-ray contamination.
        if name.startswith("biweight"):
            calls = (lambda: getattr(a.stats, name)(values), lambda: getattr(r.stats, name)(values))
            rtol, atol = 2e-12, 2e-12
        elif name == "robust_mad":
            rtol, atol = 0.0, 0.0
            calls = (lambda: a.stats.mad_std(values), lambda: r.stats.mad_std(values))
        elif name == "mad_axis":
            values = values[: n // 64 * 64].reshape(-1, 64)
            calls = (
                lambda: a.stats.mad_std(values, axis=1),
                lambda: r.stats.mad_std(values, axis=1),
            )
            rtol, atol = 0.0, 0.0
        elif name == "sigma_clipped_stats":
            calls = (
                lambda: a.stats.sigma_clipped_stats(values),
                lambda: r.stats.sigma_clipped_stats(values),
            )
            rtol, atol = 2e-12, 2e-12
        else:
            rtol, atol = 0.0, 0.0
            center = "mean" if name == "sigma_clip" else "median"
            calls = (
                lambda: a.stats.sigma_clip(values, cenfunc=center),
                lambda: r.stats.sigma_clip(values, cenfunc=center),
            )
        elements = values.size
    elif name in {"bayesian_events", "histogram_blocks", "histogram_blocks_edges"}:
        count = EVENT_ROWS[tier] if rows is None else rows
        # A nonhomogeneous photon stream with an elevated-rate middle interval.
        intervals = rng.exponential(1.0, count)
        intervals[count // 3 : 2 * count // 3] /= 4
        times = np.cumsum(intervals)
        if name == "bayesian_events":
            calls = (
                lambda: a.stats.bayesian_blocks(times, fitness="events"),
                lambda: r.stats.bayesian_blocks(times, fitness="events"),
            )
        else:
            function = "calculate_bin_edges" if name.endswith("_edges") else "histogram"
            calls = (
                lambda: getattr(a.stats, function)(times, bins="blocks"),
                lambda: getattr(r.stats, function)(times, bins="blocks"),
            )
        rtol, atol = 0.0, 0.0
        elements = count
    elif name in {"histogram_uniform", "histogram_scott"}:
        flux = rng.normal(100, 3, n)
        bins = 128 if name == "histogram_uniform" else "scott"
        if name == "histogram_uniform":
            controls = {"numpy_histogram_integer_bins": lambda: np.histogram(flux, bins=bins)}
        calls = (
            lambda: a.stats.histogram(flux, bins=bins),
            lambda: r.stats.histogram(flux, bins=bins),
        )
        rtol, atol = 0.0, 0.0
        elements = n
    elif name.startswith("coordinates"):
        lon, lat = rng.uniform(0, 360, n), rng.uniform(-89, 89, n)

        def convert(package):
            sky = package.coordinates.SkyCoord(lon, lat, unit="deg", frame="icrs")
            if name == "coordinates_separation":
                return sky.separation(package.coordinates.SkyCoord(180.12345, 12.345, unit="deg"))
            if name == "coordinates_position_angle":
                return sky.position_angle(
                    package.coordinates.SkyCoord(180.12345, 12.345, unit="deg")
                )
            gal = sky.galactic
            return np.stack([gal.l.deg, gal.b.deg])

        calls = (lambda: convert(a), lambda: convert(r))
        rtol, atol = 0.0, 1e-10 if name == "coordinates" else 2e-12
        elements = n
    elif name == "units":
        wave = rng.uniform(300, 1100, n)

        def convert(package):
            return (wave * package.units.nm).to(
                package.units.Hz, equivalencies=package.units.spectral()
            )

        calls = (lambda: convert(a), lambda: convert(r))
        elements = n
    elif name == "time" or name.startswith("time_"):
        mjd = rng.uniform(55000, 60000, n)

        def convert(package):
            time = package.time.Time(mjd, format="mjd", scale="utc")
            if name == "time":
                return time.tai.jd
            if name in {"time_datetime64_day", "time_datetime64_minute"}:
                subformat = "date" if name.endswith("_day") else "date_hm"
                return time.to_value("datetime64", subformat)
            return time.to_value(name.removeprefix("time_"))

        calls = (lambda: convert(a), lambda: convert(r))
        rtol, atol = 0.0, 0.0
        elements = n
    elif name == "table":
        flux = rng.lognormal(0, 2, n)
        ra = rng.uniform(0, 360, n)

        def select(package):
            # Shared local container class keeps exact result-class parity while
            # measuring the same inherited selection/sort implementation.
            table = r.table.Table({"ra": ra, "flux": flux})
            selected = table[table["flux"] > 3]
            selected.sort("ra")
            return selected

        calls = (lambda: select(a), lambda: select(r))
        elements = n
    elif name.startswith("table_"):
        wide = name.endswith("_wide")
        unsigned = name.endswith("_u64")
        table_case = name.removesuffix("_wide").removesuffix("_u64")
        ids = rng.permutation(n).astype(np.int64)
        if table_case != "table_join":
            ids //= 4
        if wide:
            ids = _wide_source_ids(ids)
        if unsigned:
            # Exact affine permutation modulo 2**64; varies all eight bytes.
            ids = ids.astype(np.uint64) * np.uint64(6364136223846793005) + np.uint64(1 << 63)
        left = r.table.Table(
            {"source_id": ids, "flux": rng.normal(100, 3, n)}, meta={"survey": "synthetic release"}
        )
        left["flux"].unit = "Jy"
        if table_case == "table_join":
            right_ids = rng.permutation(n).astype(np.int64) + n // 4
            if wide:
                right_ids = _wide_source_ids(right_ids)
            right = r.table.Table(
                {
                    "source_id": right_ids,
                    "epoch": rng.uniform(55000, 60000, n),
                }
            )
            calls = (
                lambda: a.table.join(left, right, keys="source_id", join_type="outer"),
                lambda: r.table.join(left, right, keys="source_id", join_type="outer"),
            )
        elif table_case == "table_group":

            def group(method):
                result = method(left, "source_id")
                return {
                    "table": result,
                    "indices": result.groups.indices,
                    "keys": result.groups.keys,
                }

            calls = (lambda: group(a.table.Table.group_by), lambda: group(r.table.Table.group_by))
        else:
            calls = (
                lambda: a.table.unique(left, keys="source_id"),
                lambda: r.table.unique(left, keys="source_id"),
            )
        if wide:
            # Describe actual constructed keys, including both sides of a join.
            first = np.uint64(ids[0]) if ids.size else np.uint64(0)
            arrays = (ids, right_ids) if table_case == "table_join" else (ids,)
            nonempty = [values for values in arrays if values.size]
            minimum = min(int(values.min()) for values in nonempty) if nonempty else None
            maximum = max(int(values.max()) for values in nonempty) if nonempty else None
            variation = 0
            for values in arrays:
                variation |= int(
                    np.bitwise_or.reduce(values.astype(np.uint64) ^ first, initial=np.uint64(0))
                )
            varying_bytes = sum(bool((variation >> shift) & 255) for shift in range(0, 64, 8))
            distribution = (
                "unique keys per input; overlap inherited from compact indices"
                if table_case == "table_join"
                else "4 detections/source (last group may be partial)"
            )
            description = (
                f"{CASES[name]}; synthetic positive 63-bit affine IDs, not observations; "
                f"key range [{minimum}, {maximum}]; varying bytes={varying_bytes}/8; "
                f"{distribution}"
            )
        rtol, atol = 0.0, 0.0
        elements = n
        original_calls = calls

        def reference_table():
            # Astropy unique() internally calls the input subclass's group_by.
            # Disable accelerators throughout the baseline, including callbacks.
            with r.use_backend("astropy"):
                return original_calls[0]()

        def candidate_table():
            with r.use_backend("auto"):
                return original_calls[1]()

        calls = reference_table, candidate_table
        if unsigned:

            def numpy_unsigned():
                with r.use_backend("astropy"):
                    grouped = _numpy_group_by(left, "source_id")
                    if table_case == "table_unique":
                        return grouped[grouped.groups.indices[:-1]]
                    return {
                        "table": grouped,
                        "indices": grouped.groups.indices,
                        "keys": grouped.groups.keys,
                    }

            controls = {"numpy_lexsort": numpy_unsigned}
            description = (
                f"{CASES[name]}; synthetic unsigned affine IDs; "
                f"exact range [{int(ids.min())}, {int(ids.max())}]"
            )
    elif name == "survey_catalog":
        pixels = rng.uniform(0, 2048, (n, 2))
        mjd = rng.uniform(55000, 60000, n)
        ids = rng.permutation(n).astype(np.int64)
        flux = rng.lognormal(0, 2, n)
        calibration = r.table.Table(
            {
                "source_id": rng.permutation(n).astype(np.int64) + n // 4,
                "flux_error": rng.uniform(0.01, 0.1, n),
            }
        )
        calibration["flux_error"].unit = "Jy"
        w = a.wcs.WCS(naxis=2)
        w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
        w.wcs.crpix, w.wcs.crval, w.wcs.cdelt = [1024, 1024], [180, 45], [-0.001, 0.001]
        header = w.to_header()

        def survey(package):
            with r.use_backend("astropy" if package is a else "auto"):
                world = package.wcs.WCS(header).all_pix2world(pixels, 1)
                timestamps = package.time.Time(mjd, format="mjd", scale="utc").isot
                catalog = r.table.Table(
                    {
                        "source_id": ids,
                        "ra": world[:, 0],
                        "dec": world[:, 1],
                        "flux": flux,
                        "observed_isot": timestamps,
                    }
                )
                catalog["ra"].unit = catalog["dec"].unit = "deg"
                catalog["flux"].unit = "Jy"
                return package.table.join(catalog, calibration, keys="source_id", join_type="left")

        calls = lambda: survey(a), lambda: survey(r)
        rtol, atol = 0.0, 1e-10  # only RA/Dec are approximate; strings/masks/IDs exact
        elements = n
    elif name == "fits_io":
        if image_fits:
            path = Path(image_fits)
            header = a.io.fits.getheader(path, 0)
            if header.get("NAXIS") != 2:
                raise ValueError("image FITS primary HDU must contain a 2D image")
            elements = header["NAXIS1"] * header["NAXIS2"]
        else:
            resources = TemporaryDirectory(prefix="rastropy-bench-")
            path = Path(resources.name) / "image.fits"
            image = rng.normal(1000, 5, (side, side))
            a.io.fits.writeto(path, image, checksum=True)
            elements = image.size

        def read(package):
            with package.io.fits.open(path, checksum=True, memmap=False) as hdus:
                return hdus[0].data.copy()

        calls = (lambda: read(a), lambda: read(r))
    elif name in {"wcs", "wcs_inverse"}:
        w = a.wcs.WCS(naxis=2)
        w.wcs.crpix = [1024, 1024]
        w.wcs.cdelt = [-0.001, 0.001]
        w.wcs.crval = [180, 45]
        w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
        header = w.to_header()
        pixels = rng.uniform(0, 2048, (n, 2))
        inputs = w.all_pix2world(pixels, 1) if name == "wcs_inverse" else pixels
        method = "all_world2pix" if name == "wcs_inverse" else "all_pix2world"
        # Origin 1 avoids the reference's observable temporary +1/-1 input
        # mutation, which would drift a repeated origin-0 fixture across rounds.
        calls = (
            lambda: getattr(a.wcs.WCS(header), method)(inputs, 1),
            lambda: getattr(r.wcs.WCS(header), method)(inputs, 1),
        )
        rtol, atol = 0.0, 2e-7 if name == "wcs_inverse" else 1e-10
        elements = n
    else:
        raise ValueError(name)
    if name.startswith("ztf_"):
        category = "catalog"
    elif name.startswith("cosmology"):
        category = "cosmology"
    elif name.startswith("image") or name == "imaging_pipeline":
        category = "imaging"
    elif name.startswith("coordinates"):
        category = "coordinates"
    elif name.startswith("grouped_") or name.startswith("epoch_catalog"):
        category = "catalog"
    elif name.startswith("histogram"):
        category = "statistics"
    elif name in {
        "robust_mad",
        "sigma_clip",
        "sigma_clip_median",
        "sigma_clipped_stats",
        "mad_axis",
        "biweight_location",
        "biweight_midvariance",
        "biweight_scale",
        "bayesian_events",
    }:
        category = "statistics"
    else:
        category = name.split("_")[0]
    return Workload(
        name,
        *calls,
        elements,
        rtol=rtol,
        atol=atol,
        description=CASES[name] if description is None else description,
        resources=resources,
        category=category,
        controls=controls,
        fixture_metadata=fixture_metadata,
    )
