"""Paired benchmark runner with A/A controls, parity gating and isolated cases."""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import os
import platform
import random
import stat
import statistics
import subprocess
import sys
import time
import warnings
from pathlib import Path

from .ccd_reduction import CCD_CASES
from .ccd_reduction import FRAME as LFC_FRAME
from .ccd_reduction import SHAPES as LFC_SHAPES
from .ccd_reduction import estimate as ccd_estimate
from .clipping import CLASS_CASES, PHOTO_CASES
from .coordinate_text import TEXT_CASES
from .coordinate_text import estimate as estimate_text
from .cosmology_inverse import INVERSE_CASES
from .fixed_width import READ_CASES
from .fixed_width import estimate as estimate_read
from .gaussian import GAUSSIANS
from .gaussian import estimate as gaussian_estimate
from .image_blocks import BLOCK_CASES
from .image_blocks import estimate as estimate_blocks
from .image_blocks import routes as block_routes
from .join_workloads import JOIN_CASES
from .kepler_clipping import FLUX_CASES, KEPLER_CASES, kepler_inputs
from .linear_join_workloads import (
    LINEAR_JOIN_CASES,
    estimate_linear_join,
    linear_join_runtime_unavailable_reason,
)
from .model_grid import CASE as MODEL_GRID
from .model_grid import DESCRIPTION as GRID_DESCRIPTION
from .model_grid import estimate as estimate_grid
from .quantity_collection import QUANTITY_CASES
from .quantity_collection import estimate as estimate_quantities
from .sky_batch import BATCH_CASES
from .sky_batch import estimate as estimate_batch
from .sky_batch import expected_routes as batch_routes
from .sky_match import MATCH_CASES
from .sky_match import estimate as estimate_match
from .sky_search import SEARCH_CASES
from .sky_search import estimate as estimate_search
from .spectroscopy import FIT as SOLAR_FIT
from .spectroscopy import JAC as SOLAR_JAC
from .spectroscopy import SIZES as SOLAR_SIZES
from .spectroscopy import SPECTRA
from .spectroscopy import estimate as spectroscopy_estimate
from .time_input import CASE as TIME_INPUT
from .time_input import estimate as estimate_time_input
from .unit_system import SYSTEM_CASES
from .unit_system import estimate as estimate_system
from .workloads import CASES, EVENT_ROWS, GROUP_EPOCHS, TIERS, TRANSIT_GRIDS, build, catalog_layout


def _validation_runtime():
    """Keep assertion-based parity gates active in every entry and child."""
    level = sys.flags.optimize
    environment = os.environ.get("PYTHONOPTIMIZE")
    if type(level) is not int or level != 0 or environment not in (None, "0"):
        raise RuntimeError(
            "benchmark validation requires unoptimized Python; remove -O/-OO "
            "and unset PYTHONOPTIMIZE or set it to 0"
        )
    return {"optimization_level": level, "pythonoptimize_environment": environment}


def _assert_array_storage(actual, expected, np):
    """Check observed ndarray storage before subclass/value conversions.

    This is not an allocation, base-object or cross-output alias-graph proof.
    Metadata with unsupported equality fails closed; identical dtype objects
    already expose the same metadata and need no user equality call.
    """
    if not (isinstance(actual, np.ndarray) and isinstance(expected, np.ndarray)):
        return
    assert actual.shape == expected.shape, "array shape mismatch"
    assert actual.dtype == expected.dtype, "array dtype mismatch"
    if actual.dtype is not expected.dtype:
        try:
            metadata_equal = actual.dtype.metadata == expected.dtype.metadata
            assert metadata_equal, "array dtype metadata mismatch"
        except (TypeError, ValueError, RecursionError) as error:
            raise AssertionError("unsupported array dtype metadata equality") from error
    assert actual.strides == expected.strides, "array strides mismatch"
    for name in ("C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED"):
        assert bool(actual.flags[name]) == bool(expected.flags[name]), (
            "array flag mismatch: " + name
        )


def assert_parity(actual, expected, rtol, atol):
    """Check selected numeric, container and ndarray-storage observations.

    Passing this gate does not establish all-state, base-object or alias-graph
    equivalence. Incompatible storage is rejected even when values are equal.
    """
    _validation_runtime()
    import numpy as np
    from astropy.table import Column, Table
    from astropy.units import Quantity

    if isinstance(expected, (tuple, list, dict)) or isinstance(actual, (tuple, list, dict)):
        assert type(actual) is type(expected), "container type mismatch"
        if isinstance(expected, dict):
            assert list(actual) == list(expected), "mapping keys/order mismatch"
            for key in expected:
                assert_parity(actual[key], expected[key], rtol, atol)
        else:
            assert len(actual) == len(expected), "sequence length mismatch"
            for actual_leaf, expected_leaf in zip(actual, expected):
                assert_parity(actual_leaf, expected_leaf, rtol, atol)
        return
    assert type(actual) is type(expected), "return type mismatch"
    _assert_array_storage(actual, expected, np)
    assert isinstance(actual, Table) == isinstance(expected, Table), "table type mismatch"
    if isinstance(expected, Table):
        assert type(actual) is type(expected) and actual.colnames == expected.colnames
        assert actual.meta == expected.meta and actual.masked == expected.masked
        for name in expected.colnames:
            assert_parity(actual[name], expected[name], rtol, atol)
        return
    if isinstance(expected, Column):
        assert isinstance(actual, Column), "column type mismatch"
        assert actual.unit == expected.unit, "column unit mismatch"
        assert actual.meta == expected.meta, "column metadata mismatch"
        assert actual.description == expected.description and actual.format == expected.format
    assert isinstance(actual, Quantity) == isinstance(expected, Quantity), "quantity type mismatch"
    if isinstance(expected, Quantity):
        assert isinstance(actual, Quantity) and actual.unit == expected.unit
        actual, expected = actual.value, expected.value
        _assert_array_storage(actual, expected, np)
    assert np.ma.isMaskedArray(actual) == np.ma.isMaskedArray(expected), "mask type mismatch"
    if np.ma.isMaskedArray(expected):
        assert type(actual) is type(expected), "masked subclass mismatch"
        assert actual.hardmask == expected.hardmask, "hard mask mismatch"
        np.testing.assert_array_equal(actual.fill_value, expected.fill_value)
        actual_mask, expected_mask = np.ma.getmask(actual), np.ma.getmask(expected)
        assert type(actual_mask) is type(expected_mask), "mask representation type mismatch"
        _assert_array_storage(actual_mask, expected_mask, np)
        np.testing.assert_array_equal(np.ma.getmaskarray(actual), np.ma.getmaskarray(expected))
        # MaskedColumn.data is itself masked. Compare the underlying storage
        # even for elements that a masked-array comparator would ignore.
        actual, expected = np.asarray(actual.data), np.asarray(expected.data)
        _assert_array_storage(actual, expected, np)
    actual, expected = np.asarray(actual), np.asarray(expected)
    _assert_array_storage(actual, expected, np)
    assert actual.shape == expected.shape and actual.dtype == expected.dtype
    if expected.dtype.kind in "fc":
        np.testing.assert_array_equal(np.isnan(actual), np.isnan(expected))
    if rtol == 0 and atol == 0 and expected.dtype.kind in "fc":
        for observed, reference in ((actual.real, expected.real), (actual.imag, expected.imag)):
            zero = reference == 0
            np.testing.assert_array_equal(np.signbit(observed[zero]), np.signbit(reference[zero]))
    if expected.dtype.kind == "c":
        # NumPy's equal_nan for complex numbers treats either NaN component as
        # a NaN value. Compare components to preserve the observable finite part.
        np.testing.assert_allclose(actual.real, expected.real, rtol=rtol, atol=atol, equal_nan=True)
        np.testing.assert_allclose(actual.imag, expected.imag, rtol=rtol, atol=atol, equal_nan=True)
        return
    if expected.dtype.kind in "biu":
        # np.isclose promotes int64 to float64 and can hide distinct survey
        # identifiers above 2**53, even with rtol=atol=0. Integers are exact.
        np.testing.assert_array_equal(actual, expected)
    elif expected.dtype.kind in "fc":
        np.testing.assert_allclose(actual, expected, rtol=rtol, atol=atol, equal_nan=True)
    else:
        np.testing.assert_array_equal(actual, expected)


def _evaluate(call):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        output = call()
    return output, [
        (warning.category.__module__ + "." + warning.category.__qualname__, str(warning.message))
        for warning in caught
    ]


def _sample(call):
    # Both backends pay Python dispatch, allocation and object construction.
    gc.collect()
    was_enabled = gc.isenabled()
    gc.disable()
    try:
        start = time.perf_counter_ns()
        result = call()
        duration = (time.perf_counter_ns() - start) / 1e9
    finally:
        if was_enabled:
            gc.enable()
    del result
    return duration


def _summary(samples):
    import numpy as np

    return {
        "seconds": samples,
        "median_seconds": statistics.median(samples),
        "min_seconds": min(samples),
        "p95_seconds": float(np.percentile(samples, 95)),
        "mad_seconds": statistics.median(abs(x - statistics.median(samples)) for x in samples),
    }


def _bootstrap_speedup(reference, candidate, seed):
    import numpy as np

    rng = np.random.default_rng(seed)
    n = len(reference)
    # Resample entire measurement rounds, retaining any shared temporal drift.
    reference, candidate = np.asarray(reference), np.asarray(candidate)
    indices = rng.integers(0, n, size=(2000, n))
    ratios = np.median(reference[indices], axis=1) / np.median(candidate[indices], axis=1)
    return np.percentile(ratios, [2.5, 97.5]).tolist()


def _performance_verdict(speedup, interval, aa_ratio, repeats):
    """Require repeat count, an A/A screen and a CI excluding parity.

    The 5% A/A screen is deliberately conservative. Passing it does not prove
    independent samples or exclude all drift; raw rounds remain in the report.
    """
    noise_floor = max(0.05, 2 * abs(aa_ratio - 1))
    if repeats < 5 or abs(aa_ratio - 1) > 0.05 or abs(speedup - 1) <= noise_floor:
        return "inconclusive"
    if interval[0] > 1 and speedup > 1:
        return "faster"
    if interval[1] < 1 and speedup < 1:
        return "slower"
    return "inconclusive"


def _source_files(root=None):
    root = Path(root) if root is not None else Path(__file__).resolve().parents[1]
    paths = sorted(
        {
            *root.glob("src/**/*.py"),
            *root.glob("rust/**/*.rs"),
            *root.glob("benchmarks/*.py"),
            *(
                root / name
                for name in ("Cargo.toml", "Cargo.lock", "build.rs", "pyproject.toml", "uv.lock")
            ),
        }
    )
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in paths
        if path.is_file()
    }


def _digest_files(files):
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def source_digest(root=None):
    """Deterministic content digest used by both coordinator and workers."""
    return _digest_files(_source_files(root))


def _check_source(expected=None):
    actual = source_digest()
    if expected is not None and actual != expected:
        raise RuntimeError("benchmark source changed; refusing mixed-revision measurements")
    return actual


def _runtime_identity():
    import astropy
    import numpy
    import scipy

    import rastropy
    from rastropy import _native

    modules = [rastropy, _native, astropy, numpy, scipy]
    try:
        import pyarrow
    except ModuleNotFoundError as error:
        if error.name != "pyarrow":
            raise
    else:
        modules.append(pyarrow)
    build_info = _native.build_info()
    if (
        build_info["profile"] != "release"
        or build_info["debug_assertions"]
        or build_info["opt_level"] != "3"
    ):
        raise RuntimeError(
            "benchmarks require an optimized release extension; "
            "rebuild with uv run maturin develop --release"
        )
    return {
        "module_paths": {
            module.__name__: str(Path(module.__file__).resolve()) for module in modules
        },
        "native_binary_sha256": hashlib.sha256(Path(_native.__file__).read_bytes()).hexdigest(),
        "native_build": build_info,
        "versions": {
            module.__name__: module.__version__ for module in modules if module is not _native
        },
    }


def _check_runtime(expected=None):
    actual = _digest_files(_runtime_identity())
    if expected is not None and actual != expected:
        raise RuntimeError("benchmark runtime changed; refusing mixed-binary measurements")
    return actual


def _input_files(args):
    """Hash stable regular inputs outside timed calls; reject changing files."""
    sources = {}
    for kind in (
        "image_fits",
        "catalog_fits",
        "photometry_archive",
        "ztf_parquet",
        "sdss_dr7",
        "photutils_guide",
        "ccdproc_guide",
        "specutils_guide",
        "sdss_spectrum",
        "solar_atlas",
    ):
        source = getattr(args, kind, None)
        if source is None:
            continue
        if kind == "ztf_parquet":
            from .ztf import ztf_layout

            # Apply byte/metadata bounds before reading the full file for SHA.
            ztf_layout(source, row_groups=getattr(args, "ztf_row_groups", None))
        path = Path(source).resolve()
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(descriptor, "rb") as handle:
            initial = os.fstat(handle.fileno())
            if not stat.S_ISREG(initial.st_mode):
                raise ValueError("benchmark inputs must be regular local files")
            digest = hashlib.sha256()
            for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
                digest.update(chunk)
            fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
            initial_state = tuple(getattr(initial, name) for name in fields)
            for current in (os.fstat(handle.fileno()), path.stat()):
                if tuple(getattr(current, name) for name in fields) != initial_state:
                    raise RuntimeError("benchmark input changed during hashing")
        sources[kind] = {
            "path": str(path),
            "bytes": initial.st_size,
            "sha256": digest.hexdigest(),
        }
    if getattr(args, "kepler_dir", None) is not None:
        sources["kepler_dir"] = kepler_inputs(args.kepler_dir)
    return sources


def _check_inputs(args, expected=None):
    actual = _digest_files(_input_files(args))
    if expected is not None and actual != expected:
        raise RuntimeError("benchmark inputs changed; refusing mixed-input measurements")
    return actual


class _EventJournal:
    """An opt-in, exclusively created JSONL journal, flushed between calls.

    Flush makes completed events survive a killed worker. This is diagnostic
    evidence, not a substitute for a completed, validated benchmark result.
    """

    def __init__(self, directory):
        directory = Path(directory).resolve()
        directory.mkdir(parents=True, exist_ok=True)
        if any(directory.iterdir()):
            raise ValueError(f"benchmark events directory must be empty: {directory}")
        self.path = directory / "events.jsonl"
        self.handle = self.path.open("x", encoding="utf-8")
        self.sequence = 0
        self.last_event = None

    def emit(self, event, **values):
        record = {
            "schema_version": 1,
            "sequence": self.sequence,
            "event": event,
            "monotonic_ns": time.monotonic_ns(),
            **values,
        }
        self.handle.write(json.dumps(record) + "\n")
        self.handle.flush()
        self.sequence += 1
        self.last_event = event

    def close(self):
        self.handle.close()


def _event(journal, event, **values):
    if journal is not None:
        journal.emit(event, **values)


def worker(args):
    directory = getattr(args, "events_dir", None)
    if directory is None:
        return _worker(args)
    journal = _EventJournal(directory)
    try:
        journal.emit(
            "worker_started",
            case=args.worker,
            tier=args.tier,
            backend=args.memory_backend or "paired",
            pid=os.getpid(),
            seed=args.seed,
            repeats=args.repeats,
            warmups=args.warmups,
            expected_source_sha256=getattr(args, "expected_source_sha256", None),
            expected_runtime_sha256=getattr(args, "expected_runtime_sha256", None),
            expected_inputs_sha256=getattr(args, "expected_inputs_sha256", None),
        )
        result = _worker(args, journal)
        result["events_path"] = str(journal.path)
        journal.emit(
            "worker_completed",
            case=args.worker,
            tier=args.tier,
            backend=args.memory_backend or "paired",
            source_sha256=result["source_sha256"],
            runtime_sha256=result["runtime_sha256"],
            inputs_sha256=result["inputs_sha256"],
        )
        return result
    except BaseException as error:
        journal.emit(
            "worker_failed",
            exception_type=type(error).__name__,
            error=str(error),
            last_event=journal.last_event,
        )
        raise
    finally:
        journal.close()


def _unavailable_runtime(case):
    """Explain known version restrictions before starting an isolated case."""
    if case in LINEAR_JOIN_CASES:
        return linear_join_runtime_unavailable_reason()
    if case in {"cosmology_original_column_distance", "cosmology_original_age_distance"}:
        from rastropy._cosmology_scope import _runtime_supported

        if not _runtime_supported():
            return (
                "Original cosmology scope requires Linux CPython 3.12, Astropy 7.2.4, "
                "NumPy 2.5.5 and SciPy 1.18.1"
            )
    if case in {"transit_search", "transit_search_snr"}:
        import astropy
        import numpy as np

        if astropy.__version__ != "7.2.4" or np.__version__ != "2.5.5":
            return "Native transit benchmark requires Astropy 7.2.4 and NumPy 2.5.5"
    return None


def _worker(args, journal=None):
    validation_runtime = _validation_runtime()
    import resource

    from rastropy import capture_dispatch

    _event(journal, "identity_start")
    initial_source = _check_source(getattr(args, "expected_source_sha256", None))
    initial_runtime = _check_runtime(getattr(args, "expected_runtime_sha256", None))
    initial_inputs = _check_inputs(args, getattr(args, "expected_inputs_sha256", None))
    _event(
        journal,
        "identity_verified",
        source_sha256=initial_source,
        runtime_sha256=initial_runtime,
        inputs_sha256=initial_inputs,
        validation_runtime=validation_runtime,
    )
    if not (args.worker.startswith("ztf_") and getattr(args, "ztf_parquet", None) is None):
        reason = _unavailable_runtime(args.worker)
        if reason is not None:
            raise RuntimeError(reason)
    _event(journal, "fixture_start")
    workload = build(
        args.worker,
        args.tier,
        args.seed,
        args.image_fits,
        args.catalog_fits,
        getattr(args, "rows", None),
        getattr(args, "image_side", None),
        getattr(args, "kernel_width", None),
        getattr(args, "epochs_per_source", None),
        getattr(args, "group_distribution", "balanced"),
        getattr(args, "photometry_archive", None),
        getattr(args, "photometry_band", "g"),
        getattr(args, "ztf_parquet", None),
        getattr(args, "ztf_row_groups", None),
        getattr(args, "ztf_batch_objects", 65536),
        getattr(args, "kepler_dir", None),
        getattr(args, "sdss_dr7", None),
        **{
            name: getattr(args, name)
            for name in (
                "photutils_guide",
                "ccdproc_guide",
                "specutils_guide",
                "sdss_spectrum",
                "solar_atlas",
            )
            if getattr(args, name, None) is not None
        },
    )
    _event(
        journal,
        "fixture_end",
        elements=workload.elements,
        description=workload.description,
        fixture=getattr(workload, "fixture_metadata", None),
    )
    if args.memory_backend:
        baseline = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        call = workload.reference if args.memory_backend == "astropy" else workload.candidate
        _event(journal, "memory_start", backend=args.memory_backend)
        output = call()
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        del output
        _event(journal, "memory_end", backend=args.memory_backend, peak_rss=peak)
        _check_source(initial_source)
        _check_runtime(initial_runtime)
        _check_inputs(args, initial_inputs)
        # Linux reports KiB, macOS bytes. Absolute peak includes setup and imports.
        divisor = 1024 * 1024 if sys.platform == "darwin" else 1024
        return {
            "validation_runtime": validation_runtime,
            "peak_rss_mib": peak / divisor,
            "setup_peak_rss_mib": baseline / divisor,
            "peak_growth_mib": max(0, peak - baseline) / divisor,
            "source_sha256": initial_source,
            "runtime_sha256": initial_runtime,
            "inputs_sha256": initial_inputs,
            "ztf_batch_objects": getattr(args, "ztf_batch_objects", 65536),
        }

    _event(journal, "gate_start")
    expected, ref_warnings = _evaluate(workload.reference)
    with capture_dispatch() as dispatch:
        actual, fast_warnings = _evaluate(workload.candidate)
    if (
        args.worker == TIME_INPUT
        and dispatch[("time.datetime64_input", "rust", "two-part Julian dates")] != 1
    ):
        raise RuntimeError("timestamp benchmark requires one native datetime64 conversion")
    if args.worker in BLOCK_CASES and dispatch != block_routes(args.worker):
        raise RuntimeError(f"unexpected block dispatch {dispatch!r}")
    if args.worker in BATCH_CASES:
        required = batch_routes(args.worker, workload.fixture_metadata)
        seen = {
            key: count
            for key, count in dispatch.items()
            if key[0].startswith("coordinates.SkyCoord.")
        }
        if seen != required:
            raise RuntimeError(f"unexpected coordinate dispatch {seen!r}, expected {required!r}")
    if args.worker in MATCH_CASES:
        from collections import Counter

        meta = workload.fixture_metadata
        counts = Counter()
        for (op, backend, _), count in dispatch.items():
            if op == "coordinates.match_coordinates_sky":
                counts[backend] += count
        cold = int(meta["tree_in_clock"])
        scans = 1 if meta["immutable"] else meta["batches"]
        expected_routes = Counter(astropy=cold, rust=scans, cache=meta["batches"] - cold - scans)
        if counts != expected_routes:
            raise RuntimeError(f"unexpected sky matching routes {counts!r}")
    if args.worker in TEXT_CASES:
        required = ["coordinates.SkyCoord.__init__"]
        if args.worker == "sky_names_sdss":
            required.append("table.read")
        for name in required:
            if (
                sum(
                    n
                    for (op, backend, _), n in dispatch.items()
                    if op == name and backend == "rust"
                )
                != 1
            ):
                raise RuntimeError(f"sky names require exactly one native {name}")
    if (
        args.worker in QUANTITY_CASES
        and sum(
            n
            for (op, backend, _), n in dispatch.items()
            if op == "Quantity.stack" and backend == "rust"
        )
        != 1
    ):
        raise RuntimeError("Quantity collection requires a single accepted native stack")
    if args.worker in READ_CASES and (
        sum(
            n
            for (op, backend, _), n in dispatch.items()
            if op == "table.read" and backend == "rust"
        )
        != 1
    ):
        raise RuntimeError("fixed-width read requires a single accepted native dispatch")
    if args.worker in SEARCH_CASES:
        operation = (
            "coordinates.search_around_3d"
            if args.worker == "space_variable"
            else "coordinates.search_around_sky"
        )
        if (
            sum(
                n
                for (op, backend, _), n in dispatch.items()
                if op == operation and backend == "rust"
            )
            != 1
        ):
            raise RuntimeError("sky search requires a single accepted native dispatch")
    artifacts_directory = getattr(args, "parity_artifacts_dir", None)
    gate_artifacts = None
    if artifacts_directory is not None:
        from .parity_artifacts import save_gate_outputs

        artifact_metadata = {
            "case": args.worker,
            "tier": args.tier,
            "seed": int(args.seed),
            "elements": int(workload.elements),
            "fixture": getattr(workload, "fixture_metadata", None),
            "source_sha256": initial_source,
            "runtime_sha256": initial_runtime,
            "inputs_sha256": initial_inputs,
            "phase": "pre-timing gate observations; parity not asserted by this manifest",
            "rtol": float(workload.rtol),
            "atol": float(workload.atol),
            "warnings": {
                "astropy": [list(item) for item in ref_warnings],
                "rastropy": [list(item) for item in fast_warnings],
            },
        }
        primary = save_gate_outputs(
            Path(artifacts_directory) / "primary",
            {"astropy": expected, "rastropy": actual},
            artifact_metadata,
        )
        gate_artifacts = {"primary": primary, "controls": {}}
        _event(journal, "gate_outputs_saved", **primary)
    assert_parity(actual, expected, workload.rtol, workload.atol)
    assert fast_warnings == ref_warnings, (fast_warnings, ref_warnings)
    del actual
    controls = dict(getattr(workload, "controls", None) or {})
    control_parity = {}
    for control_index, (label, call) in enumerate(controls.items()):
        if not isinstance(label, str) or not label or not callable(call):
            raise ValueError(
                "algorithm controls require nonempty string labels and callable values"
            )
        output, control_warnings = _evaluate(call)
        if artifacts_directory is not None:
            metadata = dict(artifact_metadata, control_label=label)
            metadata["warnings"] = {
                "astropy": [list(item) for item in ref_warnings],
                "control": [list(item) for item in control_warnings],
            }
            gate_artifacts["controls"][label] = save_gate_outputs(
                Path(artifacts_directory) / f"control-{control_index:04d}",
                {"astropy": expected, "control": output},
                metadata,
            )
        assert_parity(output, expected, workload.rtol, workload.atol)
        assert control_warnings == ref_warnings, (label, control_warnings, ref_warnings)
        control_parity[label] = {
            "status": "passed_on_benchmark_input",
            "rtol": workload.rtol,
            "atol": workload.atol,
            "warnings": control_warnings,
        }
        del output
    del expected
    _event(
        journal,
        "gate_end",
        status="passed_on_benchmark_input",
        rtol=workload.rtol,
        atol=workload.atol,
        warnings=ref_warnings,
        algorithm_controls=list(controls),
    )
    if getattr(args, "gate_only", False):
        _check_source(initial_source)
        _check_runtime(initial_runtime)
        _check_inputs(args, initial_inputs)
        backends = sorted({backend for (op, backend, reason) in dispatch} or {"astropy"})
        result = {
            "validation_runtime": validation_runtime,
            "case": args.worker,
            "tier": args.tier,
            "description": workload.description,
            "category": getattr(workload, "category", "unclassified"),
            "source_sha256": initial_source,
            "runtime_sha256": initial_runtime,
            "inputs_sha256": initial_inputs,
            "status": "validated",
            "performance_measured": False,
            "elements": workload.elements,
            "backends": backends,
            "backend": backends[0] if len(backends) == 1 else "mixed",
            "parity": {
                "status": "passed_on_benchmark_input",
                "rtol": workload.rtol,
                "atol": workload.atol,
                "warnings": ref_warnings,
            },
            "dispatch": [
                {"operation": op, "backend": backend, "reason": reason, "calls": count}
                for (op, backend, reason), count in dispatch.items()
            ],
        }
        if getattr(workload, "fixture_metadata", None) is not None:
            result["fixture"] = workload.fixture_metadata
        if gate_artifacts is not None:
            result["parity_artifacts"] = gate_artifacts
        if controls:
            result["algorithm_controls"] = {
                label: {"parity": value, "performance_measured": False}
                for label, value in control_parity.items()
            }
        _event(journal, "validation_only_completed", performance_measured=False)
        return result
    _event(journal, "warmup_start", warmups=args.warmups)
    for warmup in range(args.warmups):
        _event(journal, "warmup_round_start", round=warmup)
        if args.worker in READ_CASES:
            # Astropy header/data cycles may hold all split fields from the gate.
            gc.collect()
        workload.reference()
        workload.candidate()
        for call in controls.values():
            call()
        _event(journal, "warmup_round_end", round=warmup)
    _event(journal, "warmup_end", warmups=args.warmups)
    functions = {
        "astropy": workload.reference,
        "astropy_control": workload.reference,
        "rastropy": workload.candidate,
        **{"control:" + label: call for label, call in controls.items()},
    }
    samples = {name: [] for name in functions}
    rng = random.Random(args.seed)
    for measurement_round in range(args.repeats):
        order = list(functions)
        rng.shuffle(order)
        _event(journal, "round_start", round=measurement_round, order=order)
        for position, backend in enumerate(order):
            _event(
                journal, "sample_start", round=measurement_round, position=position, backend=backend
            )
            duration = _sample(functions[backend])
            samples[backend].append(duration)
            _event(
                journal,
                "sample_end",
                round=measurement_round,
                position=position,
                backend=backend,
                seconds=duration,
            )
        _event(journal, "round_end", round=measurement_round, order=order)
    reference = samples["astropy"]
    control = samples["astropy_control"]
    candidate = samples["rastropy"]
    speedup = statistics.median(reference) / statistics.median(candidate)
    noise = statistics.median(reference) / statistics.median(control)
    interval = _bootstrap_speedup(reference, candidate, args.seed)
    aa_interval = _bootstrap_speedup(reference, control, args.seed)
    _event(journal, "final_identity_start")
    _check_source(initial_source)
    _check_runtime(initial_runtime)
    _check_inputs(args, initial_inputs)
    _event(
        journal,
        "final_identity_verified",
        source_sha256=initial_source,
        runtime_sha256=initial_runtime,
        inputs_sha256=initial_inputs,
    )
    backends = sorted({backend for (op, backend, reason) in dispatch} or {"astropy"})
    result = {
        "validation_runtime": validation_runtime,
        "case": args.worker,
        "tier": args.tier,
        "description": workload.description,
        "category": getattr(workload, "category", "unclassified"),
        "backend": backends[0] if len(backends) == 1 else "mixed",
        "backends": backends,
        "source_sha256": initial_source,
        "runtime_sha256": initial_runtime,
        "inputs_sha256": initial_inputs,
        "ztf_batch_objects": getattr(args, "ztf_batch_objects", 65536),
        "status": "passed",
        "elements": workload.elements,
        "parity": {
            "status": "passed_on_benchmark_input",
            "rtol": workload.rtol,
            "atol": workload.atol,
            "warnings": ref_warnings,
        },
        "dispatch": [
            {"operation": op, "backend": backend, "reason": reason, "calls": count}
            for (op, backend, reason), count in dispatch.items()
        ],
        "forwarded_astropy": not bool(dispatch),
        "timings": {name: _summary(values) for name, values in samples.items()},
        "speedup": speedup,
        "speedup_bootstrap_95_interval": interval,
        "aa_ratio": noise,
        "aa_bootstrap_95_interval": aa_interval,
        "aa_screen": "passed" if abs(noise - 1) <= 0.05 else "failed",
        "performance_verdict": _performance_verdict(speedup, interval, noise, len(reference)),
    }
    if getattr(workload, "fixture_metadata", None) is not None:
        result["fixture"] = workload.fixture_metadata
    if gate_artifacts is not None:
        result["parity_artifacts"] = gate_artifacts
    if controls:
        result["algorithm_controls"] = {
            label: {
                "timing_key": "control:" + label,
                "parity": control_parity[label],
                "speedup_vs_astropy": statistics.median(reference)
                / statistics.median(samples["control:" + label]),
                "rastropy_speedup_vs_control": statistics.median(samples["control:" + label])
                / statistics.median(candidate),
                "rastropy_vs_control_bootstrap_95_interval": _bootstrap_speedup(
                    samples["control:" + label], candidate, args.seed
                ),
                "interpretation": (
                    "descriptive paired comparison; no separate control/control noise screen"
                ),
            }
            for label in controls
        }
    return result


def _metadata(args):
    validation_runtime = _validation_runtime()
    import psutil

    def command(*cmd):
        try:
            return subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT).strip()
        except (OSError, subprocess.CalledProcessError):
            return "unavailable"

    sources = _input_files(args)
    source_files = _source_files()
    runtime = _runtime_identity()
    return {
        "validation_runtime": validation_runtime,
        "python": sys.version,
        "platform": platform.platform(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "affinity": sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
        "total_memory_mib": psutil.virtual_memory().total / 2**20,
        "versions": runtime["versions"],
        "rustc": command("rustc", "--version"),
        "native_build": runtime["native_build"],
        "source_sha256": _digest_files(source_files),
        "source_files_sha256": source_files,
        "native_binary_sha256": runtime["native_binary_sha256"],
        "runtime_identity": runtime,
        "runtime_sha256": _digest_files(runtime),
        "uv": command("uv", "--version"),
        "git_commit": command("git", "rev-parse", "HEAD"),
        "git_dirty": bool(command("git", "status", "--porcelain")),
        "lock_sha256": hashlib.sha256(Path("uv.lock").read_bytes()).hexdigest(),
        "thread_environment": {
            k: os.environ.get(k)
            for k in [
                "OMP_NUM_THREADS",
                "OPENBLAS_NUM_THREADS",
                "MKL_NUM_THREADS",
                "RAYON_NUM_THREADS",
                "NUMEXPR_NUM_THREADS",
                "RASTROPY_DISABLE_ACCELERATION",
            ]
        },
        "seed": args.seed,
        "repeats": args.repeats,
        "warmups": args.warmups,
        "benchmark_options": {
            "tier": getattr(args, "tier", None),
            "cases": getattr(args, "cases", None),
            "max_memory_mib": getattr(args, "max_memory_mib", 2048),
            "timeout_seconds": getattr(args, "timeout", 600),
            "allow_expensive": getattr(args, "allow_expensive", False),
            "memory_requested": getattr(args, "memory", False),
        },
        "size_overrides": {
            name: getattr(args, name, None)
            for name in ("rows", "image_side", "kernel_width", "epochs_per_source")
        },
        "group_distribution": getattr(args, "group_distribution", "balanced"),
        "photometry_band": getattr(args, "photometry_band", "g"),
        "ztf_row_groups": getattr(args, "ztf_row_groups", None),
        "ztf_batch_objects": getattr(args, "ztf_batch_objects", 65536),
        "dataset": "observed input files for specified cases; deterministic synthetic otherwise"
        if sources
        else "deterministic synthetic survey-like fixtures (not observations)",
        "sources": sources,
        "inputs_sha256": _digest_files(sources),
    }


def _worker_cmd(args, case, tier, memory_backend=None, events_dir=None, parity_artifacts_dir=None):
    cmd = [
        sys.executable,
        "-m",
        "benchmarks.run",
        "--worker",
        case,
        "--tier",
        tier,
        "--seed",
        str(args.seed),
        "--repeats",
        str(args.repeats),
        "--warmups",
        str(args.warmups),
    ]
    if memory_backend:
        cmd += ["--memory-backend", memory_backend]
    if events_dir is not None:
        cmd += ["--events-dir", str(Path(events_dir).resolve())]
    if parity_artifacts_dir is not None and memory_backend is None:
        cmd += ["--parity-artifacts-dir", str(Path(parity_artifacts_dir).resolve())]
    if getattr(args, "gate_only", False):
        cmd += ["--gate-only"]
    expected = getattr(args, "expected_source_sha256", None)
    if expected:
        cmd += ["--expected-source-sha256", expected]
    expected_runtime = getattr(args, "expected_runtime_sha256", None)
    if expected_runtime:
        cmd += ["--expected-runtime-sha256", expected_runtime]
    expected_inputs = getattr(args, "expected_inputs_sha256", None)
    if expected_inputs:
        cmd += ["--expected-inputs-sha256", expected_inputs]
    for flag in ("rows", "image_side", "kernel_width", "epochs_per_source"):
        if getattr(args, flag, None) is not None:
            cmd += ["--" + flag.replace("_", "-"), str(getattr(args, flag))]
    for flag in (
        "image_fits",
        "catalog_fits",
        "photometry_archive",
        "ztf_parquet",
        "kepler_dir",
        "sdss_dr7",
        "photutils_guide",
        "ccdproc_guide",
        "specutils_guide",
        "sdss_spectrum",
        "solar_atlas",
    ):
        if getattr(args, flag, None):
            cmd += ["--" + flag.replace("_", "-"), str(Path(getattr(args, flag)).resolve())]
    cmd += ["--group-distribution", getattr(args, "group_distribution", "balanced")]
    cmd += ["--photometry-band", getattr(args, "photometry_band", "g")]
    cmd += ["--ztf-batch-objects", str(getattr(args, "ztf_batch_objects", 65536))]
    if getattr(args, "ztf_row_groups", None) is not None:
        cmd += ["--ztf-row-groups", *map(str, args.ztf_row_groups)]
    return cmd


def _check_completed_journal(path, args, case, tier, memory_backend=None):
    """Never accept stdout as a completed opt-in run without its final event."""
    last = None
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            last = json.loads(line)
    if (
        not isinstance(last, dict)
        or last.get("event") != "worker_completed"
        or last.get("case") != case
        or last.get("tier") != tier
        or last.get("backend") != (memory_backend or "paired")
    ):
        raise ValueError("worker event journal is incomplete or belongs to a different worker")
    for identity in ("source", "runtime", "inputs"):
        expected = getattr(args, f"expected_{identity}_sha256")
        if last.get(f"{identity}_sha256") != expected:
            raise ValueError(f"worker event journal has a different {identity} identity")


def _check_gate_artifacts(result, directory, args):
    receipt = result.get("parity_artifacts")
    if type(receipt) is not dict or set(receipt) != {"primary", "controls"}:
        raise ValueError("worker did not retain the requested gate artifacts")
    controls = result.get("algorithm_controls", {})
    if list(receipt["controls"]) != list(controls):
        raise ValueError("gate artifact control labels differ from the result")
    locations = [(receipt["primary"], Path(directory) / "primary", None)]
    locations.extend(
        (item, Path(directory) / f"control-{index:04d}", label)
        for index, (label, item) in enumerate(receipt["controls"].items())
    )
    for item, expected_directory, label in locations:
        path = Path(item["manifest_path"])
        if path.resolve() != (expected_directory / "manifest.json").resolve():
            raise ValueError("gate artifact manifest is outside the requested directory")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != item["manifest_sha256"]:
            raise ValueError("gate artifact manifest changed")
        manifest = json.loads(raw)
        if manifest.get("schema") != 1 or manifest.get("kind") != "benchmark-gate-outputs":
            raise ValueError("gate artifact manifest schema differs")
        metadata = manifest["metadata"]
        parity = result["parity"] if label is None else controls[label]["parity"]
        warning_roles = ["astropy", "rastropy"] if label is None else ["astropy", "control"]
        expected_warnings = [list(value) for value in parity["warnings"]]
        if (
            metadata.get("case") != result["case"]
            or metadata.get("tier") != result["tier"]
            or metadata.get("seed") != args.seed
            or metadata.get("elements") != result["elements"]
            or metadata.get("fixture") != result.get("fixture")
            or metadata.get("control_label") != label
            or metadata.get("rtol") != result["parity"]["rtol"]
            or metadata.get("atol") != result["parity"]["atol"]
            or metadata.get("warnings") != {role: expected_warnings for role in warning_roles}
        ):
            raise ValueError("gate artifact case, fixture or comparison metadata differs")
        expected_roles = ["astropy", "rastropy"] if label is None else ["astropy", "control"]
        if list(manifest["outputs"]) != expected_roles:
            raise ValueError("gate artifact output roles differ")
        referenced = set()

        def visit(node):
            if type(node) is not dict:
                raise ValueError("invalid gate artifact output node")
            kind, class_name = node.get("kind"), node.get("class")
            if kind == "container":
                if class_name not in {"builtins.tuple", "builtins.list", "builtins.dict"}:
                    raise ValueError("unsupported gate artifact container class")
                children = node["items"]
                if type(children) is not (dict if class_name == "builtins.dict" else list):
                    raise ValueError("gate artifact container shape differs")
                for child in children.values() if type(children) is dict else children:
                    visit(child)
            elif kind == "numeric_table":
                if (
                    class_name not in {"astropy.table.table.Table", "rastropy.table.Table"}
                    or type(node.get("masked")) is not bool
                    or type(node.get("meta")) is not dict
                    or type(node.get("columns")) is not list
                ):
                    raise ValueError("invalid numeric table descriptor")
                names = set()
                rows = None
                for col in node["columns"]:
                    fields = {"name", "class", "meta", "description", "unit", "format", "data"}
                    if type(col) is not dict or type(col.get("name")) is not str:
                        raise ValueError("invalid numeric column name")
                    masked = col.get("class") == "astropy.table.column.MaskedColumn"
                    if masked:
                        fields.update(("mask", "fill_value", "hardmask"))
                    elif col.get("class") != "astropy.table.column.Column":
                        raise ValueError("unsupported numeric column class")
                    if set(col) != fields or col["name"] in names or type(col["meta"]) is not dict:
                        raise ValueError("invalid numeric column descriptor")
                    names.add(col["name"])
                    for key in ("data", "mask", "fill_value") if masked else ("data",):
                        part = col[key]
                        visit(part)
                        if part["kind"] != "array" or part["class"] != "numpy.ndarray":
                            raise ValueError("numeric column storage requires an array")
                    shape = col["data"]["shape"]
                    if not shape or (rows is not None and rows != shape[0]):
                        raise ValueError("numeric column length mismatch")
                    rows = shape[0]
                    if masked and (
                        type(col["hardmask"]) is not bool
                        or col["mask"]["shape"] != shape
                        or col["mask"]["dtype"] != "|b1"
                        or col["fill_value"]["shape"] != []
                    ):
                        raise ValueError("invalid numeric column mask or fill value")
            elif kind in {"array", "numpy_scalar"} or (kind == "python_scalar" and "blob" in node):
                if kind == "array" and class_name not in {
                    "numpy.ndarray",
                    "astropy.units.quantity.Quantity",
                    "astropy.coordinates.angles.core.Angle",
                    "astropy.coordinates.distances.Distance",
                }:
                    raise ValueError("unsupported gate artifact array class")
                if kind == "numpy_scalar" and (
                    type(class_name) is not str or not class_name.startswith("numpy.")
                ):
                    raise ValueError("unsupported gate artifact scalar class")
                if kind == "python_scalar" and class_name not in {
                    "builtins.float",
                    "builtins.complex",
                }:
                    raise ValueError("unsupported gate artifact Python scalar")
                if (
                    type(node.get("dtype")) is not str
                    or type(node.get("shape")) is not list
                    or any(type(size) is not int or size < 0 for size in node["shape"])
                    or type(node.get("blob")) is not str
                ):
                    raise ValueError("gate artifact numeric descriptor is missing")
                if kind == "array" and "unit" not in node:
                    raise ValueError("gate artifact array unit descriptor is missing")
                referenced.add(node["blob"])
            elif (
                kind != "python_scalar"
                or "value" not in node
                or class_name
                not in {"builtins.NoneType", "builtins.str", "builtins.bool", "builtins.int"}
            ):
                raise ValueError("gate artifact numerical output is unbound")

        for node in manifest["outputs"].values():
            visit(node)
        if referenced != set(manifest["blobs"]):
            raise ValueError("gate artifact blob references differ from the manifest")
        for identity in ("source", "runtime", "inputs"):
            expected_identity = getattr(args, f"expected_{identity}_sha256")
            if (
                metadata[identity + "_sha256"] != expected_identity
                or result.get(identity + "_sha256") != expected_identity
            ):
                raise ValueError("gate artifact identity differs from the worker")
        for key, blob in manifest["blobs"].items():
            if (
                key != blob["sha256"]
                or blob.get("format") != "npy"
                or blob.get("allow_pickle") is not False
            ):
                raise ValueError("gate artifact blob key or format differs")
            blob_path = (path.parent / blob["path"]).resolve()
            if not blob_path.is_relative_to(path.parent.resolve()):
                raise ValueError("gate artifact blob is outside its manifest directory")
            body = blob_path.read_bytes()
            if len(body) != blob["bytes"] or hashlib.sha256(body).hexdigest() != blob["sha256"]:
                raise ValueError("gate artifact numerical blob changed")


def _check_validation_only_result(result):
    if result.get("performance_measured") is not False:
        raise ValueError("gate-only worker returned a performance claim")

    def visit(value):
        if type(value) is dict:
            for key, child in value.items():
                if (
                    key.startswith(
                        ("speedup", "aa_", "timing", "rastropy_speedup", "rastropy_vs_control")
                    )
                    or key == "performance_verdict"
                    or (key == "performance_measured" and child is not False)
                ):
                    raise ValueError("gate-only worker returned performance claims")
                visit(child)
        elif type(value) is list:
            for child in value:
                visit(child)

    # Scientific fixture data can legitimately name a physical time column;
    # qualification fields live in the result and algorithm-control envelopes.
    visit({key: value for key, value in result.items() if key != "fixture"})


def _estimate(
    case,
    tier,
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
):
    n, side, kernel = TIERS[tier]
    n = rows if rows is not None else n
    side = image_side if image_side is not None else side
    kernel = kernel_width if kernel_width is not None else kernel
    image_shape = (side, side)
    image_case = case.startswith("image") or case == "imaging_pipeline"
    observed_bytes = 0
    clipping_case = case in CLASS_CASES or case in PHOTO_CASES
    if image_fits and (image_case or case == "fits_io" or clipping_case):
        from astropy.io import fits

        header = fits.getheader(image_fits, 0)
        if header.get("NAXIS") != 2:
            raise ValueError("image FITS primary HDU must contain a 2D image")
        image_shape = (header["NAXIS2"], header["NAXIS1"])
        observed_bytes = math.prod(image_shape) * abs(header["BITPIX"]) // 8
    if case in CCD_CASES:
        return ccd_estimate(case, tier)
    if case in SPECTRA:
        return spectroscopy_estimate(case, tier)
    if case in GAUSSIANS:
        return gaussian_estimate(case, tier)
    if case in SYSTEM_CASES:
        return estimate_system(case, tier)
    if case == MODEL_GRID:
        return estimate_grid(tier)
    if catalog_fits and case.startswith("cosmology"):
        n, observed_bytes = catalog_layout(catalog_fits)
    if case == "image_psf_broad" and kernel_width is None:
        kernel = 33 if tier == "smoke" else 257
    memory = n * 160 / 2**20 + 160
    if case == TIME_INPUT:
        return estimate_time_input(tier)
    if case in BLOCK_CASES:
        return estimate_blocks(image_shape)
    if case in BATCH_CASES:
        return estimate_batch(case, tier)
    if case in MATCH_CASES:
        return estimate_match(case, tier)
    if case in TEXT_CASES:
        return estimate_text(case, tier)
    if case in QUANTITY_CASES:
        return estimate_quantities(case, tier)
    if case in READ_CASES:
        return estimate_read(case, tier)
    if case in SEARCH_CASES:
        return estimate_search(case, tier)
    if case in KEPLER_CASES:
        return 768, False
    if clipping_case or case in FLUX_CASES:
        if image_fits:
            n = math.prod(image_shape)
        return 320 + (n * 192 + observed_bytes) / 2**20, n > 10_000_000
    if case in ("transit_search", "transit_search_snr"):
        samples, trials = TRANSIT_GRIDS[tier]
        n = samples if rows is None else rows
        return 200 + n * 160 / 2**20, n * trials >= 1_000_000_000
    if case.startswith("time_"):
        # Materialized UTF-32 strings, ERFA fields, dual JDs, owned Rust fields
        # and parity outputs may coexist. This is not streaming formatting.
        memory = n * 640 / 2**20 + 160
        if case == "time_datetime64":
            # Reference still constructs Unicode before returning datetime64;
            # candidate now materializes only ERFA fields and integer counts.
            memory = n * 384 / 2**20 + 160
    grouped_case = (
        case.startswith("grouped_")
        or case.startswith("epoch_catalog")
        or case in {"table_group_multi", "table_unique_multi"}
    )
    if grouped_case and photometry_archive is not None:
        from .photometry import photometry_layout

        layout = photometry_layout(photometry_archive)
        n, observed_bytes = layout["rows_upper_bound"], layout["file_bytes"]
    if grouped_case:
        bytes_per_row = (
            512 if case.endswith("_string") else 256 if case.startswith("epoch_catalog") else 192
        )
        memory = n * bytes_per_row / 2**20 + 160
        if photometry_archive is not None:
            memory = n * 512 / 2**20 + 160
    if case.startswith("table_") and not (grouped_case and photometry_archive is not None):
        memory = n * 384 / 2**20 + 160
    if case in JOIN_CASES and not case.startswith("ztf_"):
        # n is rows PER SIDE. Encoded/structured keys, owned Rust copies,
        # union/searchsorted controls and complete parity outputs can coexist.
        # These controlled fixtures have fixed-width columns and at most 2*n
        # output rows. Allow 512/1024 bytes per row PER SIDE for the two/eight
        # key cases, including a retained reference result during parity. This
        # is a conservative allocation estimate, not a process-RSS guarantee.
        per_side_row = 1024 if case == "table_join_multi_eight" else 512
        memory = n * per_side_row / 2**20 + 256
    if case in LINEAR_JOIN_CASES and not case.startswith("ztf_"):
        memory = estimate_linear_join(case, n)
    if case == "survey_catalog":
        memory = n * 1024 / 2**20 + 160
    event_case = case in {"bayesian_events", "histogram_blocks", "histogram_blocks_edges"}
    if event_case:
        n = EVENT_ROWS[tier] if rows is None else rows
        memory = n * 256 / 2**20 + 160
    if image_case:
        # Conservative complex FFT + scratch + input + output estimate.
        bytes_per_pixel = 320 if case == "imaging_pipeline" else 192
        memory = (
            math.prod(length + kernel for length in image_shape) * bytes_per_pixel / 2**20 + 160
        )
    if case == "fits_io":
        memory = math.prod(image_shape) * 48 / 2**20 + 160
    memory += observed_bytes / 2**20
    expensive = (
        (image_case and math.prod(image_shape) * kernel**2 > 2e10)
        or (case in INVERSE_CASES and n >= 100_000)
        or (case.startswith("cosmology") and n >= 1_000_000)
        or (event_case and n >= 20_000)
    )
    if case.startswith("grouped_") or case.startswith("epoch_catalog"):
        epochs = GROUP_EPOCHS[tier] if epochs_per_source is None else epochs_per_source
        if photometry_archive is not None:
            approximate_callbacks = (
                2 * layout["source_count"] * (5 if photometry_band == "all" else 1)
            )
        else:
            approximate_callbacks = 2 * math.ceil(n / epochs)
            if group_distribution == "geometric":
                approximate_callbacks *= 2
        if case.startswith("epoch_catalog"):
            approximate_callbacks *= 2
        expensive |= approximate_callbacks > 200_000
    if case.startswith("ztf_"):
        if ztf_parquet is None:
            raise ValueError("observed ZTF cases require --ztf-parquet")
        from .ztf import ztf_layout

        layout = ztf_layout(ztf_parquet, row_groups=ztf_row_groups)
        # Bound selected eager table/sort/snapshot outputs by all raw points,
        # plus bounded batch/Arrow working storage. Quality cannot increase N.
        memory = (
            256
            + layout["raw_observations"] * 200 / 2**20
            + layout["max_flat_batch_bytes_upper_bound"] / 2**20
            + layout["max_row_group_uncompressed_bytes"] / 2**20
        )
        expensive = case.startswith("ztf_catalog") and 4 * layout["object_rows"] > 200_000
        if case in {"ztf_object_join", "ztf_object_join_io"}:
            # Object-grain scalar projection: do not size or allocate fixtures
            # from raw lightcurve counts, synthetic tier or --rows. Retaining
            # the bounded row-group payload allowance is conservative even
            # though only scalar chunks are actually projected.
            memory = (
                256
                + layout["object_rows"] * 1024 / 2**20
                + layout["max_row_group_objects"] * 128 / 2**20
                + layout["max_row_group_uncompressed_bytes"] / 2**20
            )
            expensive = False
    if case in LINEAR_JOIN_CASES and case.startswith("ztf_"):
        memory = estimate_linear_join(case, n, layout)
        expensive = False
    return memory, expensive


def main():
    _validation_runtime()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tier", choices=TIERS, default="medium")
    parser.add_argument(
        "--cases",
        nargs="+",
        choices=CASES
        | PHOTO_CASES
        | KEPLER_CASES
        | {TIME_INPUT: "Read NumPy timestamps"}
        | {MODEL_GRID: GRID_DESCRIPTION}
        | SYSTEM_CASES
        | GAUSSIANS
        | CCD_CASES
        | SPECTRA
        | BLOCK_CASES
        | BATCH_CASES
        | MATCH_CASES
        | SEARCH_CASES
        | READ_CASES
        | QUANTITY_CASES
        | TEXT_CASES,
        default=list(CASES),
    )
    parser.add_argument("--seed", type=int, default=20261206)
    parser.add_argument("--repeats", type=int, default=7)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--rows", type=int, help="Override synthetic catalog/light-curve row count")
    parser.add_argument("--image-side", type=int, help="Override synthetic square image side")
    parser.add_argument(
        "--epochs-per-source",
        type=int,
        help="Override grouped synthetic cadence (actual group counts recorded)",
    )
    parser.add_argument(
        "--group-distribution", choices=["balanced", "geometric"], default="balanced"
    )
    parser.add_argument(
        "--kernel-width", type=int, help="Override odd square convolution kernel width"
    )
    parser.add_argument("--output", type=Path, default=Path("benchmark-results/results.json"))
    parser.add_argument(
        "--events-dir",
        type=Path,
        help="Optional incremental JSONL journals; case/tier directories must be empty",
    )
    parser.add_argument(
        "--parity-artifacts-dir",
        type=Path,
        help="Optional fresh numeric gate-output artifacts; unsupported output types fail closed",
    )
    parser.add_argument(
        "--gate-only",
        action="store_true",
        help="Validate complete outputs without warmups or timed samples; no speed qualification",
    )
    parser.add_argument("--timeout", type=float, default=600)
    parser.add_argument("--max-memory-mib", type=float, default=2048)
    parser.add_argument("--allow-expensive", action="store_true")
    parser.add_argument(
        "--memory", action="store_true", help="Measure each backend in separate process"
    )
    parser.add_argument("--image-fits", type=Path)
    parser.add_argument(
        "--kepler-dir", type=Path, help="Directory with all 17 Kepler-69 long cadence products"
    )
    parser.add_argument("--sdss-dr7", type=Path, help="Pinned SDSS DR7 quasar catalogue (.dat.gz)")
    parser.add_argument("--photutils-guide", type=Path, help="Pinned Photutils aperture.rst")
    parser.add_argument("--ccdproc-guide", type=Path, help="Pinned CCDProc reduction_toolbox.rst")
    parser.add_argument("--specutils-guide", type=Path, help="Specutils 2.5.0 docs/index.rst")
    parser.add_argument("--sdss-spectrum", type=Path, help="SDSS spec-1323-52797-0012.fits")
    parser.add_argument("--solar-atlas", type=Path, help="IAG solar_atlas_V1_405-1065 text")
    parser.add_argument("--catalog-fits", type=Path, help="HDU1 table with column 'z'")
    parser.add_argument(
        "--photometry-archive",
        type=Path,
        help="Local Sesar-style epoch photometry tar archive (all selected records)",
    )
    parser.add_argument("--photometry-band", choices=["g", "all"], default="g")
    parser.add_argument(
        "--ztf-parquet", type=Path, help="Local observed ZTF DR24 nested Parquet file"
    )
    parser.add_argument(
        "--ztf-row-groups",
        nargs="+",
        type=int,
        help="Whole original row groups, strictly increasing; default all",
    )
    parser.add_argument(
        "--ztf-batch-objects",
        type=int,
        default=65536,
        help="Whole objects per nested ZTF reader batch, 1..65536; default 65536; no row selection",
    )
    parser.add_argument(
        "--worker",
        choices=CASES
        | PHOTO_CASES
        | KEPLER_CASES
        | {TIME_INPUT: "Read NumPy timestamps"}
        | {MODEL_GRID: GRID_DESCRIPTION}
        | SYSTEM_CASES
        | GAUSSIANS
        | CCD_CASES
        | SPECTRA
        | BLOCK_CASES
        | BATCH_CASES
        | MATCH_CASES
        | SEARCH_CASES
        | READ_CASES
        | QUANTITY_CASES
        | TEXT_CASES,
        help=argparse.SUPPRESS,
    )
    parser.add_argument("--memory-backend", choices=["astropy", "rastropy"], help=argparse.SUPPRESS)
    parser.add_argument("--expected-source-sha256", help=argparse.SUPPRESS)
    parser.add_argument("--expected-runtime-sha256", help=argparse.SUPPRESS)
    parser.add_argument("--expected-inputs-sha256", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.gate_only and (args.memory or args.memory_backend):
        parser.error("gate-only does not run memory-only workers")
    if args.ztf_parquet and args.photometry_archive:
        parser.error("ZTF and Sesar photometry inputs are mutually exclusive")
    if args.ztf_row_groups is not None and args.ztf_parquet is None:
        parser.error("ztf-row-groups requires ztf-parquet")
    if not 1 <= args.ztf_batch_objects <= 65536:
        parser.error("ztf-batch-objects must be an integer in [1, 65536]")
    if args.ztf_batch_objects != 65536:
        if args.ztf_parquet is None:
            parser.error("nondefault ztf-batch-objects requires ztf-parquet")
        if any(
            case in {"ztf_object_join", "ztf_object_join_io"}
            for case in ([args.worker] if args.worker else args.cases)
        ):
            parser.error("ztf-batch-objects does not apply to scalar-only ZTF object joins")
    if (
        args.repeats < 1
        or args.warmups < 0
        or not math.isfinite(args.timeout)
        or not math.isfinite(args.max_memory_mib)
        or args.timeout <= 0
        or args.max_memory_mib <= 0
    ):
        parser.error("positive repeats/timeout/memory budget and nonnegative warmups required")
    import numpy as np

    # Reject impossible NumPy float64 buffers before allocation, including
    # shape products that fit a Python integer but exceed an np.intp byte size.
    maximum_elements = np.iinfo(np.intp).max // np.dtype("float64").itemsize
    if any(
        value is not None and (value <= 0 or value > maximum_elements)
        for value in (args.rows, args.image_side, args.kernel_width, args.epochs_per_source)
    ):
        parser.error("size overrides must be positive and fit NumPy's address space")
    if any(
        value is not None and value * value > maximum_elements
        for value in (args.image_side, args.kernel_width)
    ):
        parser.error("square image/kernel size exceeds NumPy's address space")
    if args.kernel_width is not None and args.kernel_width % 2 == 0:
        parser.error("kernel-width must be odd")
    if args.epochs_per_source is not None and args.epochs_per_source > 1_000_000:
        parser.error("epochs-per-source must not exceed 1,000,000")
    if args.worker:
        print(json.dumps(worker(args)))
        return
    metadata = _metadata(args)
    if args.events_dir is not None:
        metadata["events_dir"] = str(args.events_dir.resolve())
    if args.parity_artifacts_dir is not None:
        metadata["parity_artifacts_dir"] = str(args.parity_artifacts_dir.resolve())
    if args.gate_only:
        metadata["gate_only"] = True
    args.expected_source_sha256 = metadata.get("source_sha256") or source_digest()
    args.expected_runtime_sha256 = metadata.get("runtime_sha256") or _check_runtime()
    args.expected_inputs_sha256 = metadata.get("inputs_sha256") or _check_inputs(args)
    results = []
    failed = False
    for case in args.cases:
        case_journal = None
        case_events_dir = None
        event_journals = {}
        active_backend = None
        active_events_path = None
        case_artifacts_dir = (
            args.parity_artifacts_dir.resolve() / case / args.tier
            if args.parity_artifacts_dir is not None
            else None
        )
        try:
            if args.events_dir is not None:
                case_events_dir = args.events_dir.resolve() / case / args.tier
                case_journal = _EventJournal(case_events_dir)
                event_journals["coordinator"] = str(case_journal.path)
                case_journal.emit(
                    "case_started",
                    case=case,
                    tier=args.tier,
                    source_sha256=args.expected_source_sha256,
                    runtime_sha256=args.expected_runtime_sha256,
                    inputs_sha256=args.expected_inputs_sha256,
                )
            missing_ztf = case.startswith("ztf_") and args.ztf_parquet is None
            unavailable = None if missing_ztf else _unavailable_runtime(case)
            if case == LFC_FRAME and args.tier not in LFC_SHAPES:
                unavailable = "tier exceeds one observed LFC frame, no synthetic expansion"
            if case in (SOLAR_FIT, SOLAR_JAC) and args.tier not in SOLAR_SIZES:
                unavailable = "tier exceeds the observed solar atlas, no synthetic expansion"
            if missing_ztf or unavailable:
                memory, expensive = 0, False
            else:
                memory, expensive = _estimate(
                    case,
                    args.tier,
                    args.image_fits,
                    args.catalog_fits,
                    args.rows,
                    args.image_side,
                    args.kernel_width,
                    args.epochs_per_source,
                    args.group_distribution,
                    args.photometry_archive,
                    args.photometry_band,
                    args.ztf_parquet,
                    args.ztf_row_groups,
                )
            reason = (
                "requires --ztf-parquet observed input; no synthetic substitution"
                if missing_ztf
                else unavailable
                if unavailable
                else f"estimated {memory:.0f} MiB exceeds memory budget"
                if memory > args.max_memory_mib
                else "requires --allow-expensive for full Astropy baseline"
                if expensive and not args.allow_expensive
                else None
            )
            if reason:
                result = {"case": case, "tier": args.tier, "status": "skipped", "reason": reason}
            else:
                timing_events_dir = case_events_dir / "timing" if case_events_dir else None
                if timing_events_dir is not None:
                    active_backend = "paired"
                    active_events_path = timing_events_dir / "events.jsonl"
                    event_journals["timing"] = str(active_events_path)
                    case_journal.emit(
                        "worker_launch_started",
                        backend=active_backend,
                        events_path=str(active_events_path),
                    )
                output = subprocess.run(
                    _worker_cmd(
                        args,
                        case,
                        args.tier,
                        events_dir=timing_events_dir,
                        parity_artifacts_dir=case_artifacts_dir,
                    ),
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=args.timeout,
                )
                result = json.loads(output.stdout)
                if (
                    not isinstance(result, dict)
                    or result.get("status") != ("validated" if args.gate_only else "passed")
                    or result.get("case") != case
                    or result.get("tier") != args.tier
                ):
                    raise ValueError("worker returned an invalid result schema")
                if args.gate_only:
                    _check_validation_only_result(result)
                if active_events_path is not None:
                    _check_completed_journal(active_events_path, args, case, args.tier)
                    case_journal.emit("worker_accepted", backend=active_backend)
                if case_artifacts_dir is not None:
                    _check_gate_artifacts(result, case_artifacts_dir, args)
                if args.memory:
                    result["memory"] = {}
                    for backend in ("astropy", "rastropy"):
                        memory_events_dir = (
                            case_events_dir / ("memory-" + backend) if case_events_dir else None
                        )
                        if memory_events_dir is not None:
                            active_backend = backend
                            active_events_path = memory_events_dir / "events.jsonl"
                            event_journals["memory:" + backend] = str(active_events_path)
                            case_journal.emit(
                                "worker_launch_started",
                                backend=active_backend,
                                events_path=str(active_events_path),
                            )
                        measured = subprocess.run(
                            _worker_cmd(
                                args, case, args.tier, backend, events_dir=memory_events_dir
                            ),
                            check=True,
                            capture_output=True,
                            text=True,
                            timeout=args.timeout,
                        )
                        result["memory"][backend] = json.loads(measured.stdout)
                        if active_events_path is not None:
                            _check_completed_journal(
                                active_events_path, args, case, args.tier, backend
                            )
                            case_journal.emit("worker_accepted", backend=active_backend)
            _event(case_journal, "case_completed", status=result["status"])
        except (subprocess.SubprocessError, ValueError, OSError, KeyError, TypeError) as exc:
            failed = True
            stderr = getattr(exc, "stderr", "")
            if isinstance(stderr, bytes):
                stderr = stderr.decode(errors="replace")
            result = {
                "case": case,
                "tier": args.tier,
                "status": "failed",
                "error": str(exc),
                "stderr": stderr,
            }
            _event(
                case_journal,
                "case_failed",
                backend=active_backend,
                events_path=str(active_events_path) if active_events_path else None,
                exception_type=type(exc).__name__,
                error=str(exc),
                stderr=stderr,
            )
        finally:
            if case_journal is not None:
                case_journal.close()
        if case_events_dir is not None:
            result["events_dir"] = str(case_events_dir)
            result["event_journals"] = event_journals
        if case_artifacts_dir is not None:
            result["parity_artifacts_dir"] = str(case_artifacts_dir)
        results.append(result)
        print(
            f"{case}: {result['status']}"
            + (f" ({result['speedup']:.2f}x)" if "speedup" in result else ""),
            flush=True,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps({"schema_version": 1, "metadata": metadata, "results": results}, indent=2)
            + "\n"
        )
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
