"""Tiny correctness/resource admission only; never time or read real survey data."""

import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import astropy.table as at
import numpy as np
import pytest
from rastropy_test_identity import (
    PACKAGE_ROOT,
    package_runtime_identity,  # noqa: F401
)

import rastropy.table as rt
from benchmarks import join_workloads as jw
from benchmarks import run, workloads, ztf
from rastropy._config import capture_dispatch


@pytest.fixture(autouse=True)
def coherent_benchmark_sources_and_loaded_package():
    assert Path(jw.__file__).resolve().parent == Path(workloads.__file__).resolve().parent
    assert Path(run.__file__).resolve().parent == Path(jw.__file__).resolve().parent
    assert Path(rt.__file__).resolve() == PACKAGE_ROOT / "table/__init__.py"


@pytest.mark.parametrize("name", list(jw.JOIN_CASES)[:3])
def test_synthetic_complete_keys_overlap_exact_ids_and_native_route(name):
    left, right, keys = jw.synthetic_join_tables(name, 4096, 17, rt.Table)
    assert len(keys) == (8 if name.endswith("eight") else 2)
    assert len(np.unique(jw.key_records(left, keys))) == len(left)
    assert len(np.unique(jw.key_records(right, keys))) == len(right)
    assert len(np.intersect1d(jw.key_records(left, keys), jw.key_records(right, keys))) == 2048
    assert np.unique(left[keys[0]]).size < len(left)
    assert left["flux"].unit == "Jy" and right["mjd"].unit == "d"
    if name.endswith("u64"):
        assert left["source_id"].dtype == np.dtype("u8")
        assert np.any(left["source_id"] > np.uint64(2**63))
        assert np.any(left["source_id"] < np.uint64(2**63))
    elif name.endswith("eight"):
        assert [left[k].dtype.str for k in keys] == [
            "<i8",
            "|u1",
            "|i1",
            "<i2",
            "<u2",
            "<i4",
            "<u4",
            "|b1",
        ]
    else:
        assert np.any(left["source_id"] < 0)
    expected = at.join(left, right, keys=keys, join_type="outer")
    with capture_dispatch() as dispatch:
        actual = rt.join(left, right, keys=keys, join_type="outer")
    assert any(k[:2] == ("table.join", "rust") for k in dispatch), dispatch
    run.assert_parity(actual, expected, 0, 0)
    run.assert_parity(jw.numpy_record_join(left, right, keys), expected, 0, 0)


@pytest.mark.parametrize("mode", ["inner", "outer", "left", "right"])
def test_independent_numpy_match_control_all_modes(mode):
    left = rt.Table(
        {
            "id": np.array([2**64 - 1, 2**53 + 1, 0], dtype="u8"),
            "band": np.array([1, 0, 1], dtype="u1"),
            "l": [1.0, 2.0, 3.0],
        }
    )
    right = rt.Table(
        {
            "id": np.array([0, 2**53 + 1, 2**63 + 1], dtype="u8"),
            "band": np.array([1, 0, 1], dtype="u1"),
            "r": [4.0, 5.0, 6.0],
        }
    )
    jw.preflight_unique(left, right, ["id", "band"])
    run.assert_parity(
        jw.numpy_record_join(left, right, ["id", "band"], mode),
        at.join(left, right, keys=["id", "band"], join_type=mode),
        0,
        0,
    )


@pytest.mark.parametrize("side", ["left", "right"])
def test_duplicate_complete_key_preflight_rejects_without_join(side, monkeypatch):
    left, right, keys = jw.synthetic_join_tables("table_join_multi", 16, 0, rt.Table)
    table = left if side == "left" else right
    for key in keys:
        table[key][1] = table[key][0]
    monkeypatch.setattr(at, "join", lambda *a, **k: pytest.fail("cartesian join forbidden"))
    with pytest.raises(ValueError, match="unique complete keys in " + side):
        jw.preflight_unique(left, right, keys)


def _parquet(tmp_path, rows=8, duplicate=False, cadence=True, epoch_mismatch=False):
    pa, pq = ztf._arrow()
    fields = [pa.field(n, pa.from_numpy_dtype(t)) for n, t in ztf._SCALAR_DTYPES.items()]
    fields += [
        pa.field(
            "lightcurve",
            pa.struct(
                [pa.field(n, pa.list_(pa.from_numpy_dtype(t))) for n, t in ztf._LEAF_DTYPES.items()]
            ),
        )
    ]
    data = []
    for i in range(rows):
        epochs = 20 + i % 2 if cadence and i % 2 else 2
        data.append(
            {
                "objectid": 2**53 + 1 + i // 2,
                "filterid": 1 + i % 2,
                "objra": 12.0 + i,
                "objdec": -20.0 + i,
                "nepochs": epochs,
                "fieldid": 200 + i,
                "rcid": i,
                "lightcurve": {
                    "hmjd": [1.5] * epochs,
                    "mag": [18.0] * epochs,
                    "magerr": [0.1] * epochs,
                    "clrcoeff": [0.25] * epochs,
                    "catflags": [0] * epochs,
                },
            }
        )
    if duplicate:
        data[-1]["objectid"], data[-1]["filterid"] = data[0]["objectid"], data[0]["filterid"]
    if epoch_mismatch:
        data[0]["nepochs"] += 1
    path = tmp_path / "toy.parquet"
    pq.write_table(pa.Table.from_pylist(data, schema=pa.schema(fields)), path, row_group_size=4)
    return path


def test_scalar_projection_never_reads_lightcurve_and_retains_grain(tmp_path, monkeypatch):
    path = _parquet(tmp_path)
    _, pq = ztf._arrow()
    original = pq.ParquetFile.read_row_group
    projections = []

    def projection(self, index, columns=None, **kwargs):
        projections.append((index, columns, kwargs))
        assert columns == list(jw._SCALAR_NAMES)
        assert kwargs["use_threads"] is False
        return original(self, index, columns=columns, **kwargs)

    monkeypatch.setattr(pq.ParquetFile, "read_row_group", projection)
    monkeypatch.setattr(
        pq.ParquetFile, "read", lambda *a, **k: pytest.fail("whole-file decode forbidden")
    )
    monkeypatch.setattr(
        ztf, "iter_ztf_batches", lambda *a, **k: pytest.fail("lightcurve decode forbidden")
    )
    left, right, keys = jw.ztf_object_tables(path, [1], rt.Table)
    assert [x[0] for x in projections] == [1]
    assert len(left) == 4 and len(right) == 2 and keys == ["objectid", "filterid"]
    assert left["objectid"][0] == 2**53 + 3
    assert left["objectid"].dtype == np.dtype("i8") and left["filterid"].dtype == np.dtype("i1")
    assert left["objra"].dtype == left["objdec"].dtype == np.dtype("f4")
    assert right["fieldid"].dtype == np.dtype("i2") and right["rcid"].dtype == np.dtype("i1")
    assert left["objra"].unit == left["objdec"].unit == "deg"
    np.testing.assert_array_equal(left["filterid"], [1, 2, 1, 2])
    assert left.meta["layout"]["row_groups"] == [1]
    assert left.meta["lightcurve_lists_decoded"] is False
    assert "no stellar" in left.meta["identity"]


@pytest.mark.parametrize("io_case", [False, True])
def test_observed_workload_counts_ignore_tier_and_io_boundaries(tmp_path, monkeypatch, io_case):
    path = _parquet(tmp_path)
    actual_loader = jw.ztf_object_tables
    calls = []

    def loader(*a, **k):
        calls.append(1)
        return actual_loader(*a, **k)

    monkeypatch.setattr(jw, "ztf_object_tables", loader)
    monkeypatch.setattr(
        jw, "synthetic_join_tables", lambda *a, **k: pytest.fail("synthetic allocation forbidden")
    )
    monkeypatch.setattr(
        workloads, "_ztf_table", lambda *a, **k: pytest.fail("measurement fixture forbidden")
    )
    name = "ztf_object_join_io" if io_case else "ztf_object_join"
    w = workloads.build(name, "extreme", rows=10**9, ztf_parquet=path, ztf_row_groups=[0, 1])
    assert len(calls) == 1
    assert w.elements == 8
    assert w.fixture_metadata["left_rows"] == 8 and w.fixture_metadata["right_rows"] == 4
    assert w.fixture_metadata["io_inside_each_call"] is io_case
    assert "construction facade" in w.description
    ref = w.reference()
    run.assert_parity(w.candidate(), ref, 0, 0)
    run.assert_parity(w.controls[jw.CONTROL_LABEL](), ref, 0, 0)
    assert len(calls) == (4 if io_case else 1)
    assert len(ref) == 8 and np.ma.getmaskarray(ref["nepochs"]).sum() == 4
    assert ref["objra"].dtype == np.dtype("f4") and ref["objra"].unit == "deg"


@pytest.mark.parametrize("problem", ["duplicates", "zero_cadence", "empty_selection"])
def test_observed_rejects_unsupported_inputs_before_reference_join(tmp_path, monkeypatch, problem):
    path = _parquet(tmp_path, duplicate=problem == "duplicates", cadence=problem != "zero_cadence")
    monkeypatch.setattr(at, "join", lambda *a, **k: pytest.fail("unsafe reference join forbidden"))
    with pytest.raises(
        ValueError, match="unique complete keys|nonempty right|selected object rows"
    ):
        workloads.build(
            "ztf_object_join",
            "super",
            ztf_parquet=path,
            ztf_row_groups=[] if problem == "empty_selection" else None,
        )


@pytest.mark.parametrize("name", list(jw.JOIN_CASES)[:3])
def test_synthetic_workload_metadata_and_control(name):
    w = workloads.build(name, "medium", rows=16)
    assert w.elements == 16 and w.fixture_metadata["overlap_rows"] == 8
    assert w.fixture_metadata["left_rows"] == w.fixture_metadata["right_rows"] == 16
    assert w.rtol == w.atol == 0
    run.assert_parity(w.candidate(), w.reference(), 0, 0)
    run.assert_parity(w.controls[jw.CONTROL_LABEL](), w.reference(), 0, 0)


def test_estimates_scale_linearly_and_use_objects_not_measurements(tmp_path, monkeypatch):
    path = _parquet(tmp_path)
    for name in list(jw.JOIN_CASES)[:3]:
        medium = run._estimate(name, "medium")[0]
        large = run._estimate(name, "large")[0]
        super_ = run._estimate(name, "super")[0]
        assert large - 256 == pytest.approx(10 * (medium - 256))
        assert super_ - 256 == pytest.approx(10 * (large - 256))
    first = run._estimate("ztf_object_join", "medium", ztf_parquet=path)
    second = run._estimate("ztf_object_join_io", "extreme", rows=10**9, ztf_parquet=path)
    assert first == second and first[1] is False
    original = ztf.ztf_layout

    def layout(*a, **k):
        out = original(*a, **k)
        out["raw_observations"] *= 100000
        out["max_flat_batch_bytes_upper_bound"] *= 100000
        return out

    monkeypatch.setattr(ztf, "ztf_layout", layout)
    assert run._estimate("ztf_object_join", "super", ztf_parquet=path) == first


def test_cli_worker_propagates_existing_input_identity_and_selection():
    args = SimpleNamespace(
        seed=7,
        repeats=5,
        warmups=1,
        rows=16,
        ztf_parquet=Path("/tmp/toy.parquet"),
        ztf_row_groups=[1, 3],
        expected_inputs_sha256="a" * 64,
    )
    cmd = run._worker_cmd(args, "ztf_object_join_io", "super", "rastropy")
    assert cmd[cmd.index("--worker") + 1] == "ztf_object_join_io"
    assert cmd[cmd.index("--expected-inputs-sha256") + 1] == "a" * 64
    assert cmd[cmd.index("--ztf-parquet") + 1] == "/tmp/toy.parquet"
    assert cmd[cmd.index("--ztf-row-groups") + 1 :] == ["1", "3"]


def test_full_hash_guards_retained_for_scalar_join(tmp_path):
    path = _parquet(tmp_path)
    args = SimpleNamespace(ztf_parquet=path, ztf_row_groups=[0])
    sources = run._input_files(args)
    assert sources["ztf_parquet"]["bytes"] == path.stat().st_size
    assert sources["ztf_parquet"]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    identity = run._check_inputs(args)
    run._check_inputs(args, identity)
    with path.open("ab") as f:
        f.write(b"x")
    with pytest.raises((RuntimeError, ValueError)):
        run._check_inputs(args, identity)


@pytest.mark.parametrize("name", ["ztf_object_join", "ztf_object_join_io"])
def test_missing_input_is_skipped_without_build_or_subprocess(tmp_path, monkeypatch, name):
    output = tmp_path / "report.json"
    monkeypatch.setattr(
        run,
        "_metadata",
        lambda args: {"source_sha256": "test", "runtime_sha256": "test", "inputs_sha256": "test"},
    )
    monkeypatch.setattr(run.subprocess, "run", lambda *a, **k: pytest.fail("worker forbidden"))
    monkeypatch.setattr(
        sys, "argv", ["benchmarks.run", "--cases", name, "--tier", "super", "--output", str(output)]
    )
    run.main()
    rows = json.loads(output.read_text())["results"]
    assert rows[0]["status"] == "skipped" and "no synthetic substitution" in rows[0]["reason"]


def test_memory_guard_skips_large_synthetic_before_fixture(tmp_path, monkeypatch):
    output = tmp_path / "report.json"
    monkeypatch.setattr(
        run,
        "_metadata",
        lambda args: {"source_sha256": "test", "runtime_sha256": "test", "inputs_sha256": "test"},
    )
    monkeypatch.setattr(run.subprocess, "run", lambda *a, **k: pytest.fail("worker forbidden"))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "benchmarks.run",
            "--cases",
            "table_join_multi_eight",
            "--tier",
            "super",
            "--max-memory-mib",
            "100",
            "--output",
            str(output),
        ],
    )
    run.main()
    assert json.loads(output.read_text())["results"][0]["status"] == "skipped"


def test_scalar_epoch_totals_checked_without_lists(tmp_path):
    path = _parquet(tmp_path, epoch_mismatch=True)
    with pytest.raises(ValueError, match="epoch total differs"):
        jw.ztf_object_tables(path, None, rt.Table)


def test_registered_tiers_keep_requested_scale_without_allocation():
    assert {tier: workloads.TIERS[tier][0] for tier in ("medium", "large", "super")} == {
        "medium": 100_000,
        "large": 1_000_000,
        "super": 10_000_000,
    }
    assert set(jw.JOIN_CASES) <= set(workloads.CASES)


def test_super_join_profiles_fit_declared_six_gib_budget_without_allocation():
    # Two-key profiles use the full ten-million rows per side. The eight-key
    # profile explicitly requests five-million per side (ten-million total).
    budget = 6144
    for name in ("table_join_multi", "table_join_multi_u64"):
        assert run._estimate(name, "super")[0] < budget
    assert run._estimate("table_join_multi_eight", "super", rows=5_000_000)[0] < budget
    assert run._estimate("table_join_multi_eight", "super")[0] > budget


@pytest.mark.parametrize("name", ["table_join_multi_named", "table_join_multi_named_u64"])
def test_different_name_workload_uses_complete_api_and_exact_control(name):
    workload = workloads.build(name, "medium", rows=4096)
    assert workload.fixture_metadata["keys_left"] == ["source_id", "band"]
    assert workload.fixture_metadata["keys_right"] == ["catalog_id", "filter"]
    assert workload.fixture_metadata["construction_common_keys"] == []
    expected = workload.reference()
    with capture_dispatch() as dispatch:
        actual = workload.candidate()
    control = workload.controls[jw.CONTROL_LABEL]()
    assert len(actual) == len(expected) == 6144
    assert all(key in actual.colnames for key in ["source_id", "band", "catalog_id", "filter"])
    assert {backend for operation, backend, reason in dispatch} == {"rust"}
    run.assert_parity(actual, expected, 0, 0)
    run.assert_parity(control, expected, 0, 0)
    assert run._estimate(name, "super")[0] < 6144
