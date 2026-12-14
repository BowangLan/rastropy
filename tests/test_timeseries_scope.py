"""Staged original-class downsampling obligations; Root owns execution."""

import cProfile
import sys
import threading
import warnings
from contextvars import copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.table import Column
from astropy.time import Time
from astropy.timeseries import BinnedTimeSeries, TimeSeries, aggregate_downsample
from astropy.timeseries import downsample as d

import rastropy._timeseries_scope as p
from rastropy import use_backend

NATIVE = pytest.mark.skipif(
    not p._runtime_supported(), reason="qualified new native build required"
)
PREBOUND_AGGREGATE = aggregate_downsample


def dataset(dtype=np.float64, width=8, groups=64):
    data = (np.arange(width * groups, dtype=dtype) % 19 - 8) / dtype(4)
    starts = np.arange(0, data.size, width, dtype=np.intp)
    return data, starts


def capture(function, *args, **kwargs):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            answer = function(*args, **kwargs)
            error = None
        except Exception as failure:
            answer, error = None, (type(failure), str(failure))
    observed = [(type(w.message), str(w.message), w.filename, w.lineno) for w in caught]
    return answer, error, observed


def same_array(actual, expected):
    assert type(actual) is type(expected)
    assert actual.dtype == expected.dtype and actual.shape == expected.shape
    assert actual.strides == expected.strides and actual.flags == expected.flags
    assert type(actual.base) is type(expected.base)
    assert actual.tobytes() == expected.tobytes()
    if hasattr(actual, "mask"):
        assert np.array_equal(np.ma.getmaskarray(actual), np.ma.getmaskarray(expected))


def same_capture(actual, expected):
    assert actual[1:] == expected[1:]
    if actual[0] is not None:
        same_array(actual[0], expected[0])


def test_new_native_symbols_and_source_cannot_be_hidden_by_all_skips():
    if sys.version_info[:2] == (3, 12):
        assert p._SOURCE_OK and p._runtime_supported()
    else:
        assert not p._runtime_supported()
    assert p._numeric_policy() and np.getbufsize() == 8192
    for name, fn in p._EXPECTED_NATIVE:
        assert vars(p._NATIVE)[name] is fn and fn.__self__ is p._NATIVE


@NATIVE
def test_genuine_default_and_command_line_string_warning_filters_admit(monkeypatch):
    filters = [
        ("default", None, DeprecationWarning, "__main__", 0),
        ("ignore", "literal diagnostic", Warning, "literal.module", 0),
    ]
    with warnings.catch_warnings():
        monkeypatch.setattr(warnings, "filters", filters)
        assert p._warnings_ordinary()
        with p.accelerate_downsampling() as scope:
            assert scope.installed and d.reduceat is scope.wrapped
        assert scope.restored


@NATIVE
def test_warning_filter_custom_matcher_is_passive_without_callback(monkeypatch):
    class Matcher(str):
        def match(self, text):
            pytest.fail("admission must not invoke user warning matcher")

    with warnings.catch_warnings():
        monkeypatch.setattr(
            warnings, "filters", [("default", None, Warning, Matcher("__main__"), 0)]
        )
        assert not p._warnings_ordinary()
        with p.accelerate_downsampling() as scope:
            assert not scope.installed and d.reduceat is p._EXPECTED_ORIGINAL
        assert scope.restored


@NATIVE
@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("function", [np.nanmean, np.nanmedian])
@pytest.mark.parametrize("width", [1, 2, 7, 8, 129, 4096, 8192, 8193])
def test_supported_segment_shapes_values_and_storage(dtype, function, width):
    data, starts = dataset(dtype, width)
    before = data.tobytes(), starts.tobytes()
    expected = p._EXPECTED_ORIGINAL(data, starts, function)
    with p.accelerate_downsampling() as scope:
        actual = d.reduceat(data, starts, function)
    same_array(actual, expected)
    assert before == (data.tobytes(), starts.tobytes())
    assert scope.counts["accepted"] == scope.counts["native_attempts"] == 1
    assert scope.restored and d.reduceat is p._EXPECTED_ORIGINAL


@NATIVE
@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("function", [np.nanmean, np.nanmedian])
def test_nan_payloads_signed_zeros_readonly_and_warning_source_order(dtype, function):
    data, starts = dataset(dtype)
    data[::7] = np.nan
    data[8:16] = np.nan
    data[-8:] = np.nan
    data[16:24] = -0.0
    words = data.view(np.uint32 if dtype is np.float32 else np.uint64)
    words[15] = 0xFFC00031 if dtype is np.float32 else 0xFFF8000000000031
    words[-1] = 0x7FC00029 if dtype is np.float32 else 0x7FF8000000000029
    data.flags.writeable = starts.flags.writeable = False
    before = data.tobytes(), starts.tobytes()
    expected = capture(p._EXPECTED_ORIGINAL, data, starts, function)
    with p.accelerate_downsampling() as scope:
        actual = capture(d.reduceat, data, starts, function)
    same_capture(actual, expected)
    assert before == (data.tobytes(), starts.tobytes())
    assert scope.counts["accepted"] == 0 and scope.counts["all_nan_original_groups"] == 0
    assert len(actual[2]) == 2
    assert all(warning[2] == d.__file__ for warning in actual[2])


@NATIVE
@pytest.mark.parametrize("dtype", ["<f4", ">f4", "<f8", ">f8"])
@pytest.mark.parametrize("layout", ["contiguous", "strided", "reversed", "readonly", "unaligned"])
@pytest.mark.parametrize("function", [np.nanmean, np.nanmedian])
def test_endian_and_regular_layout_pack_preserves_reference(dtype, layout, function):
    data, starts = dataset(np.float32 if np.dtype(dtype).itemsize == 4 else np.float64)
    data = data.astype(dtype)
    data[::11] = np.nan
    if layout == "strided":
        carrier = np.repeat(data, 2)
        data = carrier[::2]
    elif layout == "reversed":
        data = data[::-1]
    elif layout == "readonly":
        data.flags.writeable = False
    elif layout == "unaligned":
        carrier = np.ndarray(data.shape, dtype=dtype, buffer=bytearray(data.nbytes + 1), offset=1)
        carrier[:] = data
        data = carrier
    before = data.tobytes(), data.dtype.str, data.strides, data.flags.writeable
    expected = capture(p._EXPECTED_ORIGINAL, data, starts, function)
    with p.accelerate_downsampling() as scope:
        actual = capture(d.reduceat, data, starts, function)
    same_capture(actual, expected)
    supported = function is np.nanmedian or np.dtype(dtype).isnative
    assert scope.counts["accepted"] == int(supported)
    if not supported:
        assert scope.counts["native_attempts"] == 0
        assert scope.fallbacks == {"buffered_mean_requires_original": 1}
    assert before == (data.tobytes(), data.dtype.str, data.strides, data.flags.writeable)


@NATIVE
@pytest.mark.parametrize("dtype", ["<i4", ">i4", "<i8", ">i8", ">u4"])
@pytest.mark.parametrize("function", [np.nanmean, np.nanmedian])
@pytest.mark.parametrize("lazy", [False, True])
def test_original_integer_column_first_group_metadata_and_float64_result(dtype, function, lazy):
    data = np.arange(512, dtype=dtype)
    expected_column = Column(
        data, name="cadenceno", format="{:10d}", meta={"target": ["finite", 1]}
    )
    actual_column = Column(data, name="cadenceno", format="{:10d}", meta={"target": ["finite", 1]})
    if lazy:
        vars(expected_column).pop("_meta", None)
        vars(actual_column).pop("_meta", None)
    else:
        expected_column.info.name
        actual_column.info.name
    expected_column.flags.writeable = actual_column.flags.writeable = False
    starts = np.arange(0, 512, 8, dtype=np.intp)
    before = actual_column.tobytes(), actual_column.dtype.str, actual_column.strides
    expected = p._EXPECTED_ORIGINAL(expected_column, starts, function)
    with p.accelerate_downsampling() as scope:
        actual = d.reduceat(actual_column, starts, function)
    same_array(actual, expected)
    assert actual.dtype == np.dtype("f8") and type(actual) is np.ndarray
    supported = function is np.nanmedian
    assert scope.counts["accepted"] == scope.counts["column_original_groups"] == int(supported)
    if not supported:
        assert scope.counts["native_attempts"] == 0
        assert scope.fallbacks == {"buffered_mean_requires_original": 1}
    assert "_meta" in vars(actual_column) and actual_column.meta == expected_column.meta
    assert (
        actual_column.name == expected_column.name
        and actual_column.format == expected_column.format
    )
    assert before == (actual_column.tobytes(), actual_column.dtype.str, actual_column.strides)


@NATIVE
def test_integer_column_precision_and_custom_metadata_use_entire_original_loop():
    starts = np.arange(0, 512, 8, dtype=np.intp)
    col = Column(np.arange(512, dtype=np.int64))
    col[10] = 2**53 + 1
    expected = p._EXPECTED_ORIGINAL(col, starts, np.nanmedian)
    with p.accelerate_downsampling() as scope:
        actual = d.reduceat(col, starts, np.nanmedian)
    same_array(actual, expected)
    assert scope.counts["accepted"] == 0
    events = []

    class Custom:
        def __deepcopy__(self, memo):
            events.append("copied")
            return self

    col = Column(np.arange(512), meta={"custom": Custom()})
    events.clear()
    expected = p._EXPECTED_ORIGINAL(col, starts, np.nanmedian)
    expected_events = list(events)
    events.clear()
    with p.accelerate_downsampling() as scope:
        actual = d.reduceat(col, starts, np.nanmedian)
    same_array(actual, expected)
    assert events == expected_events and events
    assert scope.counts["native_attempts"] == 0


@NATIVE
@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("function", [np.nanmean, np.nanmedian])
def test_partial_nan_and_signed_zero_groups_reach_native(dtype, function):
    data, starts = dataset(dtype)
    data[::7] = np.nan
    data[8:16] = -0.0
    expected = capture(p._EXPECTED_ORIGINAL, data, starts, function)
    with p.accelerate_downsampling() as scope:
        actual = capture(d.reduceat, data, starts, function)
    same_capture(actual, expected)
    assert scope.counts["accepted"] == 1 and not scope.counts["all_nan_original_groups"]


@NATIVE
@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_exact_official_ignored_nanmedian_replays_first_registry_and_copies_all_payloads(dtype):
    data, starts = dataset(dtype)
    data[8:16] = np.nan
    data[-8:] = np.nan
    data.view(np.uint32 if dtype is np.float32 else np.uint64)[-1] = (
        0xFFC00031 if dtype is np.float32 else 0xFFF8000000000031
    )
    missing = object()
    saved = vars(d).get("__warningregistry__", missing)
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.filterwarnings("ignore", message="All-NaN slice encountered")
            d.__warningregistry__ = {}
            expected = p._EXPECTED_ORIGINAL(data, starts, np.nanmedian)
            expected_registry = dict(d.__warningregistry__)
            assert caught == []
            d.__warningregistry__ = {}
            with p.accelerate_downsampling() as scope:
                assert p._official_ignore() is not None
                actual = d.reduceat(data, starts, np.nanmedian)
            same_array(actual, expected)
            assert caught == [] and d.__warningregistry__ == expected_registry
            assert scope.counts["accepted"] == 1
            assert scope.counts["all_nan_original_groups"] == 1
            assert scope.counts["ignored_all_nan_native_groups"] == 1
    finally:
        if saved is missing:
            vars(d).pop("__warningregistry__", None)
        else:
            d.__warningregistry__ = saved


@NATIVE
@pytest.mark.parametrize("function", [np.nanmean, np.nanmedian])
@pytest.mark.parametrize(
    "policy", ["default", "always", "error", "broad_ignore", "specific_runtime_ignore"]
)
def test_all_nan_with_unadmitted_warning_policy_uses_whole_original(function, policy):
    data, starts = dataset()
    data[:8] = np.nan
    data[-8:] = np.nan
    with warnings.catch_warnings(record=True):
        if policy == "broad_ignore":
            warnings.simplefilter("ignore")
        elif policy == "specific_runtime_ignore":
            warnings.filterwarnings(
                "ignore", message="All-NaN slice encountered", category=RuntimeWarning
            )
        else:
            warnings.simplefilter(policy)
        if policy == "error":
            with pytest.raises(RuntimeWarning):
                p._EXPECTED_ORIGINAL(data, starts, function)
            with p.accelerate_downsampling() as scope:
                with pytest.raises(RuntimeWarning):
                    d.reduceat(data, starts, function)
        else:
            expected = p._EXPECTED_ORIGINAL(data, starts, function)
            with p.accelerate_downsampling() as scope:
                actual = d.reduceat(data, starts, function)
            same_array(actual, expected)
    assert scope.counts["accepted"] == 0


@NATIVE
def test_exact_official_ignore_does_not_admit_all_nan_nanmean():
    data, starts = dataset()
    data[:8] = np.nan
    with warnings.catch_warnings(record=True):
        warnings.filterwarnings("ignore", message="All-NaN slice encountered")
        expected = p._EXPECTED_ORIGINAL(data, starts, np.nanmean)
        with p.accelerate_downsampling() as scope:
            actual = d.reduceat(data, starts, np.nanmean)
    same_array(actual, expected)
    assert scope.counts["accepted"] == 0


@NATIVE
@pytest.mark.parametrize("function", [np.nanmean, np.nanmedian])
def test_warning_as_error_raises_at_genuine_original_location_and_restores(function):
    data, starts = dataset()
    data[8:16] = np.nan
    before = data.tobytes()
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        with pytest.raises(RuntimeWarning) as reference:
            p._EXPECTED_ORIGINAL(data, starts, function)
        with p.accelerate_downsampling() as scope:
            with pytest.raises(RuntimeWarning) as actual:
                d.reduceat(data, starts, function)
    assert type(actual.value) is type(reference.value) and str(actual.value) == str(reference.value)
    assert data.tobytes() == before and scope.restored


@NATIVE
@pytest.mark.parametrize(
    "case",
    [
        "empty",
        "short",
        "list_indices",
        "duplicate",
        "descending",
        "nonzero_start",
        "end_oob",
        "int_data",
        "masked",
        "subclass",
        "inf",
        "subnormal",
    ],
)
def test_unsupported_domain_keeps_literal_values_warnings_or_failure(case):
    data, starts = dataset()
    if case == "empty":
        starts = np.empty(0, np.intp)
    elif case == "short":
        starts = starts[:3]
    elif case == "list_indices":
        starts = starts.tolist()
    elif case == "duplicate":
        starts[3] = starts[2]
    elif case == "descending":
        starts[3], starts[4] = starts[4], starts[3]
    elif case == "nonzero_start":
        starts[0] = 1
    elif case == "end_oob":
        starts[-1] = data.size
    elif case == "int_data":
        data = data.astype(np.int64)
    elif case == "masked":
        data = np.ma.array(data, mask=np.arange(data.size) % 7 == 0)
    elif case == "subclass":

        class Sub(np.ndarray):
            pass

        data = data.view(Sub)
    elif case == "inf":
        data[10] = np.inf
    elif case == "subnormal":
        data[10] = np.nextafter(0.0, 1.0)
    expected = capture(p._EXPECTED_ORIGINAL, data, starts, np.nanmean)
    with p.accelerate_downsampling() as scope:
        actual = capture(d.reduceat, data, starts, np.nanmean)
    same_capture(actual, expected)
    assert scope.counts["accepted"] == 0


@NATIVE
def test_custom_function_and_reduceat_method_callbacks_keep_all_side_effects():
    data, starts = dataset()
    calls = []

    def function(part):
        calls.append((part.shape, part.tobytes()))
        return np.nanmean(part)

    expected = p._EXPECTED_ORIGINAL(data, starts, function)
    reference_calls = list(calls)
    calls.clear()
    with p.accelerate_downsampling() as scope:
        actual = d.reduceat(data, starts, function)
    same_array(actual, expected)
    assert calls == reference_calls and len(calls) == 64
    assert scope.counts["native_attempts"] == 0

    def method(array, indices):
        calls.append((id(array), id(indices)))
        return np.arange(indices.size)

    function.reduceat = method
    calls.clear()
    with p.accelerate_downsampling() as scope:
        actual = d.reduceat(data, starts, function)
    assert np.array_equal(actual, np.arange(64))
    assert calls == [(id(data), id(starts))] and scope.counts["native_attempts"] == 0


def same_binned(actual, expected):
    assert type(actual) is type(expected) is BinnedTimeSeries
    assert actual.colnames == expected.colnames and actual.meta == expected.meta
    assert type(actual.time_bin_start) is type(expected.time_bin_start) is Time
    assert actual.time_bin_start.scale == expected.time_bin_start.scale
    assert actual.time_bin_start.jd1.tobytes() == expected.time_bin_start.jd1.tobytes()
    assert actual.time_bin_start.jd2.tobytes() == expected.time_bin_start.jd2.tobytes()
    for name in actual.colnames:
        if name == "time_bin_start":
            continue
        a, b = actual[name], expected[name]
        assert type(a) is type(b) and getattr(a, "unit", None) is getattr(b, "unit", None)
        same_array(np.asarray(a), np.asarray(b))
        assert np.array_equal(np.ma.getmaskarray(a), np.ma.getmaskarray(b))


@NATIVE
@pytest.mark.parametrize("function", [np.nanmean, np.nanmedian])
def test_prebound_original_aggregate_classes_time_binning_units_and_metadata(function):
    data, _ = dataset(width=4)
    ts = TimeSeries(time=Time(2460000.0, format="jd", scale="tdb") + np.arange(data.size) * u.s)
    ts["flux"], ts["raw"] = data * u.electron, data.copy()
    ts.meta = {"target": "finite-fixture", "sequence": [1, 2]}
    before = ts.time.jd1.tobytes(), ts.time.jd2.tobytes(), ts["flux"].value.tobytes()
    expected = PREBOUND_AGGREGATE(ts, time_bin_size=4 * u.s, n_bins=64, aggregate_func=function)
    with p.accelerate_downsampling() as scope:
        actual = PREBOUND_AGGREGATE(ts, time_bin_size=4 * u.s, n_bins=64, aggregate_func=function)
    same_binned(actual, expected)
    assert aggregate_downsample is PREBOUND_AGGREGATE is p._AGGREGATE
    assert before == (ts.time.jd1.tobytes(), ts.time.jd2.tobytes(), ts["flux"].value.tobytes())
    assert scope.counts["accepted"] == 1  # Quantity.value plain ndarray; unitless Column delegates.


@NATIVE
def test_original_aggregate_bigendian_quantity_and_integer_columns_all_reach_native():
    values = np.arange(512, dtype=">f4")
    ts = TimeSeries(time=Time(2460000.0, format="jd", scale="tdb") + np.arange(512) * u.s)
    ts["flux"] = u.Quantity(values, u.electron, copy=False)
    ts["cadenceno"] = Column(np.arange(512, dtype=">i4"), format="{:10d}")
    expected = PREBOUND_AGGREGATE(ts, time_bin_size=8 * u.s, n_bins=64, aggregate_func=np.nanmedian)
    with p.accelerate_downsampling() as scope:
        actual = PREBOUND_AGGREGATE(
            ts, time_bin_size=8 * u.s, n_bins=64, aggregate_func=np.nanmedian
        )
    same_binned(actual, expected)
    assert scope.counts["accepted"] == 2 and scope.counts["column_original_groups"] == 1


@NATIVE
def test_default_optimized_mean_remains_original_and_unaccelerated():
    data, starts = dataset()
    expected = p._EXPECTED_ORIGINAL(data, starts, d.nanmean_reduceat)
    with p.accelerate_downsampling() as scope:
        actual = d.reduceat(data, starts, d.nanmean_reduceat)
    same_array(actual, expected)
    assert scope.counts["native_attempts"] == 0


@NATIVE
def test_backend_bufsize_error_policy_and_native_alias_drift_decline(monkeypatch):
    data, starts = dataset()
    for mode in ("astropy",):
        with use_backend(mode), p.accelerate_downsampling() as scope:
            same_array(
                d.reduceat(data, starts, np.nanmean), p._EXPECTED_ORIGINAL(data, starts, np.nanmean)
            )
        assert not scope.installed and scope.counts["accepted"] == 0
    with np.errstate(all="ignore"), p.accelerate_downsampling() as scope:
        same_array(
            d.reduceat(data, starts, np.nanmean), p._EXPECTED_ORIGINAL(data, starts, np.nanmean)
        )
    assert not scope.installed
    old = np.getbufsize()
    try:
        np.setbufsize(32)
        with p.accelerate_downsampling() as scope:
            same_array(
                d.reduceat(data, starts, np.nanmean), p._EXPECTED_ORIGINAL(data, starts, np.nanmean)
            )
        assert not scope.installed
    finally:
        np.setbufsize(old)
    calls = []

    def fake(*args):
        calls.append(args)
        raise AssertionError("replacement must never be called by admission")

    with p.accelerate_downsampling() as scope:
        monkeypatch.setattr(p._NATIVE, "segmented_nan_reduce_f64", fake)
        same_array(
            d.reduceat(data, starts, np.nanmean), p._EXPECTED_ORIGINAL(data, starts, np.nanmean)
        )
    assert calls == [] and scope.counts["accepted"] == 0


@NATIVE
def test_warning_callback_mutation_uses_entire_original_loop(monkeypatch):
    data, starts = dataset()
    data[:8] = np.nan
    calls = []

    def callback(*args, **kwargs):
        calls.append(str(args[0]))
        data[-8:] = 123.0

    with p.accelerate_downsampling() as scope, warnings.catch_warnings():
        warnings.simplefilter("always")
        monkeypatch.setattr(warnings, "showwarning", callback)
        expected = p._EXPECTED_ORIGINAL(data, starts, np.nanmean)
        expected_calls = list(calls)
        data[-8:] = 0.0
        calls.clear()
        actual = d.reduceat(data, starts, np.nanmean)
    same_array(actual, expected)
    assert calls == expected_calls and scope.counts["native_attempts"] == 0


@NATIVE
def test_scope_lifecycle_instrumentation_context_and_drift():
    original = d.reduceat
    scope = p.accelerate_downsampling()
    with scope:
        assert d.reduceat is scope.wrapped
        with pytest.raises(p.ScopeError):
            p.accelerate_downsampling().__enter__()
        with pytest.raises(p.ScopeError):
            copy_context().run(scope.__exit__, None, None, None)
    assert d.reduceat is original and scope.restored
    with pytest.raises(p.ScopeError):
        scope.__enter__()
    with pytest.raises(ValueError):
        with p.accelerate_downsampling():
            raise ValueError("retained")
    assert d.reduceat is original
    with pytest.raises(p.ScopeError):
        with p.accelerate_downsampling():
            d.reduceat = lambda *args: None
    assert d.reduceat is original
    errors = []

    def thread():
        try:
            p.accelerate_downsampling().__enter__()
        except Exception as error:
            errors.append(type(error))

    child = threading.Thread(target=thread)
    child.start()
    child.join()
    assert errors == [p.ScopeError]
    profiler = cProfile.Profile()
    profiler.enable()
    try:
        with p.accelerate_downsampling() as passive:
            assert not passive.installed
    finally:
        profiler.disable()


@NATIVE
def test_genuine_numpy_function_reduceat_attribute_remains_authoritative(monkeypatch):
    data, starts = dataset()
    calls = []

    def reduction(array, indices):
        calls.append((id(array), id(indices)))
        return np.arange(indices.size, dtype=np.float64)

    with p.accelerate_downsampling() as scope:
        monkeypatch.setattr(np.nanmean, "reduceat", reduction, raising=False)
        actual = d.reduceat(data, starts, np.nanmean)
    assert np.array_equal(actual, np.arange(64))
    assert calls == [(id(data), id(starts))] and scope.counts["native_attempts"] == 0


@NATIVE
def test_private_constructor_alias_and_source_admission_drift_never_invoke_fake(monkeypatch):
    data, starts = dataset()
    calls = []

    def fake(*args, **kwargs):
        calls.append(1)
        raise AssertionError("fake must not execute")

    expected = p._EXPECTED_ORIGINAL(data, starts, np.nanmean)
    for name in ("_ORIGINAL", "_COPY_ARRAY", "_GETBUF"):
        with monkeypatch.context() as m:
            m.setattr(p, name, fake)
            with p.accelerate_downsampling() as scope:
                actual = d.reduceat(data, starts, np.nanmean)
            same_array(actual, expected)
            assert not scope.installed
    with monkeypatch.context() as m:
        m.setattr(p, "_SOURCE_OK", False)
        with p.accelerate_downsampling() as scope:
            same_array(d.reduceat(data, starts, np.nanmean), expected)
        assert not scope.installed
    assert calls == []


@NATIVE
def test_relevant_column_finalize_rebinding_runs_full_original_callback_sequence(monkeypatch):
    data = Column(np.arange(512, dtype=">i4"), meta={"fixture": [1, 2]})
    starts = np.arange(0, 512, 8, dtype=np.intp)
    genuine = p._BASE_COLUMN.__array_finalize__
    events = []

    def callback(self, obj):
        events.append(type(obj))
        return genuine(self, obj)

    with p.accelerate_downsampling() as scope:
        monkeypatch.setattr(p._BASE_COLUMN, "__array_finalize__", callback)
        expected = p._EXPECTED_ORIGINAL(data, starts, np.nanmedian)
        expected_events = list(events)
        events.clear()
        actual = d.reduceat(data, starts, np.nanmedian)
    same_array(actual, expected)
    assert events == expected_events and events
    assert scope.counts["native_attempts"] == 0


@NATIVE
@pytest.mark.parametrize(
    "case", ["duplicate", "descending", "nonzero_start", "end_oob", "negative"]
)
def test_invalid_integer_column_partition_preserves_literal_raw_metadata_changes(case):
    source = np.arange(512, dtype=">i4")
    expected_column = Column(source, name="cadenceno")
    actual_column = Column(source, name="cadenceno")
    # An unmaterialized metadata descriptor is part of the input observation.
    vars(expected_column).pop("_meta", None)
    vars(actual_column).pop("_meta", None)
    starts = np.arange(0, 512, 8, dtype=np.intp)
    if case == "duplicate":
        starts[3] = starts[2]
    elif case == "descending":
        starts[3], starts[4] = starts[4], starts[3]
    elif case == "nonzero_start":
        starts[0] = 1
    elif case == "negative":
        starts[1] = -1
    else:
        starts[-1] = source.size
    before = actual_column.tobytes(), starts.tobytes()
    expected = capture(p._EXPECTED_ORIGINAL, expected_column, starts, np.nanmedian)
    with p.accelerate_downsampling() as scope:
        actual = capture(d.reduceat, actual_column, starts, np.nanmedian)
    same_capture(actual, expected)
    assert scope.counts["accepted"] == scope.counts["column_original_groups"] == 0
    assert before == (actual_column.tobytes(), starts.tobytes())
    actual_raw, expected_raw = vars(actual_column), vars(expected_column)
    assert actual_raw.keys() == expected_raw.keys()
    assert {name: type(value) for name, value in actual_raw.items()} == {
        name: type(value) for name, value in expected_raw.items()
    }
    for name in ("_meta", "_name", "_format", "description", "_unit", "indices"):
        assert actual_raw.get(name) == expected_raw.get(name)
