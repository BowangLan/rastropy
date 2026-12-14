"""Checks that invalid comparisons cannot turn into publishable speedups."""

import gc
import inspect
import json
import subprocess
import sys
import warnings
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

import astropy.units as u
import numpy as np
import pytest
from astropy.coordinates import Angle
from astropy.io import fits
from astropy.table import Table

from benchmarks import run
from benchmarks.workloads import Workload, build
from rastropy.stats import _mad_status174


def args(**overrides):
    values = dict(
        worker="units",
        tier="smoke",
        seed=319,
        repeats=3,
        warmups=0,
        image_fits=None,
        catalog_fits=None,
        memory_backend=None,
    )
    values.update(overrides)
    return Namespace(**values)


@pytest.mark.parametrize(
    "actual,expected",
    [
        (np.ones(3, dtype=np.float32), np.ones(3, dtype=np.float64)),
        (np.ones((3, 1)), np.ones(3)),
        (np.ones(3) * u.m, np.ones(3) * u.s),
        (np.ones(3) * u.m, np.ones(3)),
        (np.ones(3), np.ones(3) * u.m),
        (np.ma.array([1.0, 2.0], mask=[False, True]), np.array([1.0, 2.0])),
        (np.array([1.0, 2.0]), np.ma.array([1.0, 2.0], mask=[False, False])),
        (np.ma.array([1.0, 2.0], mask=[True, False]), np.ma.array([1.0, 2.0], mask=[False, True])),
        (np.array([1.0, np.nan]), np.array([1.0, 2.0])),
        (np.array([1.0, 2.1]), np.array([1.0, 2.0])),
    ],
)
def test_parity_gate_rejects_observable_mismatch(actual, expected):
    with pytest.raises(AssertionError):
        run.assert_parity(actual, expected, rtol=1e-12, atol=1e-12)


@pytest.mark.parametrize("difference", ["unit", "metadata", "column_metadata", "column_names"])
def test_table_metadata_is_part_of_parity(difference):
    expected = Table({"flux": [1.0, 2.0]})
    expected["flux"].unit = u.Jy
    actual = expected.copy()
    if difference == "unit":
        actual["flux"].unit = u.mJy
    elif difference == "metadata":
        actual.meta["origin"] = "different-catalog"
    elif difference == "column_metadata":
        actual["flux"].meta["calibration"] = "different"
    else:
        actual.rename_column("flux", "other")
    with pytest.raises(AssertionError):
        run.assert_parity(actual, expected, 1e-12, 1e-12)


def test_parity_accepts_equal_nan_and_nonnumeric_catalog_fields():
    expected = Table({"source": ["A", "B"], "flux": [1.0, np.nan]})
    run.assert_parity(expected.copy(), expected, 1e-12, 1e-12)


def test_failed_parity_prevents_any_timing(monkeypatch):
    workload = Workload("units", lambda: np.array([1.0]), lambda: np.array([2.0]), 1)
    monkeypatch.setattr(run, "build", lambda *a: workload)
    timed = []
    monkeypatch.setattr(run, "_sample", lambda call: timed.append(call))
    with pytest.raises(AssertionError):
        run.worker(args())
    assert timed == []


def test_warning_mismatch_prevents_any_timing(monkeypatch):
    def candidate():
        warnings.warn("candidate-only warning", RuntimeWarning, stacklevel=2)
        return np.array([1.0])

    workload = Workload("units", lambda: np.array([1.0]), candidate, 1)
    monkeypatch.setattr(run, "build", lambda *a: workload)
    timed = []
    monkeypatch.setattr(run, "_sample", lambda call: timed.append(call))
    with pytest.raises(AssertionError):
        run.worker(args())
    assert timed == []


def test_worker_records_raw_samples_aa_control_and_weak_evidence():
    result = run.worker(args(repeats=2))
    assert result["validation_runtime"] == run._validation_runtime()
    assert result["status"] == "passed"
    assert result["parity"]["status"] == "passed_on_benchmark_input"
    assert result["performance_verdict"] == "inconclusive"
    assert result["forwarded_astropy"]
    assert set(result["timings"]) == {"astropy", "astropy_control", "rastropy"}
    for timing in result["timings"].values():
        assert len(timing["seconds"]) == 2
        assert all(sample > 0 for sample in timing["seconds"])
        assert timing["min_seconds"] <= timing["median_seconds"] <= timing["p95_seconds"]
    low, high = result["speedup_bootstrap_95_interval"]
    assert 0 < low <= high
    assert result["speedup"] > 0 and result["aa_ratio"] > 0


@pytest.mark.parametrize("enabled", [True, False])
def test_sample_restores_gc_on_workload_failure(enabled):
    old = gc.isenabled()
    (gc.enable if enabled else gc.disable)()
    try:

        def broken():
            raise RuntimeError("measurement failed")

        with pytest.raises(RuntimeError, match="measurement failed"):
            run._sample(broken)
        assert gc.isenabled() is enabled
    finally:
        (gc.enable if old else gc.disable)()


@pytest.mark.parametrize(
    "option,value",
    [
        ("--repeats", "0"),
        ("--warmups", "-1"),
        ("--timeout", "nan"),
        ("--timeout", "inf"),
        ("--max-memory-mib", "nan"),
        ("--max-memory-mib", "-1"),
    ],
)
def test_invalid_controls_rejected_before_work(monkeypatch, option, value):
    monkeypatch.setattr(sys, "argv", ["benchmark", option, value])
    with pytest.raises(SystemExit) as error:
        run.main()
    assert error.value.code == 2


def invoke_main(monkeypatch, tmp_path, *options):
    destination = tmp_path / "result.json"
    monkeypatch.setattr(run, "_metadata", lambda a: {"test": True})
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "benchmark",
            "--cases",
            "units",
            "--tier",
            "smoke",
            "--output",
            str(destination),
            *options,
        ],
    )
    return destination


def test_memory_skip_writes_reason_without_launch(monkeypatch, tmp_path):
    destination = invoke_main(monkeypatch, tmp_path, "--max-memory-mib", "1")
    launched = []
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: launched.append(a))
    run.main()
    payload = json.loads(destination.read_text())
    assert payload["schema_version"] == 1
    assert payload["metadata"] == {"test": True}
    result = payload["results"][0]
    assert result["status"] == "skipped" and "memory budget" in result["reason"]
    assert "speedup" not in result and not launched


@pytest.mark.parametrize("failure", ["timeout", "exit", "invalid_json"])
def test_worker_failure_recorded_and_cli_fails(monkeypatch, tmp_path, failure):
    destination = invoke_main(monkeypatch, tmp_path)

    def failed_process(*a, **k):
        if failure == "timeout":
            raise subprocess.TimeoutExpired("worker", 1, stderr=b"partial worker diagnostics")
        if failure == "exit":
            raise subprocess.CalledProcessError(1, "worker", stderr="parity failure")
        return SimpleNamespace(stdout="not JSON")

    monkeypatch.setattr(subprocess, "run", failed_process)
    with pytest.raises(SystemExit) as error:
        run.main()
    assert error.value.code == 1
    result = json.loads(destination.read_text())["results"][0]
    assert result["status"] == "failed" and result["error"]
    assert "speedup" not in result


def test_memory_backends_are_measured_in_distinct_workers(monkeypatch, tmp_path):
    destination = invoke_main(monkeypatch, tmp_path, "--memory")
    launches = []

    def worker_process(cmd, **kwargs):
        launches.append(cmd)
        if "--memory-backend" in cmd:
            return SimpleNamespace(stdout=json.dumps({"peak_rss_mib": 100}))
        return SimpleNamespace(
            stdout=json.dumps({"case": "units", "tier": "smoke", "status": "passed"})
        )

    monkeypatch.setattr(subprocess, "run", worker_process)
    run.main()
    memory = json.loads(destination.read_text())["results"][0]["memory"]
    assert set(memory) == {"astropy", "rastropy"}
    assert len(launches) == 3
    assert "--memory-backend" not in launches[0]
    assert launches[1][launches[1].index("--memory-backend") + 1] == "astropy"
    assert launches[2][launches[2].index("--memory-backend") + 1] == "rastropy"


def test_estimate_accounts_for_observed_image_dimensions(tmp_path):
    path = tmp_path / "observed.fits"
    fits.writeto(path, np.zeros((1024, 1400), dtype=np.float64))
    synthetic, _ = run._estimate("image_psf", "smoke")
    observed, _ = run._estimate("image_psf", "smoke", image_fits=path)
    assert observed > synthetic * 2


def test_estimate_accounts_for_observed_catalog_rows(tmp_path):
    path = tmp_path / "observed.fits"
    Table({"z": np.linspace(0, 1, 100_000)}).write(path)
    synthetic, _ = run._estimate("cosmology_distance", "smoke")
    observed, _ = run._estimate("cosmology_distance", "smoke", catalog_fits=path)
    assert observed > synthetic + 10


def test_fits_fixture_remains_live_for_both_backends():
    workload = build("fits_io", "smoke", 37)
    directory = Path(workload.resources.name)
    try:
        assert directory.is_dir()
        expected = workload.reference()
        actual = workload.candidate()
        run.assert_parity(actual, expected, 0, 0)
    finally:
        workload.resources.cleanup()
    assert not directory.exists()


def test_seeded_fixtures_are_reproducible_and_report_global_mad_dispatch():
    first = build("robust_mad", "smoke", 991)
    second = build("robust_mad", "smoke", 991)
    assert first.reference() == second.reference()
    result = run.worker(args(worker="robust_mad", repeats=1, seed=991))
    expected = "rust" if _mad_status174._SOURCE_READY else "astropy"
    assert result["status"] == "passed"
    assert {item["backend"] for item in result["dispatch"]} == {expected}
    assert not result["forwarded_astropy"]  # Both guarded routes emit a dispatch event.


def test_same_warning_name_in_different_modules_is_not_parity(monkeypatch):
    ref_warning = type("DataWarning", (UserWarning,), {"__module__": "reference"})
    fast_warning = type("DataWarning", (UserWarning,), {"__module__": "candidate"})

    def emit(category):
        warnings.warn("same text", category, stacklevel=2)
        return np.array([1.0])

    workload = Workload("units", lambda: emit(ref_warning), lambda: emit(fast_warning), 1)
    monkeypatch.setattr(run, "build", lambda *a: workload)
    with pytest.raises(AssertionError):
        run.worker(args())


@pytest.mark.parametrize(
    "case,backend", [("cosmology_distance", "rust"), ("cosmology_highz", "astropy")]
)
def test_cosmology_workloads_measure_the_intended_backend(case, backend):
    result = run.worker(args(worker=case, repeats=1))
    assert result["status"] == "passed"
    assert result["dispatch"]
    assert {item["backend"] for item in result["dispatch"]} == {backend}


def test_vector_redshift_catalog_rejected_before_allocation(tmp_path):
    path = tmp_path / "vector.fits"
    Table({"z": np.ones((4, 2))}).write(path)
    with pytest.raises(ValueError, match="scalar numeric"):
        run._estimate("cosmology_distance", "smoke", catalog_fits=path)
    with pytest.raises(ValueError, match="scalar numeric"):
        build("cosmology_distance", "smoke", catalog_fits=path)


def test_observed_fits_reports_actual_elements(tmp_path):
    path = tmp_path / "image.fits"
    fits.writeto(path, np.ones((10, 11)), checksum=True)
    workload = build("fits_io", "super", image_fits=path)
    assert workload.elements == 110
    assert workload.resources is None
    run.assert_parity(workload.candidate(), workload.reference(), 0, 0)


def test_metadata_records_build_and_reconstructable_source_hashes(monkeypatch):
    import hashlib

    # The benchmark CLI contract requires running from the repository root.
    # Keep this independent of the wheel-validation runner working directory.
    monkeypatch.chdir(Path(run.__file__).resolve().parents[1])
    monkeypatch.setenv("NUMEXPR_NUM_THREADS", "1")
    metadata = run._metadata(args())
    assert metadata["validation_runtime"] == run._validation_runtime()
    assert metadata["thread_environment"]["NUMEXPR_NUM_THREADS"] == "1"
    hashes = metadata["source_files_sha256"]
    assert {
        "Cargo.toml",
        "Cargo.lock",
        "uv.lock",
        "benchmarks/run.py",
        "rust/src/convolution.rs",
        "src/rastropy/__init__.py",
    } <= set(hashes)
    assert all(not name.endswith(".so") for name in hashes)
    digest = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    assert digest == metadata["source_sha256"]
    assert len(metadata["native_binary_sha256"]) == 64
    assert metadata["native_build"]["profile"] in {"release", "debug"}


def test_valid_json_with_wrong_schema_is_failure(monkeypatch, tmp_path):
    destination = invoke_main(monkeypatch, tmp_path)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="[]"))
    with pytest.raises(SystemExit):
        run.main()
    result = json.loads(destination.read_text())["results"][0]
    assert result["status"] == "failed"
    assert "invalid result schema" in result["error"]


@pytest.mark.parametrize(
    "actual,expected",
    [
        ([np.array([1.0])], (np.array([1.0]),)),
        ((np.array([1.0]),), (np.array([1.0]), np.array([1.0]))),
        ({"a": 1.0, "b": 2.0}, {"b": 2.0, "a": 1.0}),
        ({"a": 1.0}, {"b": 1.0}),
        ((np.ones(2) * u.m, [np.ones(2)]), (np.ones(2) * u.s, [np.ones(2)])),
        ({"result": [np.ones(2) * u.m]}, {"result": [np.ones(2)]}),
        (np.array([complex(1.0, np.nan)]), np.array([complex(2.0, np.nan)])),
        (np.array([complex(np.nan, 1.0)]), np.array([complex(1.0, np.nan)])),
    ],
)
def test_nested_parity_rejects_changed_structure_or_leaf(actual, expected):
    with pytest.raises(AssertionError):
        run.assert_parity(actual, expected, rtol=0, atol=0)


def test_nested_units_and_scalar_stats_parity():
    expected = {
        "stats": (np.float64(1.0), np.float64(np.nan)),
        "distances": [np.arange(4.0) * u.Mpc],
    }
    actual = {"stats": (np.float64(1.0), np.float64(np.nan)), "distances": [np.arange(4.0) * u.Mpc]}
    run.assert_parity(actual, expected, rtol=0, atol=0)


@pytest.mark.parametrize(
    "speedup,interval,aa,repeats,expected",
    [
        (1.4, [0.9, 2.0], 1.0, 7, "inconclusive"),
        (0.6, [0.4, 1.1], 1.0, 7, "inconclusive"),
        (100.0, [90.0, 110.0], 1.0, 4, "inconclusive"),
        (100.0, [90.0, 110.0], 1.2, 7, "inconclusive"),
        (1.07, [1.01, 1.1], 1.04, 7, "inconclusive"),
        (1.03, [1.02, 1.04], 1.0, 7, "inconclusive"),
        (2.0, [1.0, 3.0], 1.0, 7, "inconclusive"),
        (2.0, [1.5, 3.0], 1.0, 7, "faster"),
        (0.5, [0.4, 0.7], 1.0, 7, "slower"),
    ],
)
def test_verdict_requires_ci_repeat_and_noise_evidence(speedup, interval, aa, repeats, expected):
    assert run._performance_verdict(speedup, interval, aa, repeats) == expected


def test_bootstrap_preserves_round_pairing():
    times = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]
    assert run._bootstrap_speedup(times, times, 193) == [1.0, 1.0]


@pytest.mark.parametrize(
    "option,value",
    [
        ("--rows", "0"),
        ("--rows", "-1"),
        ("--image-side", "0"),
        ("--kernel-width", "2"),
        ("--image-side", str(2**63)),
        ("--image-side", str(2**32)),
        ("--kernel-width", str(2**32 + 1)),
        ("--rows", str(2**63)),
    ],
)
def test_invalid_or_overflowing_size_overrides_rejected(monkeypatch, option, value):
    monkeypatch.setattr(sys, "argv", ["benchmark", option, value])
    with pytest.raises(SystemExit) as error:
        run.main()
    assert error.value.code == 2


def test_custom_sizes_and_revision_are_forwarded_to_all_workers():
    arguments = args(
        rows=3191, image_side=901, kernel_width=129, expected_source_sha256="frozen-code"
    )
    for backend in (None, "astropy", "rastropy"):
        command = run._worker_cmd(arguments, "image_psf", "smoke", backend)
        for option, expected in [
            ("--rows", "3191"),
            ("--image-side", "901"),
            ("--kernel-width", "129"),
            ("--expected-source-sha256", "frozen-code"),
        ]:
            assert command[command.index(option) + 1] == expected


def test_custom_sizes_affect_estimates_and_expensive_guard():
    default_memory, _ = run._estimate("image_psf", "smoke")
    memory, expensive = run._estimate("image_psf", "smoke", image_side=4096, kernel_width=257)
    assert memory > default_memory * 10 and expensive
    rows_memory, expensive_rows = run._estimate("cosmology_planck_age", "smoke", rows=100_000_000)
    assert rows_memory > 10_000 and expensive_rows
    pipeline_memory, pipeline_expensive = run._estimate(
        "imaging_pipeline", "smoke", image_side=4096, kernel_width=257
    )
    assert pipeline_memory > memory and pipeline_expensive


def test_worker_propagates_custom_sizes_to_fixture_builder(monkeypatch):
    received = []
    workload = Workload("units", lambda: np.ones(2), lambda: np.ones(2), 2)

    def builder(*arguments):
        received.append(arguments)
        return workload

    monkeypatch.setattr(run, "build", builder)
    run.worker(args(rows=234, image_side=97, kernel_width=19, repeats=1))
    assert received[0][5:8] == (234, 97, 19)
    assert received[0][8:] == (None, "balanced", None, "g", None, None, 65536, None, None)


def test_kepler_directory_reaches_timing_and_memory_workers(monkeypatch, tmp_path):
    arguments = args(worker="kepler_outliers", kepler_dir=tmp_path, repeats=1)
    for backend in (None, "astropy", "rastropy"):
        command = run._worker_cmd(arguments, "kepler_outliers", "medium", backend)
        assert command[command.index("--kepler-dir") + 1] == str(tmp_path)

    paths = []

    def builder(*values):
        paths.append(inspect.signature(build).bind(*values).arguments["kepler_dir"])
        return Workload("kepler_outliers", lambda: np.ones(2), lambda: np.ones(2), 2)

    monkeypatch.setattr(run, "build", builder)
    monkeypatch.setattr(run, "kepler_inputs", lambda path: {})
    run.worker(arguments)
    assert paths == [tmp_path]


def test_sdss_file_reaches_timing_and_memory_workers(monkeypatch, tmp_path):
    path = tmp_path / "quasars.dat.gz"
    path.write_bytes(b"file identity")
    arguments = args(worker="sky_sdss", tier="medium", sdss_dr7=path, repeats=1)
    for backend in (None, "astropy", "rastropy"):
        command = run._worker_cmd(arguments, "sky_sdss", "medium", backend)
        assert command[command.index("--sdss-dr7") + 1] == str(path)

    paths = []

    def builder(*values):
        options = inspect.signature(build).bind(*values).arguments
        paths.append((options["sdss_dr7"], options["kepler_dir"]))
        return Workload("sky_sdss", lambda: np.ones(2), lambda: np.ones(2), 2)

    monkeypatch.setattr(run, "build", builder)
    # The test double returns the correct values without a native search.
    # A timing result for this substitute must be rejected at the gate.
    with pytest.raises(RuntimeError, match="sky search requires a single accepted native dispatch"):
        run.worker(arguments)
    assert paths == [(path, None)]
    initial = run._check_inputs(arguments)
    path.write_bytes(b"changed")
    with pytest.raises(RuntimeError, match="inputs changed"):
        run._check_inputs(arguments, initial)


def test_source_digest_detects_file_changes_and_ignores_artifacts(tmp_path):
    source = tmp_path / "src" / "rastropy"
    source.mkdir(parents=True)
    code = source / "__init__.py"
    code.write_text("VALUE = 1\n")
    initial = run.source_digest(tmp_path)
    (source / "module.so").write_bytes(b"different binary")
    assert run.source_digest(tmp_path) == initial
    code.write_text("VALUE = 2\n")
    assert run.source_digest(tmp_path) != initial


def test_worker_rejects_changed_source_before_setup(monkeypatch):
    builds = []
    monkeypatch.setattr(run, "source_digest", lambda: "changed")
    monkeypatch.setattr(run, "build", lambda *a: builds.append(a))
    with pytest.raises(RuntimeError, match="source changed"):
        run.worker(args(expected_source_sha256="original"))
    assert not builds


def test_worker_rejects_source_changed_during_timing(monkeypatch):
    source_state = ["initial"]
    workload = Workload("units", lambda: np.ones(2), lambda: np.ones(2), 2)
    monkeypatch.setattr(run, "source_digest", lambda: source_state[0])
    monkeypatch.setattr(run, "build", lambda *a: workload)

    def changed_measurement(call):
        source_state[0] = "changed"
        return 0.01

    monkeypatch.setattr(run, "_sample", changed_measurement)
    with pytest.raises(RuntimeError, match="source changed"):
        run.worker(args(expected_source_sha256="initial", repeats=1))


def test_memory_worker_rejects_source_changed_during_call(monkeypatch):
    source_state = ["initial"]
    monkeypatch.setattr(run, "source_digest", lambda: source_state[0])

    def call():
        source_state[0] = "changed"
        return np.ones(2)

    monkeypatch.setattr(run, "build", lambda *a: Workload("units", call, call, 2))
    with pytest.raises(RuntimeError, match="source changed"):
        run.worker(args(expected_source_sha256="initial", memory_backend="rastropy"))


@pytest.mark.parametrize(
    "actual,expected",
    [
        (1.0, np.float64(1.0)),
        (u.Quantity([1.0, 2.0], u.rad), Angle([1.0, 2.0], u.rad)),
        (np.array([-0.0]), np.array([0.0])),
        (np.complex128(complex(0.0, -0.0)), np.complex128(complex(0.0, 0.0))),
    ],
)
def test_exact_parity_preserves_scalar_classes_angle_classes_and_zero_signs(actual, expected):
    with pytest.raises(AssertionError):
        run.assert_parity(actual, expected, 0, 0)


@pytest.mark.parametrize(
    "case",
    [
        "table",
        "table_group",
        "table_unique",
        "table_join",
        "wcs",
        "wcs_inverse",
        "time_iso",
        "time_isot",
        "time_yday",
        "time_datetime64",
        "biweight_location",
        "biweight_midvariance",
        "biweight_scale",
        "bayesian_events",
    ],
)
def test_new_workflows_preserve_strict_output_contract(case):
    rows = 10_000 if case.startswith(("table", "wcs")) else 512
    workload = build(case, "smoke", rows=rows)
    expected = workload.reference()
    actual = workload.candidate()
    run.assert_parity(actual, expected, workload.rtol, workload.atol)


def test_quadratic_events_use_separate_scale_and_cost_guard():
    from benchmarks.workloads import EVENT_ROWS

    assert EVENT_ROWS["super"] == 10_000
    assert build("bayesian_events", "smoke").elements == 256
    assert run._estimate("bayesian_events", "huge")[1]
    assert run._estimate("bayesian_events", "medium", rows=20_000)[1]


def test_materialized_time_and_table_outputs_have_specific_memory_estimates():
    assert run._estimate("time_isot", "super")[0] > 6_000
    assert run._estimate("table_join", "super")[0] > 3_000


def test_runtime_guard_rejects_binary_or_loader_changes(monkeypatch):
    monkeypatch.setattr(run, "_runtime_identity", lambda: {"binary": "initial"})
    digest = run._check_runtime()
    monkeypatch.setattr(run, "_runtime_identity", lambda: {"binary": "replaced"})
    with pytest.raises(RuntimeError, match="mixed-binary"):
        run._check_runtime(digest)


def test_worker_rejects_wrong_initial_runtime_before_build(monkeypatch):
    monkeypatch.setattr(run, "build", lambda *a: pytest.fail("must reject before fixture setup"))
    with pytest.raises(RuntimeError, match="mixed-binary"):
        run.worker(args(expected_runtime_sha256="incorrect"))


@pytest.mark.parametrize("backend", [None, "astropy"])
def test_worker_rechecks_runtime_after_measuring(monkeypatch, backend):
    calls = []

    def runtime_check(expected=None):
        calls.append(expected)
        if expected is not None:
            raise RuntimeError("runtime changed")
        return "initial"

    monkeypatch.setattr(run, "_check_runtime", runtime_check)
    with pytest.raises(RuntimeError, match="runtime changed"):
        run.worker(args(memory_backend=backend, repeats=1))
    assert calls == [None, "initial"]


@pytest.mark.parametrize("case", ["table_group", "table_unique", "table_join", "survey_catalog"])
def test_baseline_never_calls_native_through_shared_table_subclasses(case):
    from rastropy import capture_dispatch

    workload = build(case, "smoke", rows=10_000)
    with capture_dispatch() as reference_dispatch:
        expected = workload.reference()
    assert not any(backend == "rust" for (_, backend, _) in reference_dispatch)
    with capture_dispatch() as candidate_dispatch:
        actual = workload.candidate()
    assert any(backend == "rust" for (_, backend, _) in candidate_dispatch)
    run.assert_parity(actual, expected, workload.rtol, workload.atol)


def test_wide_source_id_affine_map_is_exact_positive_unique_and_full_width():
    from benchmarks.workloads import _wide_source_ids

    indices = np.arange(4096, dtype=np.int64)
    actual = _wide_source_ids(indices)
    expected = np.array(
        [(6364136223846793005 * int(index) + (1 << 61)) % (1 << 63) for index in indices],
        dtype=np.int64,
    )
    np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(actual, _wide_source_ids(indices))
    assert actual.dtype == np.dtype("int64") and np.all(actual > 0)
    assert np.unique(actual).size == indices.size
    variation = int(np.bitwise_or.reduce(actual.astype(np.uint64) ^ np.uint64(actual[0])))
    assert all((variation >> shift) & 255 for shift in range(0, 64, 8))
    assert actual.min() < (1 << 58) and actual.max() > (1 << 62)
    assert _wide_source_ids(np.array([], dtype=np.int64)).size == 0
    for invalid in (np.array([-1], dtype=np.int64), np.array([1 << 61], dtype=np.int64)):
        with pytest.raises(ValueError, match="source indices"):
            _wide_source_ids(invalid)


def test_wide_keys_preserve_group_multiplicity_and_join_overlap():
    from benchmarks.workloads import _wide_source_ids

    source = np.repeat(np.arange(2048, dtype=np.int64), 4)
    keys, counts = np.unique(_wide_source_ids(source), return_counts=True)
    assert keys.size == 2048
    np.testing.assert_array_equal(counts, 4)
    n = 4096
    left = _wide_source_ids(np.arange(n, dtype=np.int64))
    right = _wide_source_ids(np.arange(n // 4, n + n // 4, dtype=np.int64))
    assert np.intersect1d(left, right).size == n - n // 4
    assert np.union1d(left, right).size == n + n // 4


@pytest.mark.parametrize("case", ["table_group_wide", "table_unique_wide", "table_join_wide"])
def test_wide_table_fixtures_have_strict_parity_contexts_and_honest_descriptions(case):
    from rastropy import capture_dispatch, use_backend

    workload = build(case, "medium", seed=129, rows=8192)
    assert workload.elements == 8192 and workload.rtol == workload.atol == 0
    # Baseline must disable nested native methods even if its caller uses auto.
    with use_backend("auto"), capture_dispatch() as reference_routes:
        expected = workload.reference()
    assert not any(backend == "rust" for operation, backend, reason in reference_routes)
    with use_backend("auto"), capture_dispatch() as candidate_routes:
        actual = workload.candidate()
    assert any(backend == "rust" for operation, backend, reason in candidate_routes)
    run.assert_parity(actual, expected, rtol=0, atol=0)
    table = actual["table"] if case == "table_group_wide" else actual
    minimum, maximum = int(table["source_id"].min()), int(table["source_id"].max())
    assert f"key range [{minimum}, {maximum}]" in workload.description
    assert "synthetic positive 63-bit affine IDs, not observations" in workload.description
    assert "varying bytes=8/8" in workload.description
    if case == "table_group_wide":
        np.testing.assert_array_equal(np.diff(actual["indices"]), 4)
    elif case == "table_unique_wide":
        assert len(table) == 8192 // 4
    else:
        assert len(table) == 8192 + 8192 // 4
    duplicate = build(case, "medium", seed=129, rows=8192)
    run.assert_parity(duplicate.reference(), expected, rtol=0, atol=0)


@pytest.mark.parametrize(
    "profile,debug,optimization",
    [("debug", True, "0"), ("release", True, "3"), ("release", False, "1")],
)
def test_benchmark_rejects_unoptimized_native_runtime(monkeypatch, profile, debug, optimization):
    from rastropy import _native

    monkeypatch.setattr(
        _native,
        "build_info",
        lambda: {"profile": profile, "debug_assertions": debug, "opt_level": optimization},
    )
    with pytest.raises(RuntimeError, match="optimized release"):
        run._runtime_identity()


def test_metadata_records_resource_and_execution_controls(monkeypatch):
    monkeypatch.chdir(Path(__file__).resolve().parents[1])
    settings = args(
        tier="large",
        cases=["table_group_wide"],
        max_memory_mib=768,
        timeout=1200,
        allow_expensive=True,
        memory=True,
    )
    assert run._metadata(settings)["benchmark_options"] == {
        "tier": "large",
        "cases": ["table_group_wide"],
        "max_memory_mib": 768,
        "timeout_seconds": 1200,
        "allow_expensive": True,
        "memory_requested": True,
    }


@pytest.mark.parametrize("dtype", [np.int64, np.uint64])
@pytest.mark.parametrize("rtol,atol", [(0, 0), (1e-8, 1e-8), (1, 1)])
def test_parity_gate_keeps_large_integer_identifiers_exact(dtype, rtol, atol):
    expected = np.array([2**62, 2**62 + 2], dtype=dtype)
    actual = np.array([2**62 + 1, 2**62 + 2], dtype=dtype)
    with pytest.raises(AssertionError):
        run.assert_parity(actual, expected, rtol, atol)


def test_parity_gate_keeps_boolean_outputs_exact_with_float_tolerance():
    with pytest.raises(AssertionError):
        run.assert_parity(np.array([True]), np.array([False]), 1, 1)


@pytest.mark.parametrize(
    "case",
    [
        "grouped_median",
        "grouped_std",
        "grouped_var",
        "grouped_min",
        "grouped_max",
        "grouped_mean",
        "grouped_masked",
        "grouped_masked_mean",
        "grouped_nanmedian",
        "grouped_nanmean",
        "epoch_catalog_masked",
        "epoch_catalog",
        "epoch_catalog_wide",
        "epoch_catalog_string",
        "histogram_uniform",
        "histogram_blocks",
        "histogram_blocks_edges",
        "histogram_scott",
        "image_wavelet",
        "image_dog",
        "time_datetime64_day",
        "time_datetime64_minute",
    ],
)
def test_reduction_histogram_and_signed_fixtures_pass_strict_gate(case):
    from rastropy import capture_dispatch

    rows = 20_000 if case == "histogram_uniform" else None
    workload = build(case, "smoke", rows=rows)
    with capture_dispatch() as baseline:
        expected = workload.reference()
    with capture_dispatch() as candidate:
        actual = workload.candidate()
    assert not any(backend == "rust" for _, backend, _ in baseline)
    run.assert_parity(actual, expected, workload.rtol, workload.atol)
    if case in {
        "grouped_masked",
        "grouped_masked_mean",
        "grouped_nanmedian",
        "grouped_nanmean",
        "epoch_catalog_masked",
    }:
        eligible = np.__version__ == "2.5.5" and np.getbufsize() == 8192
        assert (
            sum(
                count
                for (op, backend, _), count in candidate.items()
                if op == "table.groups.aggregate" and backend == "rust"
            )
            == 2 * eligible
        )
        assert workload.rtol == workload.atol == 0
        for fn in (workload.controls or {}).values():
            run.assert_parity(fn(), expected, 0, 0)
    elif case not in {"histogram_scott", "grouped_mean"}:
        assert any(backend == "rust" for _, backend, _ in candidate)


@pytest.mark.parametrize(
    "case", ["grouped_median", "grouped_std", "epoch_catalog", "epoch_catalog_wide"]
)
def test_geometric_cadence_has_honest_counts_and_reference_callback_isolation(case):
    from rastropy import capture_dispatch

    workload = build(case, "smoke", epochs_per_source=5, group_distribution="geometric")
    with capture_dispatch() as baseline:
        expected = workload.reference()
    actual = workload.candidate()
    assert not any(backend == "rust" for _, backend, _ in baseline)
    run.assert_parity(actual, expected, workload.rtol, workload.atol)
    assert "geometric cadence target=5" in workload.description
    assert "actual visits/source=" in workload.description and "2000 visits" in workload.description


def test_grouped_cost_and_memory_guards_use_actual_cadence():
    assert run._estimate("grouped_median", "super")[0] < 2048
    assert run._estimate("epoch_catalog", "super")[0] > 2048
    assert run._estimate("grouped_std", "large", epochs_per_source=1)[1]
    assert not run._estimate("grouped_std", "large", epochs_per_source=128)[1]
    assert run._estimate("histogram_blocks", "huge")[1]
    assert run._estimate("histogram_blocks_edges", "huge")[1]


@pytest.mark.parametrize("value", ["0", "-1", "1000001"])
def test_invalid_grouped_cadence_rejected_before_work(monkeypatch, value):
    monkeypatch.setattr(sys, "argv", ["benchmark", "--epochs-per-source", value])
    with pytest.raises(SystemExit) as error:
        run.main()
    assert error.value.code == 2


def test_worker_arguments_include_cadence_and_distribution():
    settings = args(epochs_per_source=32, group_distribution="geometric")
    command = run._worker_cmd(settings, "grouped_median", "medium")
    assert command[command.index("--epochs-per-source") + 1] == "32"
    assert command[command.index("--group-distribution") + 1] == "geometric"
