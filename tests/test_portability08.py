"""Tiny fake-metadata/guard probes; not an actual NumPy2.4/Python3.11 run."""

import json
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import astropy
import astropy.table as at
import numpy as np
import pytest
from rastropy_test_identity import package_runtime_identity  # noqa: F401

import rastropy.table as rt
from benchmarks import linear_join_workloads as lj
from benchmarks import run, workloads
from rastropy import capture_dispatch

STAGE = Path(__file__).resolve().parents[1]
assert Path(run.__file__).resolve() == STAGE / "benchmarks/run.py"
assert Path(lj.__file__).resolve() == STAGE / "benchmarks/linear_join_workloads.py"


def unavailable(monkeypatch, kind):
    if kind == "numpy":
        monkeypatch.setattr(np, "__version__", "2.4.3")
    elif kind == "astropy":
        monkeypatch.setattr(astropy, "__version__", "7.2.3")
    else:
        monkeypatch.setattr(rt, "_ranked_duplicates_supported", lambda: False)


def tiny_pair(named):
    left = rt.Table({"id": np.array([2, 2, 1], dtype="i8")}, meta={"tag": "left"})
    left["flux"] = at.MaskedColumn(
        np.array([-0.0, np.nan, 1.5], dtype="f4"),
        mask=[False, True, False],
        fill_value=np.float32(-11),
        unit="Jy",
    )
    right = rt.Table(
        {
            "catalog_id" if named else "id": np.array([2, 3], dtype="i8"),
            "calibration": np.array([8, 9], dtype="i2"),
        },
        meta={"tag": "right"},
    )
    for table in (left, right):
        for col in table.columns.values():
            col.info.format = "%.7g"
            col.description = "bounded portability fixture"
            col.meta = {"origin": "same"}
    return left, right


def state(table):
    return {
        "actual_type": type(table),
        "names": list(table.colnames),
        "fields": list(vars(table)),
        "meta": deepcopy(table.meta),
        "columns": {
            name: {
                "actual_type": type(col),
                "fields": list(vars(col)),
                "dtype": col.dtype.str,
                "shape": col.shape,
                "strides": col.strides,
                "writeable": col.flags.writeable,
                "bytes": np.asarray(col).tobytes(),
                "mask": np.ma.getmaskarray(col).tobytes(),
                "unit": str(col.unit),
                "description": col.description,
                "format": col.format,
                "meta": deepcopy(col.meta),
                "fill": np.asarray(col.fill_value).tobytes()
                if isinstance(col, at.MaskedColumn)
                else None,
            }
            for name, col in table.columns.items()
        },
    }


@pytest.mark.parametrize("kind", ["numpy", "astropy", "native"])
@pytest.mark.parametrize("named", [False, True])
def test_public_linear_parity_keeps_full_outputs_state_and_warnings_when_guard_false(
    monkeypatch, kind, named
):
    unavailable(monkeypatch, kind)
    monkeypatch.setattr(rt, "_MIN_JOIN_ROWS", 1)
    assert not rt._ranked_duplicates_supported()
    left, right = tiny_pair(named)
    ref_left, ref_right = tiny_pair(named)
    options = {"keys_left": "id", "keys_right": "catalog_id"} if named else {"keys": "id"}
    before = state(left), state(right)
    assert before == (state(ref_left), state(ref_right))
    columns = [dict(t.columns) for t in (left, right)]
    ref_columns = [dict(t.columns) for t in (ref_left, ref_right)]
    expected, expected_warnings = run._evaluate(
        lambda: at.join(ref_left, ref_right, join_type="outer", **options)
    )
    with capture_dispatch() as dispatch:
        actual, warnings = run._evaluate(lambda: rt.join(left, right, join_type="outer", **options))
    run.assert_parity(actual, expected, 0, 0)
    for name in expected.colnames:
        assert np.asarray(actual[name]).tobytes() == np.asarray(expected[name]).tobytes()
        assert (
            np.ma.getmaskarray(actual[name]).tobytes()
            == np.ma.getmaskarray(expected[name]).tobytes()
        )
    assert warnings == expected_warnings
    assert (state(left), state(right)) == (state(ref_left), state(ref_right))
    for pair, reference_pair in zip(
        zip((left, right), columns), zip((ref_left, ref_right), ref_columns), strict=True
    ):
        table, old = pair
        ref_table, ref_old = reference_pair
        assert [table[n] is c for n, c in old.items()] == [
            ref_table[n] is c for n, c in ref_old.items()
        ]
    assert {k[1] for k in dispatch if k[0] == "table.join"} == {"astropy"}
    assert len(actual) <= len(left) + len(right) == 5


@pytest.mark.parametrize("kind", ["numpy", "astropy"])
def test_unadmitted_control_rejects_before_key_preparation_and_allocation(monkeypatch, kind):
    unavailable(monkeypatch, kind)
    monkeypatch.setattr(lj, "_key_ranks", lambda *a, **k: pytest.fail("key allocation forbidden"))
    monkeypatch.setattr(
        rt._operations,
        "_join_keys_left_right",
        lambda *a, **k: pytest.fail("alias preparation forbidden"),
    )
    with pytest.raises(RuntimeError, match="admitted NumPy 2.5.5 / Astropy 7.2.4"):
        lj.numpy_ranked_join(None, None, ["id"], right_keys=["catalog_id"])
    with pytest.raises(RuntimeError, match="admitted NumPy 2.5.5 / Astropy 7.2.4"):
        lj._structured_rank_order(None)


@pytest.mark.parametrize("kind", ["numpy", "astropy", "native"])
@pytest.mark.parametrize("case", list(lj.LINEAR_JOIN_CASES))
def test_coordinator_unavailable_runtime_skips_before_estimate_build_or_subprocess(
    tmp_path, monkeypatch, kind, case
):
    unavailable(monkeypatch, kind)
    metadata = {"source_sha256": "fake", "runtime_sha256": "fake", "inputs_sha256": "fake"}
    monkeypatch.setattr(run, "_metadata", lambda *a: metadata)
    monkeypatch.setattr(run, "_estimate", lambda *a, **k: pytest.fail("fixture estimate forbidden"))
    monkeypatch.setattr(run, "build", lambda *a, **k: pytest.fail("fixture build forbidden"))
    monkeypatch.setattr(run.subprocess, "run", lambda *a, **k: pytest.fail("worker forbidden"))
    output = tmp_path / "skip.json"
    argv = ["benchmarks.run", "--cases", case, "--tier", "smoke", "--output", str(output)]
    if case.startswith("ztf_"):
        argv += ["--ztf-parquet", str(tmp_path / "declared-but-never-opened.parquet")]
    monkeypatch.setattr(sys, "argv", argv)
    run.main()
    [result] = json.loads(output.read_text())["results"]
    assert result["status"] == "skipped"
    assert result["reason"] == lj.linear_join_runtime_unavailable_reason()


def test_missing_observed_input_has_priority_over_unavailable_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(
        run,
        "_metadata",
        lambda *a: {"source_sha256": "fake", "runtime_sha256": "fake", "inputs_sha256": "fake"},
    )
    monkeypatch.setattr(
        run,
        "linear_join_runtime_unavailable_reason",
        lambda: pytest.fail("missing-input priority lost"),
    )
    monkeypatch.setattr(run, "_estimate", lambda *a, **k: pytest.fail("estimate forbidden"))
    monkeypatch.setattr(run.subprocess, "run", lambda *a, **k: pytest.fail("worker forbidden"))
    output = tmp_path / "missing.json"
    monkeypatch.setattr(
        sys, "argv", ["benchmarks.run", "--cases", "ztf_epoch_join", "--output", str(output)]
    )
    run.main()
    [row] = json.loads(output.read_text())["results"]
    assert row["status"] == "skipped" and "no synthetic substitution" in row["reason"]


@pytest.mark.parametrize("missing", [True, False])
def test_missing_or_noncallable_native_runtime_capability_is_explicitly_unavailable(
    monkeypatch, missing
):
    # Isolate this second admission branch: the genuine NumPy2.4 runtime
    # correctly fails the preceding version check, tested separately above.
    # This unit stub does not establish actual-runtime eligibility.
    monkeypatch.setattr(lj, "control_runtime_unavailable_reason", lambda: None)
    if missing:
        monkeypatch.delattr(rt, "_ranked_duplicates_supported")
    else:
        monkeypatch.setattr(rt, "_ranked_duplicates_supported", None)
    assert "ranked-duplicate native runtime" in lj.linear_join_runtime_unavailable_reason()


@pytest.mark.parametrize("case", list(lj.LINEAR_JOIN_CASES))
def test_direct_worker_also_rejects_unavailable_runtime_before_build(monkeypatch, case):
    unavailable(monkeypatch, "numpy")
    monkeypatch.setattr(run, "_check_source", lambda *a: "source")
    monkeypatch.setattr(run, "_check_runtime", lambda *a: "runtime")
    monkeypatch.setattr(run, "_check_inputs", lambda *a: "inputs")
    monkeypatch.setattr(
        run, "build", lambda *a, **k: pytest.fail("worker fixture allocation forbidden")
    )
    args = SimpleNamespace(
        worker=case, ztf_parquet=Path("/never-opened") if case.startswith("ztf_") else None
    )
    with pytest.raises(RuntimeError, match="admitted NumPy 2.5.5 / Astropy 7.2.4"):
        run.worker(args)


def test_unadmitted_io_control_rejects_before_warm_input_preparation(monkeypatch):
    tiny = lj.synthetic_linear_tables("table_join_linear", 8, 91, rt.Table)
    monkeypatch.setattr(lj, "ztf_epoch_tables", lambda *a, **k: tiny)
    workload = workloads.build(
        "ztf_epoch_join_io", "smoke", ztf_parquet="fake-source-for-guard-only"
    )
    monkeypatch.setattr(
        lj, "ztf_epoch_tables", lambda *a, **k: pytest.fail("warm input read forbidden")
    )
    unavailable(monkeypatch, "astropy")
    with pytest.raises(RuntimeError, match="admitted NumPy 2.5.5 / Astropy 7.2.4"):
        workload.controls[lj.CONTROL_LABEL]()


def test_existing_uint8_public_regression_still_compares_fallback_values_and_state(monkeypatch):
    from test_multikey_join import (
        test_uint8_capacity_boundary_allows_linear_duplicates_with_ranked_matcher,
    )

    monkeypatch.setattr(rt, "_ranked_duplicates_supported", lambda: False)
    test_uint8_capacity_boundary_allows_linear_duplicates_with_ranked_matcher(monkeypatch)


@pytest.mark.parametrize("mode", ["inner", "left", "right"])
def test_existing_alias_callback_parity_still_runs_when_native_oracle_is_unavailable(
    monkeypatch, mode
):
    from test_join_alias_keys import (
        test_duplicate_pairs_keep_original_cartesian_order_and_prepare_once,
    )

    monkeypatch.setattr(rt, "_ranked_duplicates_supported", lambda: False)
    test_duplicate_pairs_keep_original_cartesian_order_and_prepare_once(monkeypatch, mode, False)


@pytest.mark.parametrize(
    "case",
    [
        "transit_search",
        "transit_search_snr",
        "cosmology_original_column_distance",
        "cosmology_original_age_distance",
    ],
)
def test_unavailable_native_benchmarks_report_reason_before_worker_launch(
    monkeypatch, tmp_path, case
):
    from rastropy_cosmology_test_runtime import SCOPE_RUNTIME_SUPPORTED

    if case.startswith("cosmology"):
        admitted = SCOPE_RUNTIME_SUPPORTED
    else:
        admitted = astropy.__version__ == "7.2.4" and np.__version__ == "2.5.5"
    assert (run._unavailable_runtime(case) is None) == admitted
    monkeypatch.setattr(np, "__version__", "2.4.6")
    assert run._unavailable_runtime("cosmology_distance") is None
    reason = run._unavailable_runtime(case)
    assert reason and "NumPy 2.5.5" in reason
    monkeypatch.setattr(
        run,
        "_metadata",
        lambda *a: {"source_sha256": "fake", "runtime_sha256": "fake", "inputs_sha256": "fake"},
    )
    monkeypatch.setattr(run, "_estimate", lambda *a, **k: pytest.fail("unexpected estimate"))
    monkeypatch.setattr(run.subprocess, "run", lambda *a, **k: pytest.fail("unexpected worker"))
    output = tmp_path / "result.json"
    monkeypatch.setattr(sys, "argv", ["benchmarks.run", "--cases", case, "--output", str(output)])
    run.main()
    [result] = json.loads(output.read_text())["results"]
    assert result["status"] == "skipped"
    assert result["reason"] == reason
