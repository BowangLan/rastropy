"""Observed ZTF workflow/control and runner contracts using tiny local Parquet.

No network or published ZTF shard is required. Float32 comparisons inspect bits,
and runner timing is stubbed where the test concerns propagation rather than
performance. The original file and observation counts are never enlarged.
"""

import hashlib
import json
import subprocess
import sys
import warnings
from argparse import Namespace
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from numpy.testing import assert_array_equal
from test_ztf_inputs import object_row, parquet, pq

from benchmarks import run, workloads, ztf
from benchmarks.workloads import Workload, _NumpyExactLengthReduction, _ztf_table, build
from rastropy import capture_dispatch, use_backend
from rastropy._config import acceleration_enabled
from rastropy.table import Table

CASES = ("ztf_group", "ztf_unique", "ztf_catalog", "ztf_catalog_io")


def bits_equal(actual, expected):
    actual, expected = np.asarray(actual), np.asarray(expected)
    assert actual.dtype == expected.dtype and actual.shape == expected.shape
    assert actual.dtype.kind == "f" and actual.dtype.itemsize in (4, 8)
    word = np.dtype(f"u{actual.dtype.itemsize}")
    assert_array_equal(actual.view(word), expected.view(word))


def toy_rows():
    # Duplicate IDs across separate row groups must merge; different filters
    # must remain separate. Proposed quality keeps negative magnitudes and
    # preserves exact wide IDs instead of applying another survey's sentinel.
    return [
        object_row(
            2**53 + 1,
            times=(1, 2, 3, 4, 5),
            mag=[17.000001907348633, 17.25, -99.99, 18.0, 17.5],
            magerr=[0.125, 0.25, 0.5, -1.0, 0.125],
        ),
        object_row(17, times=(6, 7, 8), filterid=2, mag=[18.0, 18.25, 18.5], catflags=[0, 1, 0]),
        object_row(
            2**53 + 1, times=(9, 10, 11, 12), mag=[17.75, 17.000003814697266, 17.125, 17.625]
        ),
        object_row(2**53 + 1, times=(13, 14), filterid=2, mag=[16.5, 16.75]),
        object_row(2**63 - 1, times=(15,), mag=[19.0]),
        object_row(29, times=(16, 17, 18), mag=[20.0, 20.5, 21.0], catflags=[1, 1, 1]),
    ]


def make_toy(tmp_path):
    return parquet(tmp_path, rows=toy_rows(), row_group_size=2)


def expected_selected(rows, indices):
    columns = {name: [] for name in ("objectid", "filterid", "mag", "magerr")}
    for index in indices:
        row = rows[index]
        for point in range(row["nepochs"]):
            lightcurve = row["lightcurve"]
            if (
                np.isfinite(lightcurve["hmjd"][point])
                and np.isfinite(lightcurve["mag"][point])
                and np.isfinite(lightcurve["magerr"][point])
                and lightcurve["magerr"][point] > 0
                and lightcurve["catflags"][point] == 0
            ):
                columns["objectid"].append(row["objectid"])
                columns["filterid"].append(row["filterid"])
                columns["mag"].append(lightcurve["mag"][point])
                columns["magerr"].append(lightcurve["magerr"][point])
    return {
        name: np.asarray(value, dtype=dtype)
        for (name, value), dtype in zip(columns.items(), ["i8", "i1", "f4", "f4"])
    }


@pytest.mark.parametrize("function", [np.median, np.std])
@pytest.mark.parametrize("dtype", ["f4", "f8", ">f4", ">f8"])
@pytest.mark.parametrize("strided", [False, True])
def test_exact_length_batches_preserve_ragged_float_bits_and_input_state(
    monkeypatch, function, dtype, strided
):
    lengths = np.array([31, 1, 2, 31, 2, 4096, 1, 17, 17, 7], dtype=np.intp)
    starts = np.r_[0, np.cumsum(lengths)[:-1]].astype(np.intp)
    values = np.random.default_rng(13).normal(17, 0.2, int(lengths.sum())).astype(dtype)
    if strided:
        storage = np.empty(values.size * 2, dtype=values.dtype)
        storage[::2] = values
        values = storage[::2]
    saved_values, saved_starts = values.copy(), starts.copy()
    values.flags.writeable = starts.flags.writeable = False
    calls = []

    def compiled(block, axis):
        assert axis == 1 and block.ndim == 2
        assert block.dtype == values.dtype and np.isfinite(block).all()
        calls.append(block.shape)
        return function(block, axis=axis)

    # Instrument the exported NumPy entry point. Ordinary external callbacks
    # remain outside the constructor domain and have a separate rejection test.
    monkeypatch.setattr(np, function.__name__, compiled)
    with warnings.catch_warnings(record=True) as caught:
        actual = _NumpyExactLengthReduction(compiled).reduceat(values, starts)
    expected = np.array(
        [function(values[start : start + length]) for start, length in zip(starts, lengths)]
    )
    assert not caught
    bits_equal(actual, expected)
    assert sorted(calls) == sorted((int((lengths == n).sum()), int(n)) for n in np.unique(lengths))
    assert sum(count * width for count, width in calls) == values.size  # No padded elements.
    assert_array_equal(values, saved_values)
    assert_array_equal(starts, saved_starts)
    assert not values.flags.writeable and not starts.flags.writeable
    assert not np.shares_memory(actual, values)


@pytest.mark.parametrize(
    "starts",
    [
        [],
        [1, 4],
        [0, 0, 4],
        [0, 5, 4],
        [-1, 4],
        [0, -1],
        [0, 8],
        [0, 9],
        np.array([0, np.iinfo(np.intp).min], dtype=np.intp),
        np.array([0, 2**63], dtype=np.uint64),
        np.array([0, 2**64 - 1], dtype=np.uint64),
        np.array([0.0, 4.0]),
        np.array([False, True]),
        np.array([[0, 4]]),
        np.array(0),
    ],
)
def test_exact_length_control_rejects_invalid_partition_before_algorithm(monkeypatch, starts):
    def forbidden(*args, **kwargs):
        pytest.fail("invalid partition reached the reduction")

    monkeypatch.setattr(np, "std", forbidden)
    with pytest.raises(ValueError):
        _NumpyExactLengthReduction(forbidden).reduceat(np.arange(8, dtype=np.float32), starts)


@pytest.mark.parametrize(
    "values",
    [
        np.array([], dtype=np.float32),
        np.array(1.0),
        np.ones((2, 2)),
        np.array([1.0, np.nan], dtype=np.float32),
        np.array([1.0, np.inf]),
        np.array([1.0, -np.inf]),
        np.array([1.0, 2.0], dtype=np.float16),
        np.array([1, 2], dtype=np.int64),
        np.array([True, False]),
        np.array([1 + 0j, 2 + 0j]),
        np.array([1.0, 2.0], dtype=object),
    ],
)
def test_exact_length_control_rejects_nonfinite_or_unsupported_values(values):
    with pytest.raises(ValueError):
        _NumpyExactLengthReduction(np.std).reduceat(values, np.array([0], dtype=np.intp))


def test_exact_length_maximum_group_is_inclusive_and_rejects_before_reduction(monkeypatch):
    calls = []
    original = np.median

    def compiled(block, axis):
        calls.append(block.shape)
        return original(block, axis=axis)

    monkeypatch.setattr(np, "median", compiled)
    reducer = _NumpyExactLengthReduction(compiled)
    reducer.reduceat(np.arange(4096, dtype=np.float32), np.array([0], dtype=np.intp))
    assert calls == [(1, 4096)]
    calls.clear()
    with pytest.raises(ValueError, match="1..4096"):
        reducer.reduceat(np.arange(4097, dtype=np.float32), np.array([0], dtype=np.intp))
    assert not calls


@pytest.mark.parametrize(
    "function",
    [None, np.mean, np.nanmedian, np.nanstd, partial(np.std, ddof=1), lambda x: np.std(x)],
)
def test_constructor_rejects_other_reducers_and_wrappers(function):
    with pytest.raises(ValueError, match="ordinary median/std only"):
        _NumpyExactLengthReduction(function)


@pytest.mark.parametrize("function", [np.median, np.std])
@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize(
    "policy", [{"divide": "ignore"}, {"over": "ignore"}, {"under": "warn"}, {"invalid": "raise"}]
)
def test_nondefault_error_policy_uses_original_group_order_without_changing_state(
    monkeypatch, function, dtype, policy
):
    values = np.array([17, 17.125, 17.25, 18, 19, 19.125, 19.25, 19.5, 20, 20.125], dtype=dtype)
    starts = np.array([0, 3, 4, 8], dtype=np.intp)
    lengths = [3, 1, 4, 2]  # Deliberately not sorted by group length.
    calls = []

    def traced(group, axis=None):
        calls.append((group.shape, axis, group.copy()))
        return function(group, axis=axis)

    monkeypatch.setattr(np, function.__name__, traced)
    initial = np.geterr()
    with np.errstate(**policy):
        expected_policy = np.geterr()
        actual = _NumpyExactLengthReduction(traced).reduceat(values, starts)
        expected = np.array(
            [function(values[start : start + length]) for start, length in zip(starts, lengths)]
        )
        assert np.geterr() == expected_policy
    assert np.geterr() == initial
    bits_equal(actual, expected)
    assert [(shape, axis) for shape, axis, group in calls] == [((n,), None) for n in lengths]
    for (_, _, group), start, length in zip(calls, starts, lengths):
        bits_equal(group, values[start : start + length])


def test_nondefault_overflow_callback_multiplicity_and_callback_identity_are_preserved():
    values = np.array([1e30, -1e30, 17, 1e30, -1e30], dtype=np.float32)
    starts = np.array([0, 2, 3], dtype=np.intp)
    original_callback = np.geterrcall()
    reference_calls, control_calls = [], []
    try:
        np.seterrcall(lambda error, flag: reference_calls.append((error, flag)))
        with np.errstate(over="call"):
            expected = np.array([np.std(values[:2]), np.std(values[2:3]), np.std(values[3:])])

        def callback(error, flag):
            control_calls.append((error, flag))

        np.seterrcall(callback)
        with np.errstate(over="call"):
            actual = _NumpyExactLengthReduction(np.std).reduceat(values, starts)
            assert np.geterrcall() is callback
        bits_equal(actual, expected)
        assert control_calls == reference_calls == [("overflow", 2), ("overflow", 2)]
    finally:
        np.seterrcall(original_callback)
    assert np.geterrcall() is original_callback


def test_nondefault_raise_stops_at_the_same_original_group(monkeypatch):
    values = np.array([17, 1e30, -1e30, 18, 19, 20], dtype=np.float32)
    starts = np.array([0, 1, 3], dtype=np.intp)
    original = np.std
    calls = []

    def traced(group, axis=None):
        calls.append(group.copy())
        return original(group, axis=axis)

    monkeypatch.setattr(np, "std", traced)
    with np.errstate(over="raise"):
        with pytest.raises(FloatingPointError) as reference_error:
            [original(values[:1]), original(values[1:3]), original(values[3:])]
        with pytest.raises(FloatingPointError) as actual_error:
            _NumpyExactLengthReduction(np.std).reduceat(values, starts)
    assert str(actual_error.value) == str(reference_error.value)
    assert [group.shape for group in calls] == [(1,), (2,)]
    bits_equal(calls[0], values[:1])
    bits_equal(calls[1], values[1:3])


@pytest.mark.parametrize("dtype", ["i1", "u1", ">i8", "u8"])
def test_valid_integer_starts_keep_their_dtype_byteorder_and_readonly_state(dtype):
    values = np.array([17.0, 17.125, 18.0, 18.125, 18.25, 18.5, 19.0, 20.0], dtype="f4")
    starts = np.array([0, 2, 7], dtype=dtype)
    saved = starts.copy()
    starts.flags.writeable = False
    actual = _NumpyExactLengthReduction(np.std).reduceat(values, starts)
    expected = np.array([np.std(values[:2]), np.std(values[2:7]), np.std(values[7:])])
    bits_equal(actual, expected)
    assert starts.dtype == saved.dtype
    assert_array_equal(starts, saved)
    assert not starts.flags.writeable


@pytest.mark.parametrize(
    "row_groups,indices", [(None, range(6)), ([1], [2, 3]), ([0, 2], [0, 1, 4, 5])]
)
def test_selected_whole_row_groups_keep_original_float32_ids_units_and_actual_sizes(
    tmp_path, row_groups, indices
):
    path = make_toy(tmp_path)
    original = hashlib.sha256(path.read_bytes()).hexdigest()
    table, description, maximum = _ztf_table(path, row_groups, Table)
    expected = expected_selected(toy_rows(), indices)
    assert table.colnames == ["objectid", "filterid", "mag", "magerr"]
    for name in table.colnames:
        assert table[name].dtype == expected[name].dtype
        assert_array_equal(table[name], expected[name])
        if name in ("mag", "magerr"):
            bits_equal(table[name], expected[name])
            assert str(table[name].unit) == "mag"
            assert "float32" in table[name].description
    pairs = list(zip(map(int, expected["objectid"]), map(int, expected["filterid"])))
    lengths = [pairs.count(pair) for pair in set(pairs)]
    assert maximum == max(lengths)
    assert table.meta["selected_observations"] == len(table) == len(pairs)
    assert table.meta["instrumental_object_filter_groups"] == len(set(pairs))
    assert table.meta["layout"]["row_groups"] == ([0, 1, 2] if row_groups is None else row_groups)
    assert "not an official" in table.meta["quality_policy_status"]
    assert "no deduplication, repetition or promotion" in table.meta["recipe"]
    assert "whole row groups=" in description and "original float32" in description
    assert hashlib.sha256(path.read_bytes()).hexdigest() == original


@pytest.mark.parametrize("case", CASES)
def test_ztf_workload_reference_candidate_and_control_match_exactly_without_synthetic_rng(
    tmp_path, monkeypatch, case
):
    path = make_toy(tmp_path)

    class NoSynthetic:
        def __getattr__(self, name):
            raise AssertionError(f"observed fixture used synthetic RNG method {name}")

    monkeypatch.setattr(np.random, "default_rng", lambda *a, **k: NoSynthetic())
    original_group = workloads._numpy_group_by

    def reference_control_group(*args):
        assert not acceleration_enabled(), "named control must force the reference backend"
        return original_group(*args)

    monkeypatch.setattr(workloads, "_numpy_group_by", reference_control_group)
    workload = build(case, "extreme", rows=100_000_000, ztf_parquet=path, ztf_row_groups=[1])
    assert workload.elements == 6 and workload.rtol == workload.atol == 0
    assert workload.category == "catalog"
    assert "whole row groups=[1]" in workload.description
    expected = workload.reference()
    run.assert_parity(workload.candidate(), expected, 0, 0)
    assert len(workload.controls) == 1
    with use_backend("auto"), capture_dispatch() as routes:
        controlled = next(iter(workload.controls.values()))()
    assert not any(backend == "rust" for operation, backend, reason in routes)
    run.assert_parity(controlled, expected, 0, 0)
    if case == "ztf_group":
        assert_array_equal(controlled["indices"], expected["indices"])
        run.assert_parity(controlled["keys"], expected["keys"], 0, 0)
    elif case.startswith("ztf_catalog"):
        for name in ("mag", "magerr", "mag_scatter"):
            assert controlled[name].dtype == np.dtype("f4")
            assert str(controlled[name].unit) == "mag"
            bits_equal(controlled[name], expected[name])


def test_large_ragged_original_float32_control_matches_astropy_column_reductions(tmp_path):
    # 128 groups and >4096 observations admit native grouping/reductions while
    # varying lengths exercise independent exact-length batching.
    lengths = [29 + index % 9 for index in range(128)]
    rows = []
    for index, length in enumerate(lengths):
        values = 17 + (np.arange(length, dtype=np.float32) - length / 2) * np.float32(0.001)
        rows.append(
            object_row(
                2**53 + 1 + index,
                times=list(range(length)),
                filterid=1 + index % 2,
                mag=values.tolist(),
            )
        )
    path = parquet(tmp_path, rows=rows, row_group_size=32)
    workload = build("ztf_catalog", "smoke", ztf_parquet=path)
    assert workload.elements == sum(lengths) > 4096
    expected = workload.reference()
    with capture_dispatch() as routes:
        actual = workload.candidate()
    assert any(op == "table.group_by" and backend == "rust" for op, backend, reason in routes)
    # Float32 reduction order is admitted only for the pinned NumPy profile;
    # integer grouping above remains independently supported on NumPy 2.4.
    expected_aggregate_backend = (
        "rust" if np.__version__ == "2.5.5" and np.getbufsize() == 8192 else "astropy"
    )
    aggregate_backends = {
        backend for op, backend, reason in routes if op == "table.groups.aggregate"
    }
    assert aggregate_backends == {expected_aggregate_backend}, routes
    run.assert_parity(actual, expected, 0, 0)
    with use_backend("auto"), capture_dispatch() as routes:
        control = next(iter(workload.controls.values()))()
    assert not any(backend == "rust" for op, backend, reason in routes)
    run.assert_parity(control, expected, 0, 0)
    for name in ("mag", "magerr", "mag_scatter"):
        bits_equal(actual[name], expected[name])
        bits_equal(control[name], expected[name])


@pytest.mark.parametrize("case", ["ztf_catalog", "ztf_catalog_io"])
def test_algorithm_setup_and_io_included_calls_have_distinct_read_boundaries(
    tmp_path, monkeypatch, case
):
    path = make_toy(tmp_path)
    original = workloads._ztf_table
    constructed = []

    def materialize(*args):
        result = original(*args)
        constructed.append(result[0])
        return result

    monkeypatch.setattr(workloads, "_ztf_table", materialize)
    workload = build(case, "smoke", ztf_parquet=path)
    assert len(constructed) == 1
    calls = [workload.reference, workload.candidate, *workload.controls.values()]
    first = workload.reference()
    for call in calls * 2:
        run.assert_parity(call(), first, 0, 0)
    assert len(constructed) == (8 if case.endswith("_io") else 1)
    for name in ("objectid", "filterid", "mag", "magerr"):
        for current in constructed[1:]:
            assert not np.shares_memory(current[name], constructed[0][name])


def test_repeated_object_filter_group_over_control_limit_is_not_given_a_numpy_control(tmp_path):
    rows = [object_row(42, times=list(range(2048))), object_row(42, times=list(range(2049)))]
    path = parquet(tmp_path, rows=rows, row_group_size=1)
    table, description, maximum = _ztf_table(path, [0, 1], Table)
    assert maximum == len(table) == 4097
    assert table.meta["instrumental_object_filter_groups"] == 1
    assert "visits/group=4097..4097" in description
    for case in ("ztf_catalog", "ztf_catalog_io"):
        assert build(case, "smoke", ztf_parquet=path).controls is None


def test_empty_quality_selection_is_a_failure_and_never_synthesizes_measurements(tmp_path):
    path = parquet(tmp_path, rows=[object_row(catflags=[1, 1, 1])])
    with pytest.raises(ValueError, match="no ZTF observations"):
        _ztf_table(path, None, Table)


def worker_args(path, **overrides):
    defaults = dict(
        worker="ztf_catalog",
        tier="extreme",
        seed=19,
        repeats=1,
        warmups=0,
        image_fits=None,
        catalog_fits=None,
        memory_backend=None,
        ztf_parquet=path,
        ztf_row_groups=[1],
    )
    return Namespace(**(defaults | overrides))


@pytest.mark.parametrize("memory_backend", [None, "astropy", "rastropy"])
@pytest.mark.parametrize("case", ["ztf_catalog", "ztf_catalog_io"])
@pytest.mark.parametrize("batch_objects", [65536, 8192, 1])
def test_worker_propagates_observed_path_and_whole_group_selection(
    tmp_path, monkeypatch, memory_backend, case, batch_objects
):
    path = make_toy(tmp_path)
    selections = []
    original = ztf.iter_ztf_batches

    def batches(*args, **kwargs):
        selections.append((kwargs.get("row_groups"), kwargs.get("batch_objects")))
        yield from original(*args, **kwargs)

    monkeypatch.setattr(ztf, "iter_ztf_batches", batches)
    monkeypatch.setattr(run, "_check_source", lambda expected=None: "source")
    monkeypatch.setattr(run, "_check_runtime", lambda expected=None: "runtime")
    monkeypatch.setattr(run, "_sample", lambda call: 1.0)
    monkeypatch.setattr(run, "_bootstrap_speedup", lambda *args: [1.0, 1.0])
    result = run.worker(
        worker_args(
            path, worker=case, memory_backend=memory_backend, ztf_batch_objects=batch_objects
        )
    )
    reads = 1 if case == "ztf_catalog" else 4 if memory_backend is None else 2
    assert selections == [([1], batch_objects)] * reads
    assert result["ztf_batch_objects"] == batch_objects
    if memory_backend is None:
        assert result["elements"] == 6 and result["status"] == "passed"
        assert result["parity"]["rtol"] == result["parity"]["atol"] == 0
    else:
        assert result["peak_rss_mib"] > 0 and result["peak_growth_mib"] >= 0
    assert result["source_sha256"] == "source" and result["runtime_sha256"] == "runtime"


@pytest.mark.parametrize("function", [np.median, np.std])
@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_finite_overflow_control_preserves_two_warnings_and_passes_the_gate(
    monkeypatch, function, dtype
):
    # Out-of-bound arithmetic uses ordinary calls in original group order,
    # retaining two warnings rather than coalescing them in one matrix call.
    if function is np.median:
        value = dtype(np.finfo(dtype).max * 0.75)
        values = np.array([value] * 4, dtype=dtype)
    else:
        value = 1e30 if dtype is np.float32 else 1e200
        values = np.array([value, -value, value, -value], dtype=dtype)
    starts = np.array([0, 2], dtype=np.intp)

    def reference_call():
        return np.array([function(values[:2]), function(values[2:])])

    def compiled_control():
        return _NumpyExactLengthReduction(function).reduceat(values, starts)

    expected, reference_warnings = run._evaluate(reference_call)
    controlled, control_warnings = run._evaluate(compiled_control)
    bits_equal(controlled, expected)
    assert control_warnings == reference_warnings
    assert len(control_warnings) == 2
    assert all(category == "builtins.RuntimeWarning" for category, message in control_warnings)
    fixture = Workload(
        "ztf_catalog",
        reference_call,
        reference_call,
        len(values),
        rtol=0,
        atol=0,
        controls={"numpy_lexsort_exact_length_pipeline": compiled_control},
    )
    monkeypatch.setattr(run, "build", lambda *args: fixture)
    monkeypatch.setattr(run, "_check_source", lambda expected=None: "source")
    monkeypatch.setattr(run, "_check_runtime", lambda expected=None: "runtime")
    sampled = []
    monkeypatch.setattr(run, "_sample", lambda call: sampled.append(call) or 1.0)
    monkeypatch.setattr(run, "_bootstrap_speedup", lambda *args: [1.0, 1.0])
    result = run.worker(worker_args(None))
    assert result["status"] == "passed" and len(sampled) == 4
    assert result["parity"]["warnings"] == reference_warnings
    control = result["algorithm_controls"]["numpy_lexsort_exact_length_pipeline"]
    assert control["parity"]["warnings"] == reference_warnings


def cli(monkeypatch, tmp_path, *options):
    monkeypatch.chdir(Path(run.__file__).resolve().parents[1])
    destination = tmp_path / "report.json"
    monkeypatch.setattr(sys, "argv", ["benchmark", "--output", str(destination), *options])
    return destination


@pytest.mark.parametrize("memory", [False, True])
@pytest.mark.parametrize("batch_objects", [None, 8192])
def test_cli_propagates_input_groups_and_optional_memory_children(
    tmp_path, monkeypatch, memory, batch_objects
):
    path = make_toy(tmp_path)
    destination = cli(
        monkeypatch,
        tmp_path,
        "--cases",
        "ztf_catalog",
        "--tier",
        "extreme",
        "--ztf-parquet",
        str(path),
        "--ztf-row-groups",
        "1",
        *(["--ztf-batch-objects", str(batch_objects)] if batch_objects is not None else []),
        *(["--memory"] if memory else []),
    )
    launched = []
    expected_inputs = run._check_inputs(Namespace(ztf_parquet=path, ztf_row_groups=[1]))
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: "test")

    def child(command, **kwargs):
        assert command[command.index("--ztf-parquet") + 1] == str(path.resolve())
        assert command[command.index("--ztf-row-groups") + 1 :] == ["1"]
        assert command[command.index("--ztf-batch-objects") + 1] == str(batch_objects or 65536)
        assert "--expected-source-sha256" in command and "--expected-runtime-sha256" in command
        assert command[command.index("--expected-inputs-sha256") + 1] == expected_inputs
        backend = (
            command[command.index("--memory-backend") + 1]
            if "--memory-backend" in command
            else None
        )
        launched.append(backend)
        result = (
            {"peak_rss_mib": 10, "peak_growth_mib": 1}
            if backend
            else {"status": "passed", "case": "ztf_catalog", "tier": "extreme"}
        )
        return SimpleNamespace(stdout=json.dumps(result))

    monkeypatch.setattr(subprocess, "run", child)
    run.main()
    payload = json.loads(destination.read_text())
    assert launched == ([None, "astropy", "rastropy"] if memory else [None])
    assert payload["metadata"]["ztf_row_groups"] == [1]
    assert payload["metadata"]["ztf_batch_objects"] == (batch_objects or 65536)
    assert payload["metadata"]["benchmark_options"]["memory_requested"] is memory
    source = payload["metadata"]["sources"]["ztf_parquet"]
    assert source == {
        "path": str(path.resolve()),
        "bytes": path.stat().st_size,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    assert payload["metadata"]["inputs_sha256"] == expected_inputs
    assert ("memory" in payload["results"][0]) is memory


def test_estimates_use_selected_row_group_metadata_not_requested_synthetic_tier(
    tmp_path, monkeypatch
):
    path = make_toy(tmp_path)

    def forbidden(*args, **kwargs):
        pytest.fail("resource estimation decoded observations")

    monkeypatch.setattr(pq.ParquetFile, "read_row_group", forbidden)
    monkeypatch.setattr(pq.ParquetFile, "read", forbidden)
    for case in CASES:
        small = run._estimate(case, "smoke", ztf_parquet=path, ztf_row_groups=[1])
        huge = run._estimate(
            case, "extreme", rows=100_000_000, ztf_parquet=path, ztf_row_groups=[1]
        )
        assert small == huge
        assert 256 < small[0] < 257 and small[1] is False
        assert run._estimate(case, "smoke", ztf_parquet=path)[0] > small[0]


def test_memory_gate_precedes_decoder_fixture_and_child_launch(tmp_path, monkeypatch):
    path = make_toy(tmp_path)
    destination = cli(
        monkeypatch,
        tmp_path,
        "--cases",
        *CASES,
        "--ztf-parquet",
        str(path),
        "--ztf-row-groups",
        "1",
        "--max-memory-mib",
        "1",
        "--memory",
    )

    def forbidden(*args, **kwargs):
        pytest.fail("resource-rejected input reached decoder/fixture/child")

    monkeypatch.setattr(pq.ParquetFile, "read_row_group", forbidden)
    monkeypatch.setattr(pq.ParquetFile, "read", forbidden)
    monkeypatch.setattr(ztf, "iter_ztf_batches", forbidden)
    monkeypatch.setattr(run, "build", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: "test")
    run.main()
    results = json.loads(destination.read_text())["results"]
    assert [result["case"] for result in results] == list(CASES)
    assert all(
        result["status"] == "skipped" and "memory budget" in result["reason"] for result in results
    )


def test_missing_observed_input_is_explicitly_skipped_without_estimate_or_synthetic_build(
    tmp_path, monkeypatch
):
    destination = cli(monkeypatch, tmp_path, "--cases", *CASES, "--tier", "extreme")

    def forbidden(*args, **kwargs):
        pytest.fail("missing observed input was estimated, built or launched")

    monkeypatch.setattr(run, "_estimate", forbidden)
    monkeypatch.setattr(run, "build", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: "test")
    run.main()
    results = json.loads(destination.read_text())["results"]
    assert len(results) == len(CASES)
    assert all(
        result["status"] == "skipped"
        and "no synthetic substitution" in result["reason"]
        and "speedup" not in result
        and "elements" not in result
        for result in results
    )
    with pytest.raises(ValueError, match="require --ztf-parquet"):
        build("ztf_catalog", "extreme")


@pytest.mark.parametrize(
    "options",
    [
        ["--ztf-row-groups", "0"],
        ["--ztf-parquet", "not-opened.parquet", "--photometry-archive", "not-opened.tar.gz"],
        ["--ztf-batch-objects", "8192"],
        ["--ztf-parquet", "not-opened.parquet", "--ztf-batch-objects", "0"],
        ["--ztf-parquet", "not-opened.parquet", "--ztf-batch-objects", "65537"],
        ["--ztf-parquet", "not-opened.parquet", "--ztf-batch-objects", "1.5"],
        [
            "--cases",
            "ztf_object_join",
            "--ztf-parquet",
            "not-opened.parquet",
            "--ztf-batch-objects",
            "8192",
        ],
        [
            "--worker",
            "ztf_object_join_io",
            "--ztf-parquet",
            "not-opened.parquet",
            "--ztf-batch-objects",
            "8192",
        ],
    ],
)
def test_ambiguous_inputs_are_cli_errors_before_open_or_metadata(tmp_path, monkeypatch, options):
    cli(monkeypatch, tmp_path, *options)
    monkeypatch.setattr(run, "_metadata", lambda *a: pytest.fail("parser error reached metadata"))
    with pytest.raises(SystemExit) as error:
        run.main()
    assert error.value.code == 2


def test_direct_ztf_and_sesar_inputs_are_mutually_exclusive_before_decode(tmp_path, monkeypatch):
    path = make_toy(tmp_path)
    monkeypatch.setattr(workloads, "_ztf_table", lambda *a: pytest.fail("ambiguous input decoded"))
    with pytest.raises(ValueError, match="mutually exclusive"):
        build("ztf_catalog", "smoke", ztf_parquet=path, photometry_archive="not-opened.tar.gz")


@pytest.mark.parametrize("case", ["ztf_object_join", "ztf_object_join_io"])
def test_scalar_only_object_joins_reject_nondefault_nested_batch_setting(case):
    with pytest.raises(ValueError, match="scalar-only"):
        build(case, "smoke", ztf_parquet="not-opened.parquet", ztf_batch_objects=8192)


@pytest.mark.parametrize("batch_objects", [1, 2, 65536])
def test_masked_catalog_keeps_point_slots_and_omits_unobserved_objects(tmp_path, batch_objects):
    path = make_toy(tmp_path)
    raw, description, maximum = _ztf_table(path, None, Table, batch_objects, masked=True)
    assert raw.meta["raw_observations"] == 18
    assert raw.meta["selected_observations"] == 15
    assert raw.meta["masked_observations"] == 2
    assert raw.meta["usable_observations"] == 13
    assert maximum == 9 and "2 masked visits" in description
    for name in ("mag", "magerr"):
        assert_array_equal(np.flatnonzero(raw[name].mask), [3, 6])
    assert np.asarray(raw["magerr"])[3] == -1
    assert np.asarray(raw["mag"])[6] == 18.25
    assert not np.shares_memory(raw["mag"].mask, raw["magerr"].mask)
    workload = build(
        "ztf_catalog_masked", "smoke", ztf_parquet=path, ztf_batch_objects=batch_objects
    )
    expected = workload.reference()
    run.assert_parity(workload.candidate(), expected, 0, 0)
    run.assert_parity(next(iter(workload.controls.values()))(), expected, 0, 0)
    assert_array_equal(expected["objectid"], [17, 2**53 + 1, 2**53 + 1, 2**63 - 1])
    assert_array_equal(expected["filterid"], [2, 1, 2, 1])
    assert not expected["mag"].mask.any()
    assert expected["mag"].dtype == np.dtype("f4")
    assert expected["mag"][0] == 18.25


def test_real_mask_recipe_many_objects_uses_original_float32_values(tmp_path):
    rows = [
        object_row(
            2**53 + i,
            times=range(35),
            mag=[1.75 + i / 128 + j / 32 for j in range(35)],
            catflags=[int((j + i) % 5 == 0) for j in range(35)],
        )
        for i in range(128)
    ]
    path = parquet(tmp_path, rows=rows, row_group_size=31)
    workload = build("ztf_catalog_masked", "smoke", ztf_parquet=path, ztf_batch_objects=16)
    with capture_dispatch() as routes:
        actual = workload.candidate()
    expected = workload.reference()
    control = next(iter(workload.controls.values()))()
    run.assert_parity(actual, expected, 0, 0)
    run.assert_parity(control, expected, 0, 0)
    assert actual.meta["masked_observations"] == 128 * 7
    assert actual.meta["usable_observations"] == 128 * 28
    assert routes["table.group_by", "rust", ""] == 1
    eligible = np.__version__ == "2.5.5" and np.getbufsize() == 8192
    assert routes["table.groups.aggregate", "rust", "ma.median"] == 2 * eligible
