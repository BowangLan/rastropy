"""Staged bounded correctness/admission checks, never benchmark timings.

Synthetic tables have at most 4096 rows per side. Parquet inputs have at most
16 original objects; no observational download or full survey read occurs.
"""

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
from benchmarks import linear_join_workloads as lj
from benchmarks import run, workloads, ztf
from rastropy._config import capture_dispatch

PINNED_CONTROL_ORACLE = pytest.mark.skipif(
    lj.control_runtime_unavailable_reason() is not None,
    reason="generic-void control oracle is explicitly NumPy2.5.5/Astropy7.2.4/64-bit only",
)


def _assert_control(call, expected, expected_warnings=None):
    reason = lj.control_runtime_unavailable_reason()
    if reason is not None:
        with pytest.raises(RuntimeError, match="admitted NumPy 2.5.5 / Astropy 7.2.4"):
            call()
        return False
    actual, caught = run._evaluate(call)
    _strict(actual, expected)
    if expected_warnings is not None:
        assert caught == expected_warnings
    return True


@pytest.fixture(autouse=True)
def staged_benchmarks_and_trusted_package():
    assert Path(lj.__file__).resolve().parent == Path(workloads.__file__).resolve().parent
    assert Path(run.__file__).resolve().parent == Path(lj.__file__).resolve().parent
    assert Path(lj.__file__).resolve().is_relative_to(Path(__file__).resolve().parents[1])
    assert Path(rt.__file__).resolve() == PACKAGE_ROOT / "table/__init__.py"


def _state(table):
    return {
        "columns": {
            name: (np.asarray(table[name]).tobytes(), np.ma.getmaskarray(table[name]).tobytes())
            for name in table.colnames
        },
        "names": list(table.colnames),
        "meta": json.dumps(table.meta, sort_keys=True, allow_nan=False),
    }


def _strict(actual, expected):
    run.assert_parity(actual, expected, 0, 0)
    # The general gate checks values, units/dtypes/masks. These fixtures also
    # admit raw NaN payloads and signed zeros, including underlying masked data.
    for name in actual.colnames:
        assert np.asarray(actual[name]).tobytes() == np.asarray(expected[name]).tobytes(), name
        assert (
            np.ma.getmaskarray(actual[name]).tobytes()
            == np.ma.getmaskarray(expected[name]).tobytes()
        )


@pytest.mark.parametrize("name", ["table_join_linear", "table_join_linear_named_u64"])
def test_synthetic_native_reference_and_control_exact_payload_state(name):
    left, right, keys, rkeys, admission = lj.synthetic_linear_tables(name, 4096, 17, rt.Table)
    assert admission["left_max_multiplicity"] == 4
    assert admission["right_max_multiplicity"] == 1
    assert admission["matched_groups"] == 512
    assert admission["output_rows"] == 7680 <= admission["output_rows_upper_bound"] == 8192
    assert left["flux"].dtype == right["calibration"].dtype == np.dtype("f4")
    assert isinstance(left["flux"], at.MaskedColumn) and left["flux"].mask.any()
    assert left["flux"].unit == right["calibration"].unit == "Jy"
    if rkeys:
        assert rkeys == ["catalog_id", "filter"]
        assert left["source_id"].dtype == right["catalog_id"].dtype == np.dtype("u8")
        assert np.any(left["source_id"] > np.uint64(2**63))
        assert np.any(left["source_id"] < np.uint64(2**63))
        args = {"keys_left": keys, "keys_right": rkeys}
    else:
        assert np.any(left["source_id"] < 0)
        args = {"keys": keys}
    before = _state(left), _state(right)
    with capture_dispatch() as reference_dispatch:
        reference, ref_warnings = run._evaluate(
            lambda: at.join(left, right, join_type="outer", **args)
        )
    with capture_dispatch() as candidate_dispatch:
        candidate, candidate_warnings = run._evaluate(
            lambda: rt.join(left, right, join_type="outer", **args)
        )
    with capture_dispatch() as control_dispatch:
        _assert_control(
            lambda: lj.numpy_ranked_join(left, right, keys, right_keys=rkeys),
            reference,
            ref_warnings,
        )
    expected_backend = "rust" if rt._ranked_duplicates_supported() else "astropy"
    assert {k[1] for k in candidate_dispatch if k[0] == "table.join"} == {expected_backend}, (
        candidate_dispatch
    )
    assert candidate_warnings == ref_warnings
    assert not any(k[1] == "rust" for k in reference_dispatch), reference_dispatch
    assert not any(k[1] == "rust" for k in control_dispatch), control_dispatch
    _strict(candidate, reference)
    assert np.ma.getmaskarray(candidate["epoch_row"]).any()
    assert np.ma.getmaskarray(candidate["catalog_row"]).any()
    assert before == (_state(left), _state(right))


@pytest.mark.parametrize("name", ["table_join_linear", "table_join_linear_named_u64"])
def test_synthetic_workload_contract_and_small_threshold_fallback(name):
    workload = workloads.build(name, "medium", rows=16)
    assert workload.elements == 32
    fixture = workload.fixture_metadata
    assert fixture["left_rows"] == fixture["right_rows"] == 16
    assert fixture["linear_admission"]["output_rows"] == 30
    assert fixture["io_inside_each_call"] is False and fixture["generated"] is True
    assert "Cython" in fixture["indexer_control"]
    assert "STRUCTURED" in fixture["matching_control"]
    assert workload.rtol == workload.atol == 0
    with capture_dispatch() as dispatch:
        candidate = workload.candidate()
    assert not any(k[1] == "rust" for k in dispatch)
    _strict(candidate, workload.reference())
    _assert_control(workload.controls[lj.CONTROL_LABEL], workload.reference())


@pytest.mark.parametrize("mode", ["inner", "outer", "left", "right"])
@pytest.mark.parametrize("named", [False, True])
@PINNED_CONTROL_ORACLE
def test_control_generic_structured_order_and_one_to_many_modes(mode, named):
    left = rt.Table({"id": np.array([1, 1, 0], dtype="u8"), "l": [0, 1, 2]})
    right = rt.Table({"catalog_id" if named else "id": np.array([0], dtype="u8"), "r": [3]})
    rkeys = ["catalog_id"] if named else None
    args = {"keys_left": ["id"], "keys_right": rkeys} if named else {"keys": ["id"]}
    expected = at.join(left, right, join_type=mode, **args)
    _strict(lj.numpy_ranked_join(left, right, ["id"], mode, right_keys=rkeys), expected)
    ranks = np.array([1, 1, 0, 0], dtype="u8")
    np.testing.assert_array_equal(lj._structured_rank_order(ranks), [2, 3, 0, 1])
    # Explicit tiny counterexample prevents silently replacing generic void
    # sorting with NumPy's separate numeric sorting dispatch.
    assert not np.array_equal(np.argsort(ranks, kind="quicksort"), lj._structured_rank_order(ranks))


@pytest.mark.parametrize("mode,expected", [("inner", 2), ("outer", 5), ("left", 4), ("right", 3)])
def test_preflight_exact_cardinality_including_many_to_one_and_absent_keys(mode, expected):
    left = at.Table({"id": np.array([2, 2, 3, 3], dtype="i8")})
    right = at.Table({"id": np.array([2, 4], dtype="i8")})
    admission = lj.preflight_linear(left, right, ["id"], mode)
    assert admission["output_rows"] == expected
    assert admission["output_rows"] == len(at.join(left, right, keys="id", join_type=mode))


def test_preflight_rejects_many_many_and_nonunique_metadata_before_reference(monkeypatch):
    monkeypatch.setattr(at, "join", lambda *a, **k: pytest.fail("unsafe reference call"))
    left, right = at.Table({"id": [1, 1]}), at.Table({"id": [1, 1]})
    with pytest.raises(ValueError, match="many-to-many"):
        lj.preflight_linear(left, right, ["id"])
    with pytest.raises(ValueError, match="unique complete right"):
        lj.preflight_linear(at.Table({"id": [0]}), right, ["id"], right_unique=True)
    with pytest.raises(ValueError, match="nonempty"):
        lj.preflight_linear(left[:0], right, ["id"])
    with pytest.raises(ValueError, match="identical paired key dtypes"):
        lj.preflight_linear(
            at.Table({"id": np.array([1], dtype="i8")}),
            at.Table({"id": np.array([1], dtype="u8")}),
            ["id"],
        )


@pytest.mark.parametrize("n", [0, -1, True, 2**31, 1.5])
def test_synthetic_bounds_reject_before_allocating(n, monkeypatch):
    monkeypatch.setattr(np.random, "default_rng", lambda *a: pytest.fail("allocation setup"))
    with pytest.raises(ValueError, match="rows must be an integer"):
        lj.synthetic_linear_tables("table_join_linear", n, 1, rt.Table)


def _parquet(tmp_path, *, rows=8, invalid=False, duplicate=False, epoch_mismatch=False):
    assert rows <= 16
    pa, pq = ztf._arrow()
    schema = pa.schema(
        [pa.field(n, pa.from_numpy_dtype(t)) for n, t in ztf._SCALAR_DTYPES.items()]
        + [
            pa.field(
                "lightcurve",
                pa.struct(
                    [
                        pa.field(n, pa.list_(pa.from_numpy_dtype(t)))
                        for n, t in ztf._LEAF_DTYPES.items()
                    ]
                ),
            )
        ]
    )
    objects = []
    for i in range(rows):
        objects.append(
            {
                "objectid": 2**53 + 1 + i // 2,
                "filterid": 1 + i % 2,
                "objra": 12.125 + i,
                "objdec": -20.25 + i,
                "nepochs": 3,
                "fieldid": 200 + i,
                "rcid": i,
                "lightcurve": {
                    "hmjd": [1.5, 1.5, 2.5],
                    "mag": [-99.99, -1.0, 18.0],
                    "magerr": [0.125, 0.25, 0.5],
                    "clrcoeff": [np.nan, -0.0, 0.25],
                    "catflags": [1 if invalid else 0, 0 if not invalid else 1, 1],
                },
            }
        )
    if duplicate:
        objects[-1]["objectid"], objects[-1]["filterid"] = (
            objects[0]["objectid"],
            objects[0]["filterid"],
        )
        # Right uniqueness includes objects whose epochs are all rejected.
        objects[-1]["lightcurve"]["catflags"] = [1, 1, 1]
    if epoch_mismatch:
        objects[0]["nepochs"] += 1
    path = tmp_path / "tiny-epochs.parquet"
    pq.write_table(pa.Table.from_pylist(objects, schema=schema), path, row_group_size=4)
    return path


def test_observed_actual_keys_ordinals_raw_payload_units_and_whole_row_groups(tmp_path):
    path = _parquet(tmp_path)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    left, right, keys, rkeys, admission = lj.ztf_epoch_tables(path, [1], rt.Table)
    assert len(left) == 8 and len(right) == 4 and rkeys is None
    assert keys == ["objectid", "filterid"]
    assert left["objectid"].dtype == right["objectid"].dtype == np.dtype("i8")
    assert left["filterid"].dtype == right["filterid"].dtype == np.dtype("i1")
    assert left["mag"].dtype == left["magerr"].dtype == right["objra"].dtype == np.dtype("f4")
    assert left["hmjd"].dtype == np.dtype("f8") and left["hmjd"].unit == "d"
    assert right["fieldid"].dtype == np.dtype("i2") and right["rcid"].dtype == np.dtype("i1")
    assert left["mag"].unit == left["magerr"].unit == "mag"
    assert right["objra"].unit == right["objdec"].unit == "deg"
    np.testing.assert_array_equal(left["object_row"], [5, 5, 6, 6, 7, 7, 8, 8])
    np.testing.assert_array_equal(left["point_row"], [1, 2] * 4)
    np.testing.assert_array_equal(left["hmjd"], [1.5] * 8)
    assert np.all(left["mag"] < 0)  # No ad hoc sentinel or negative-magnitude exclusion.
    assert left.meta["layout"]["row_groups"] == [1]
    assert left.meta["raw_observations"] == 12
    assert left.meta["time_scale"] is None and left.meta["official_exposure_ids"] is False
    assert left.meta["key_normalization"].startswith("none")
    assert admission["output_rows"] == len(left) and admission["right_complete_keys_unique"]
    assert np.isnan(left["clrcoeff"][0]) and np.signbit(left["clrcoeff"][1])
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
    expected = at.join(left, right, keys=keys, join_type="left")
    _strict(rt.join(left, right, keys=keys, join_type="left"), expected)
    _assert_control(lambda: lj.numpy_ranked_join(left, right, keys, "left"), expected)


@pytest.mark.parametrize("io", [False, True])
@pytest.mark.parametrize("batch_objects", [65536, 8192, 1])
def test_observed_actual_counts_ignore_tier_and_io_repeats_all_setup(
    tmp_path, monkeypatch, io, batch_objects
):
    path = _parquet(tmp_path)
    actual_loader, calls = lj.ztf_epoch_tables, []
    actual_batches, batch_settings = ztf.iter_ztf_batches, []

    def loader(*a, **k):
        calls.append(1)
        return actual_loader(*a, **k)

    monkeypatch.setattr(lj, "ztf_epoch_tables", loader)

    def batches(*args, **kwargs):
        batch_settings.append(kwargs["batch_objects"])
        yield from actual_batches(*args, **kwargs)

    monkeypatch.setattr(ztf, "iter_ztf_batches", batches)
    monkeypatch.setattr(
        lj, "synthetic_linear_tables", lambda *a, **k: pytest.fail("synthetic rows")
    )
    name = "ztf_epoch_join_io" if io else "ztf_epoch_join"
    w = workloads.build(
        name, "extreme", rows=10**9, ztf_parquet=path, ztf_batch_objects=batch_objects
    )
    assert len(calls) == 1
    assert w.elements == 16 + 8
    assert w.fixture_metadata["left_rows"] == 16 and w.fixture_metadata["right_rows"] == 8
    assert w.fixture_metadata["linear_admission"]["output_rows"] == 16
    assert w.fixture_metadata["io_inside_each_call"] is io
    assert w.fixture_metadata["batch_objects"] == batch_objects
    with capture_dispatch() as ref_dispatch:
        expected = w.reference()
    with capture_dispatch() as candidate_dispatch:
        actual = w.candidate()
    with capture_dispatch() as control_dispatch:
        control_called = _assert_control(w.controls[lj.CONTROL_LABEL], expected)
    assert not any(
        k[1] == "rust" for d in (ref_dispatch, candidate_dispatch, control_dispatch) for k in d
    )
    _strict(actual, expected)
    assert len(calls) == ((4 if control_called else 3) if io else 1)
    assert batch_settings == [batch_objects] * len(calls)
    assert "warm scalar/list reads" in w.description if io else "excluded" in w.description


def test_tiny_observed_lowered_threshold_preserves_runtime_dispatch_parity(tmp_path, monkeypatch):
    path = _parquet(tmp_path)
    w = workloads.build("ztf_epoch_join", "smoke", ztf_parquet=path)
    # This is a branch test only. A 24-row real fixture is below the default
    # 8192-row public threshold and must never imply natural native coverage.
    monkeypatch.setattr(rt, "_MIN_JOIN_ROWS", 1)
    with capture_dispatch() as dispatch:
        actual = w.candidate()
    expected_backend = "rust" if rt._ranked_duplicates_supported() else "astropy"
    assert {k[1] for k in dispatch if k[0] == "table.join"} == {expected_backend}, dispatch
    _strict(actual, w.reference())


@pytest.mark.parametrize("problem", ["duplicate", "invalid", "empty", "epoch_mismatch"])
def test_observed_rejections_precede_any_reference_join(tmp_path, monkeypatch, problem):
    path = _parquet(
        tmp_path,
        duplicate=problem == "duplicate",
        invalid=problem == "invalid",
        epoch_mismatch=problem == "epoch_mismatch",
    )
    monkeypatch.setattr(at, "join", lambda *a, **k: pytest.fail("unsafe reference join"))
    with pytest.raises(
        ValueError, match="unique complete right|quality-selected|selected object rows|epoch total"
    ):
        workloads.build(
            "ztf_epoch_join",
            "super",
            ztf_parquet=path,
            ztf_row_groups=[] if problem == "empty" else None,
        )


def test_layout_memory_estimates_without_payload_reads_and_synthetic_linear_scaling(
    tmp_path, monkeypatch
):
    path = _parquet(tmp_path)
    _, pq = ztf._arrow()
    monkeypatch.setattr(
        pq.ParquetFile, "read_row_group", lambda *a, **k: pytest.fail("payload read")
    )
    for case in ["table_join_linear", "table_join_linear_named_u64"]:
        estimates = [run._estimate(case, tier)[0] for tier in ["medium", "large", "super"]]
        assert estimates[1] - 256 == pytest.approx(10 * (estimates[0] - 256))
        assert estimates[2] - 256 == pytest.approx(10 * (estimates[1] - 256))
        assert estimates[0] == 256 + (2 * 100000 * 192 + 2 * 100000 * 96) / 2**20
    first = run._estimate("ztf_epoch_join", "medium", ztf_parquet=path, ztf_row_groups=[1])
    second = run._estimate(
        "ztf_epoch_join_io", "extreme", rows=10**9, ztf_parquet=path, ztf_row_groups=[1]
    )
    assert first == second and first[1] is False
    assert first[0] == lj.estimate_linear_join("ztf_epoch_join", 10**9, ztf.ztf_layout(path, [1]))


def test_cli_worker_propagates_input_identity_and_row_groups():
    args = SimpleNamespace(
        seed=7,
        repeats=5,
        warmups=1,
        rows=16,
        ztf_parquet=Path("/tmp/tiny.parquet"),
        ztf_row_groups=[1, 3],
        expected_inputs_sha256="a" * 64,
    )
    command = run._worker_cmd(args, "ztf_epoch_join_io", "super", "rastropy")
    assert command[command.index("--worker") + 1] == "ztf_epoch_join_io"
    assert command[command.index("--expected-inputs-sha256") + 1] == "a" * 64
    assert command[command.index("--ztf-parquet") + 1] == "/tmp/tiny.parquet"
    assert command[command.index("--ztf-row-groups") + 1 :] == ["1", "3"]


def test_tiny_input_full_hash_guards_preserved(tmp_path):
    path = _parquet(tmp_path)
    args = SimpleNamespace(ztf_parquet=path, ztf_row_groups=[0])
    sources = run._input_files(args)
    assert sources["ztf_parquet"]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    initial = run._check_inputs(args)
    run._check_inputs(args, initial)
    with path.open("ab") as stream:
        stream.write(b"x")
    with pytest.raises((ValueError, RuntimeError)):
        run._check_inputs(args, initial)


def test_registry_missing_input_and_resource_skips_before_worker(tmp_path, monkeypatch):
    assert set(lj.LINEAR_JOIN_CASES) <= workloads.CASES.keys()
    monkeypatch.setattr(run, "_metadata", lambda *a: {"test_fixture_not_measurement": True})
    monkeypatch.setattr(
        run.subprocess, "run", lambda *a, **k: pytest.fail("timing worker forbidden")
    )
    output = tmp_path / "skips.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "benchmarks.run",
            "--tier",
            "super",
            "--cases",
            "ztf_epoch_join",
            "table_join_linear",
            "--rows",
            "10000000",
            "--max-memory-mib",
            "1",
            "--output",
            str(output),
        ],
    )
    run.main()
    rows = json.loads(output.read_text())["results"]
    assert len(rows) == 2 and all(row["status"] == "skipped" for row in rows)
    assert "no synthetic substitution" in rows[0]["reason"]
    if lj.linear_join_runtime_unavailable_reason() is None:
        assert "memory" in rows[1]["reason"]
    else:
        assert rows[1]["reason"] == lj.linear_join_runtime_unavailable_reason()


@PINNED_CONTROL_ORACLE
def test_control_rejects_many_many_before_original_indexer_or_construction(monkeypatch):
    from astropy.table import operations

    monkeypatch.setattr(
        operations._np_utils, "join_inner", lambda *a: pytest.fail("Cartesian allocation")
    )
    monkeypatch.setattr(rt, "_construct_join", lambda *a, **k: pytest.fail("output construction"))
    left, right = rt.Table({"id": [1, 1]}), rt.Table({"id": [1, 1]})
    with pytest.raises(ValueError, match="many-to-many"):
        lj.numpy_ranked_join(left, right, ["id"])


@PINNED_CONTROL_ORACLE
def test_control_calls_original_alias_preparation_exactly_once(monkeypatch):
    from astropy.table import operations

    left, right, keys, right_keys, _ = lj.synthetic_linear_tables(
        "table_join_linear_named_u64", 16, 7, rt.Table
    )
    original, calls = operations._join_keys_left_right, []

    def prepare(*args):
        calls.append((args[0] is left, args[1] is right, args[2:]))
        return original(*args)

    monkeypatch.setattr(operations, "_join_keys_left_right", prepare)
    control = lj.numpy_ranked_join(left, right, keys, right_keys=right_keys)
    assert calls == [(True, True, (None, keys, right_keys, None))]
    expected = at.join(left, right, keys_left=keys, keys_right=right_keys, join_type="outer")
    _strict(control, expected)


def test_control_refuses_unadmitted_numpy_version(monkeypatch):
    monkeypatch.setattr(np, "__version__", "0.0.unadmitted")
    with pytest.raises(RuntimeError, match="admitted NumPy 2.5.5"):
        lj._structured_rank_order(np.array([0, 1], dtype="u8"))


def test_observed_scalar_duplicate_rejected_before_epoch_payload_decode(tmp_path, monkeypatch):
    path = _parquet(tmp_path, duplicate=True)
    monkeypatch.setattr(ztf, "iter_ztf_batches", lambda *a, **k: pytest.fail("epoch decoding"))
    with pytest.raises(ValueError, match="unique complete right"):
        lj.ztf_epoch_tables(path, None, rt.Table)


def test_registry_missing_and_conflicting_observed_inputs_are_explicit(tmp_path):
    with pytest.raises(ValueError, match="require --ztf-parquet"):
        workloads.build("ztf_epoch_join", "smoke")
    with pytest.raises(ValueError, match="mutually exclusive"):
        workloads.build(
            "ztf_epoch_join",
            "smoke",
            ztf_parquet=tmp_path / "not-opened.parquet",
            photometry_archive=tmp_path / "not-opened.tar.gz",
        )
