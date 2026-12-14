"""Inversion workloads; these do not score population coverage.

Targets are derived from generated or supplied observed catalog redshifts. The
reference performs independent SciPy minimizations. Candidates use either the
explicit batch API or guarded batched Brent through the drop-in public API;
each comparison declares its numerical budget.
"""

INVERSE_CASES = {
    "cosmology_inverse_luminosity": "Explicit batched luminosity-distance inversion",
    "cosmology_inverse_age": "Explicit batched cosmic-age inversion",
    "cosmology_inverse_brent_luminosity": "Public Brent luminosity-distance inversion",
    "cosmology_inverse_brent_age": "Public Brent cosmic-age inversion",
    "cosmology_inverse_brent_original_luminosity": (
        "Public Brent luminosity-distance inversion with the original Astropy model"
    ),
    "cosmology_inverse_brent_original_age": (
        "Public Brent cosmic-age inversion with the original Astropy model"
    ),
}


def _observed_redshifts(path):
    """Read every scalar catalog redshift, retaining its dtype and row order."""
    import hashlib
    import stat
    import warnings
    from pathlib import Path

    import numpy as np
    from astropy.io import fits
    from astropy.io.fits.verify import VerifyWarning

    from .workloads import catalog_layout

    source = Path(path).resolve()
    before = source.stat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError("catalog must be a regular local file")
    fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
    initial_state = tuple(getattr(before, field) for field in fields)
    rows, _ = catalog_layout(source)
    with source.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    with warnings.catch_warnings():
        warnings.simplefilter("error", VerifyWarning)
        with fits.open(source, memmap=False) as hdus:
            hdus.verify("exception")
            checksum_status = {}
            for index, hdu in enumerate(hdus):
                for card, verify in (
                    ("CHECKSUM", hdu.verify_checksum),
                    ("DATASUM", hdu.verify_datasum),
                ):
                    if card in hdu.header:
                        if verify() != 1:
                            raise ValueError(f"catalog HDU {index} {card} verification failed")
                        checksum_status[f"HDU{index}.{card}"] = "verified"
            redshifts = np.array(hdus[1].data["z"], copy=True)
            provenance = {
                card: hdus[1].header.get(card, hdus[0].header.get(card))
                for card in ("ORIGIN", "REFERENC")
                if card in hdus[1].header or card in hdus[0].header
            }
    after = source.stat()
    if tuple(getattr(after, field) for field in fields) != initial_state:
        raise RuntimeError("catalog changed while preparing inverse targets")
    if redshifts.shape != (rows,) or rows < 1:
        raise ValueError("catalog z must contain one scalar value per row and at least one row")
    if not np.all(np.isfinite(redshifts)):
        raise ValueError("catalog z must be finite; preprocess missing values explicitly")
    redshifts.flags.writeable = False
    return redshifts, {
        "path": str(source),
        "bytes": before.st_size,
        "sha256": digest,
        "hdu": 1,
        "column": "z",
        "fits_checksums": checksum_status or "not present; exact file SHA256 recorded",
        "fits_provenance_cards": provenance,
    }


def build_inverse_workload(name, rows, seed, catalog_fits=None):
    import hashlib

    import astropy.cosmology as reference
    import numpy as np

    from rastropy import cosmology as candidate

    from .workloads import Workload

    if name not in INVERSE_CASES:
        raise ValueError(name)
    public_brent = name.startswith("cosmology_inverse_brent_")
    if catalog_fits is not None and not public_brent:
        raise ValueError("explicit inverse helpers require generated derived targets")
    if catalog_fits is None and (
        isinstance(rows, (bool, np.bool_)) or not isinstance(rows, (int, np.integer)) or rows < 1
    ):
        raise ValueError("inverse rows must be a positive integer")
    method = "age" if name.endswith("_age") else "luminosity_distance"
    original_model = "_original_" in name
    candidate_method = "z_at_value" if public_brent else "z_at_value_batch"
    if catalog_fits is None:
        rng = np.random.default_rng(seed)
        # Deliberate interior domain: no distance singularity or endpoint solution.
        redshifts = rng.uniform(0.02, 3.98, int(rows))
        source_catalog = None
    else:
        redshifts, source_catalog = _observed_redshifts(catalog_fits)
        rows = redshifts.size
    values = getattr(reference.Planck18, method)(redshifts)
    values.flags.writeable = False
    reference_function = getattr(reference.Planck18, method)
    candidate_function = (
        reference_function if original_model else getattr(candidate.Planck18, method)
    )
    # Public Brent keeps the original Astropy search bounds. The explicit
    # batch helper retains its separate, deliberately restricted zmax=4.
    options = {"zmin": 1e-8, "zmax": 1000 if public_brent else 4.0, "ztol": 1e-8}
    metadata = {
        "input_kind": (
            "observed-derived-targets" if source_catalog else "generated-derived-targets"
        ),
        "observations": source_catalog is not None,
        "source_redshifts_observed": source_catalog is not None,
        "inverse_targets_observed": False,
        "rows": int(rows),
        "source_redshift_dtype": redshifts.dtype.str,
        "source_redshift_shape": list(redshifts.shape),
        "source_redshift_sha256": hashlib.sha256(redshifts.tobytes()).hexdigest(),
        "target_dtype": values.dtype.str,
        "target_shape": list(values.shape),
        "targets_sha256": hashlib.sha256(values.value.tobytes()).hexdigest(),
        "target_unit": str(values.unit),
        "target_method": "Planck18." + method,
        "solver_arguments": options,
        "candidate_api": "rastropy.cosmology." + candidate_method,
        "reference_api": "astropy.cosmology.z_at_value",
        "reference_forward_model": "astropy.cosmology.Planck18",
        "candidate_forward_model": (
            "astropy.cosmology.Planck18" if original_model else "rastropy.cosmology.Planck18"
        ),
        "same_original_bound_method": original_model,
        "comparison_kind": (
            "same-Brent-algorithm-forward-budget"
            if public_brent
            else "numerical-budget-different-solvers"
        ),
        "drop_in_coverage_vote": False,
        "project_votes": 0,
        "clock_includes": (
            "public solve, guards, forward calls, allocation and Quantity construction"
        ),
        "clock_excludes": "target generation, input I/O, imports and model construction",
    }
    if source_catalog is None:
        metadata["seed"] = int(seed)
        metadata["source_redshift_interval"] = [0.02, 3.98]
    else:
        metadata["source_catalog"] = source_catalog
        metadata["source_selection"] = "none; every original row in order; no replication"
        metadata["target_derivation"] = (
            "reference Planck18 applied to every observed catalog redshift outside the clock"
        )
    if public_brent:
        metadata["drop_in_api"] = True
    return Workload(
        name=name,
        reference=lambda: reference.z_at_value(reference_function, values, **options),
        candidate=lambda: getattr(candidate, candidate_method)(
            candidate_function, values, **options
        ),
        elements=int(rows),
        # Matching Brent steps still needs the forward-integral comparison
        # budget. The explicit helper retains its different-solver budget.
        rtol=2e-8 if public_brent else 4e-8,
        atol=2e-10 if public_brent else 4e-10,
        description=(
            f"{int(rows)} {'observed-redshift-derived' if source_catalog else 'generated'} "
            f"Planck18 {method} targets; full scalar-SciPy "
            + (
                "reference versus guarded batched Brent public API; resident targets; "
                "no population or project vote"
                if public_brent
                else "reference versus explicit batch API; resident targets; no drop-in vote"
            )
            + ("; same original Astropy bound method on both APIs" if original_model else "")
        ),
        category="cosmology",
        fixture_metadata=metadata,
    )
