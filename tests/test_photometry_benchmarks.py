"""Observed benchmark integration checks, without collecting timing evidence."""

import inspect
import json
import sys
from argparse import Namespace
from types import SimpleNamespace

import astropy.units as u
import numpy as np
import pytest
from test_photometry_inputs import data_row, make_archive

from benchmarks import photometry, run, workloads


@pytest.fixture
def observed_archive(tmp_path):
    # Toy format fixtures exercise integration; these are not observations or a
    # substitute for the optional separately checked pinned scientific input.
    wide = 2**53 + 1
    return make_archive(
        tmp_path,
        [
            (
                f"table1/{wide}.dat",
                data_row(magnitudes=[18, 17, 16, 15, 14])
                + data_row(magnitudes=[20, 19, 18, 17, 16]),
            ),
            (
                "table1/17.dat",
                data_row(magnitudes=[10, -99.99, 12, 13, 14])
                + data_row(magnitudes=[12, -2, 14, 15, 16]),
            ),
        ],
    )


@pytest.mark.parametrize("band,count,groups", [("g", 3, 2), ("all", 19, 10)])
def test_selected_table_preserves_values_units_keys_and_actual_groups(
    observed_archive, band, count, groups
):
    from rastropy.table import Table

    table, keys, description = workloads._observed_photometry_table(observed_archive, band, Table)
    assert len(table) == count
    assert keys == ("source_id" if band == "g" else ["source_id", "band"])
    assert table["source_id"].dtype == np.dtype("int64")
    assert 2**53 + 1 in table["source_id"]
    assert table["magnitude"].unit == u.mag
    assert table["magnitude_error"].unit == u.mag
    assert "flux" not in table.colnames and "flux_error" not in table.colnames
    assert -2 in table["magnitude"]
    assert -99.99 not in table["magnitude"]
    assert table.meta["selected_band"] == band
    provenance = table.meta["observational_provenance"]
    assert provenance["matches_pinned_archive"] is False
    assert provenance["official_visit_ids"] is False
    assert provenance["summary"]["slots"] == 20
    assert provenance["summary"]["valid_slots"] == 19
    assert f"{count} measurements" in description
    assert f"{groups} source/band groups" in description
    assert len(table.group_by(keys).groups.keys) == groups
    if band == "g":
        assert "band" not in table.colnames
        np.testing.assert_array_equal(table["magnitude"], [17, 19, -2])
    else:
        assert table["band"].dtype == np.dtype("uint8")
        assert set(table["band"]) == {0, 1, 2, 3, 4}


@pytest.mark.parametrize("band,count,groups", [("g", 3, 2), ("all", 19, 10)])
def test_epoch_pipeline_uses_separate_band_statistics_and_exact_source_ids(
    observed_archive, band, count, groups
):
    fixture = workloads.build(
        "epoch_catalog", "smoke", photometry_archive=observed_archive, photometry_band=band
    )
    expected, actual = fixture.reference(), fixture.candidate()
    run.assert_parity(actual, expected, fixture.rtol, fixture.atol)
    assert fixture.elements == count
    assert len(actual) == groups
    assert set(fixture.controls) == {"numpy_lexsort_padded_pipeline"}
    assert actual["source_id"].dtype == np.dtype("int64")
    assert "magnitude_scatter" in actual.colnames
    assert "flux_scatter" not in actual.colnames
    assert actual["magnitude"].unit == u.mag
    assert actual["magnitude_scatter"].unit == u.mag
    wide = actual[actual["source_id"] == 2**53 + 1]
    if band == "g":
        np.testing.assert_array_equal(wide["magnitude"], [18])
        np.testing.assert_array_equal(wide["magnitude_scatter"], [1])
    else:
        np.testing.assert_array_equal(wide["band"], [0, 1, 2, 3, 4])
        np.testing.assert_array_equal(wide["magnitude"], [19, 18, 17, 16, 15])
        np.testing.assert_array_equal(wide["magnitude_scatter"], [1] * 5)


@pytest.mark.parametrize(
    "case",
    ["grouped_median", "grouped_std", "grouped_var", "grouped_min", "grouped_max", "grouped_mean"],
)
def test_all_band_reducers_match_reference_without_mixing_bands(observed_archive, case):
    fixture = workloads.build(
        case, "super", photometry_archive=observed_archive, photometry_band="all"
    )
    expected, actual = fixture.reference(), fixture.candidate()
    run.assert_parity(actual, expected, fixture.rtol, fixture.atol)
    assert fixture.elements == 19
    assert len(actual) == 10
    assert "band" in actual.colnames
    assert actual["magnitude"].unit == u.mag
    assert "magnitude_error" in actual.colnames
    if fixture.controls:
        assert set(fixture.controls) == {"astropy_ufunc_reduceat"}
        for control in fixture.controls.values():
            run.assert_parity(control(), expected, fixture.rtol, fixture.atol)


@pytest.mark.parametrize("tier", ["super", "huge"])
@pytest.mark.parametrize("band,count", [("g", 3), ("all", 19)])
def test_observed_sizes_ignore_tier_row_and_cadence_generators(
    observed_archive, monkeypatch, tier, band, count
):
    original_arange = np.arange

    def small_arange(*args, **kwargs):
        numeric = [int(value) for value in args if isinstance(value, (int, np.integer))]
        assert all(abs(value) < 10_000 for value in numeric), "synthetic row allocation"
        return original_arange(*args, **kwargs)

    class ForbiddenGenerator:
        def __getattr__(self, name):
            raise AssertionError(f"observed fixtures must not use synthetic RNG method {name}")

    monkeypatch.setattr(np, "arange", small_arange)
    monkeypatch.setattr(np.random, "default_rng", lambda *args, **kwargs: ForbiddenGenerator())
    fixture = workloads.build(
        "epoch_catalog",
        tier,
        rows=10**12,
        epochs_per_source=1_000_000,
        group_distribution="geometric",
        photometry_archive=observed_archive,
        photometry_band=band,
    )
    assert fixture.elements == count
    assert len(fixture.reference()) == (2 if band == "g" else 10)


def test_estimate_uses_bounded_layout_and_not_huge_synthetic_size(observed_archive):
    smoke = run._estimate("epoch_catalog", "smoke", photometry_archive=observed_archive)
    huge = run._estimate(
        "epoch_catalog",
        "huge",
        rows=10**12,
        epochs_per_source=1_000_000,
        group_distribution="geometric",
        photometry_archive=observed_archive,
        photometry_band="all",
    )
    assert smoke == huge
    assert 160 < huge[0] < 170
    assert huge[1] is False


@pytest.mark.parametrize("case", ["epoch_catalog", "grouped_median", "grouped_min"])
def test_archive_loading_is_fixture_setup_outside_all_measurement_calls(
    observed_archive, monkeypatch, case
):
    original_load = photometry.load_photometry_archive
    loads = []

    def load(path):
        loads.append(path)
        return original_load(path)

    monkeypatch.setattr(photometry, "load_photometry_archive", load)
    fixture = workloads.build(
        case, "huge", photometry_archive=observed_archive, photometry_band="all"
    )
    assert loads == [observed_archive]

    def forbidden(*args, **kwargs):
        raise AssertionError("input parsing belongs outside timed workflow calls")

    monkeypatch.setattr(photometry, "load_photometry_archive", forbidden)
    calls = [fixture.reference, fixture.candidate, *(fixture.controls or {}).values()]
    for call in calls:
        first, second = call(), call()
        run.assert_parity(first, second, fixture.rtol, fixture.atol)


@pytest.mark.parametrize("case", ["epoch_catalog_wide", "epoch_catalog_string", "grouped_masked"])
def test_observed_inputs_reject_generated_id_and_mask_cases_before_reading(case, tmp_path):
    with pytest.raises(ValueError, match="generated IDs or masks"):
        workloads.build(case, "huge", photometry_archive=tmp_path / "not-read.tar.gz")


@pytest.mark.parametrize("band", ["g", "all"])
def test_no_valid_selection_fails_before_a_workload_can_be_timed(tmp_path, band):
    path = make_archive(tmp_path, [("table1/1.dat", data_row(magnitudes=[-99.99] * 5))])
    with pytest.raises(ValueError, match="no valid observed photometry"):
        workloads.build("epoch_catalog", "huge", photometry_archive=path, photometry_band=band)


def test_invalid_g_selection_does_not_discard_other_valid_bands(tmp_path):
    path = make_archive(tmp_path, [("table1/1.dat", data_row(magnitudes=[1, -99.99, 3, 4, 5]))])
    with pytest.raises(ValueError, match="no valid observed photometry"):
        workloads.build("grouped_median", "smoke", photometry_archive=path, photometry_band="g")
    all_bands = workloads.build(
        "grouped_median", "smoke", photometry_archive=path, photometry_band="all"
    )
    assert all_bands.elements == 4
    assert len(all_bands.reference()) == 4


def test_unsupported_selection_band_rejected(observed_archive):
    with pytest.raises(ValueError, match="band must be g or all"):
        workloads.build(
            "epoch_catalog", "smoke", photometry_archive=observed_archive, photometry_band="u"
        )


def worker_args(path, **changes):
    values = dict(
        worker="epoch_catalog",
        tier="super",
        seed=19,
        repeats=1,
        warmups=0,
        image_fits=None,
        catalog_fits=None,
        memory_backend=None,
        rows=10**12,
        epochs_per_source=1_000_000,
        group_distribution="geometric",
        photometry_archive=path,
        photometry_band="all",
    )
    values.update(changes)
    return Namespace(**values)


@pytest.mark.parametrize("memory_backend", [None, "astropy", "rastropy"])
def test_worker_command_carries_input_and_band_to_every_child(observed_archive, memory_backend):
    command = run._worker_cmd(
        worker_args(observed_archive), "epoch_catalog", "huge", memory_backend
    )
    assert command[command.index("--photometry-archive") + 1] == str(observed_archive.resolve())
    assert command[command.index("--photometry-band") + 1] == "all"
    if memory_backend:
        assert command[command.index("--memory-backend") + 1] == memory_backend


def test_worker_propagates_observed_input_and_reports_actual_elements(
    observed_archive, monkeypatch
):
    captured = []

    def build(*args):
        captured.append(args)
        return workloads.build(*args)

    monkeypatch.setattr(run, "build", build)
    monkeypatch.setattr(run, "_check_source", lambda *args: "test-source")
    monkeypatch.setattr(run, "_check_runtime", lambda *args: "test-runtime")
    monkeypatch.setattr(run, "_sample", lambda call: 1.0)  # No timing samples are collected.
    monkeypatch.setattr(run, "_bootstrap_speedup", lambda *args: [1.0, 1.0])
    result = run.worker(worker_args(observed_archive))
    supplied = inspect.signature(workloads.build).bind(*captured[0]).arguments
    assert supplied["photometry_archive"] == observed_archive
    assert supplied["photometry_band"] == "all"
    assert supplied["ztf_parquet"] is None and supplied["ztf_row_groups"] is None
    assert supplied["ztf_batch_objects"] == 65_536
    assert result["elements"] == 19
    assert "10 source/band groups" in result["description"]
    assert result["status"] == "passed"
    assert result["parity"]["status"] == "passed_on_benchmark_input"


def test_cli_forwards_observed_options_to_timing_and_memory_children(
    observed_archive, tmp_path, monkeypatch
):
    destination = tmp_path / "result.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "benchmark",
            "--cases",
            "epoch_catalog",
            "--tier",
            "huge",
            "--rows",
            str(10**12),
            "--photometry-archive",
            str(observed_archive),
            "--photometry-band",
            "all",
            "--memory",
            "--output",
            str(destination),
        ],
    )
    monkeypatch.setattr(
        run,
        "_metadata",
        lambda args: {"source_sha256": "test-source", "runtime_sha256": "test-runtime"},
    )
    commands = []

    def child(command, **kwargs):
        commands.append(command)
        output = (
            {"peak_rss_mib": 1}
            if "--memory-backend" in command
            else {
                "status": "passed",
                "case": "epoch_catalog",
                "tier": "huge",
                "elements": 19,
            }
        )
        return SimpleNamespace(stdout=json.dumps(output))

    monkeypatch.setattr(run.subprocess, "run", child)
    run.main()
    assert len(commands) == 3
    for command in commands:
        assert command[command.index("--photometry-archive") + 1] == str(observed_archive.resolve())
        assert command[command.index("--photometry-band") + 1] == "all"
    result = json.loads(destination.read_text())["results"][0]
    assert result["status"] == "passed" and result["elements"] == 19
    assert set(result["memory"]) == {"astropy", "rastropy"}
