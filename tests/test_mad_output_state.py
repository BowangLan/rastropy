"""MAD dtype/owned-storage regression gates against the original Astropy callable."""

import warnings

import numpy as np
import pytest
from astropy import stats as reference

from rastropy import stats
from rastropy._config import capture_dispatch
from rastropy.stats import _mad_status174


def make_dtype(kind):
    if kind == "native":
        return np.dtype("f8")
    if kind == "native_clone":
        return np.dtype("f8").newbyteorder("=")
    if kind == "native_explicit":
        return np.dtype("f8").newbyteorder("<" if np.little_endian else ">")
    if kind == "native_metadata":
        return np.dtype("f8", metadata={"meaning": "counts"})
    if kind == "foreign_metadata":
        return np.dtype(">f8" if np.little_endian else "<f8", metadata={"meaning": "counts"})
    return np.dtype(">f8" if np.little_endian else "<f8")


def observe(function, data, **kwargs):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = function(data, **kwargs)
    return result, [(type(item.message), str(item.message)) for item in caught]


def assert_output_state(actual, expected, data):
    assert type(actual) is type(expected)
    assert actual.tobytes() == expected.tobytes()
    assert actual.dtype.str == expected.dtype.str
    assert actual.dtype.byteorder == expected.dtype.byteorder
    assert actual.dtype.metadata == expected.dtype.metadata
    assert (actual.dtype is data.dtype) == (expected.dtype is data.dtype)
    assert (actual.dtype is np.dtype("f8")) == (expected.dtype is np.dtype("f8"))
    assert actual.shape == expected.shape
    assert actual.strides == expected.strides
    for flag in ("owndata", "writeable", "aligned", "c_contiguous", "f_contiguous"):
        assert getattr(actual.flags, flag) == getattr(expected.flags, flag)
    assert (actual.base is None) == (expected.base is None)
    assert np.shares_memory(actual, data) == np.shares_memory(expected, data)
    if expected.base is not None:
        assert isinstance(actual.base, np.ndarray) and isinstance(expected.base, np.ndarray)
        assert_output_state(actual.base, expected.base, data)
        assert (actual.dtype is actual.base.dtype) == (expected.dtype is expected.base.dtype)


@pytest.mark.parametrize(
    "dtype_kind",
    ["native", "native_clone", "native_explicit", "native_metadata", "foreign", "foreign_metadata"],
)
@pytest.mark.parametrize(
    "shape,axis", [((64, 2, 3), 0), ((2, 64, 3), 1), ((2, 3, 64), 2), ((2, 64, 3, 2), -3)]
)
@pytest.mark.parametrize("name", ["median_absolute_deviation", "mad_std"])
def test_axis_mad_preserves_owned_result_and_reference_dtype(dtype_kind, shape, axis, name):
    dtype = make_dtype(dtype_kind)
    data = np.empty(shape, dtype=dtype)
    data[...] = np.random.default_rng(20261207).normal(size=shape)
    before = data.tobytes(), data.dtype, data.strides, data.flags.writeable
    expected, expected_warnings = observe(getattr(reference, name), data, axis=axis)
    with capture_dispatch() as events:
        actual, actual_warnings = observe(getattr(stats, name), data, axis=axis)
    assert actual_warnings == expected_warnings
    assert_output_state(actual, expected, data)
    assert actual.flags.owndata and actual.base is None
    assert (data.tobytes(), data.dtype, data.strides, data.flags.writeable) == before
    assert sum(count for (_, backend, _), count in events.items() if backend == "rust") == 1
    if data.dtype.isnative:
        assert actual.dtype is data.dtype
    else:
        assert actual.dtype is not data.dtype
        assert actual.dtype is not np.dtype("f8")
        assert actual.dtype.isnative


@pytest.mark.parametrize("dtype_kind", ["native_clone", "native_metadata", "foreign_metadata"])
@pytest.mark.parametrize("name", ["median_absolute_deviation", "mad_std"])
@pytest.mark.parametrize("axis", [None, 0, -1])
@pytest.mark.parametrize("ignore_nan", [False, True])
def test_global_and_single_axis_scalars_keep_reference_dtype_behavior(
    dtype_kind, name, axis, ignore_nan
):
    data = np.empty(1024, dtype=make_dtype(dtype_kind))
    data[...] = np.random.default_rng(14).normal(size=data.size)
    before = data.tobytes()
    expected, expected_warnings = observe(
        getattr(reference, name), data, axis=axis, ignore_nan=ignore_nan
    )
    with capture_dispatch() as events:
        actual, actual_warnings = observe(
            getattr(stats, name), data, axis=axis, ignore_nan=ignore_nan
        )
    assert actual_warnings == expected_warnings
    assert_output_state(actual, expected, data)
    assert type(actual) is np.float64
    assert actual.dtype is np.dtype("f8")
    assert data.tobytes() == before
    backend = (
        "rust"
        if axis is not None
        or (dtype_kind == "native_clone" and not ignore_nan and _mad_status174._SOURCE_READY)
        else "astropy"
    )
    assert events == {
        (
            "stats." + name,
            backend,
            "unsupported domain or disabled" if backend == "astropy" else "",
        ): 1
    }


@pytest.mark.parametrize("dtype_kind", ["native_clone", "native_metadata", "foreign_metadata"])
@pytest.mark.parametrize("name", ["median_absolute_deviation", "mad_std"])
def test_owned_output_mutation_readonly_input_and_repeated_descriptor_identity(dtype_kind, name):
    data = np.empty((2, 64, 3), dtype=make_dtype(dtype_kind))
    data[...] = np.random.default_rng(2149).normal(size=data.shape)
    data.flags.writeable = False
    before = data.tobytes(), data.dtype, data.flags.writeable
    function = getattr(stats, name)
    expected = getattr(reference, name)(data, axis=1)
    actual = function(data, axis=1)
    first_descriptor = actual.dtype
    actual.flat[0] = 1234.0
    second = function(data, axis=1)
    assert_output_state(second, expected, data)
    assert not np.shares_memory(second, actual)
    assert (second.dtype is first_descriptor) == data.dtype.isnative
    assert (data.tobytes(), data.dtype, data.flags.writeable) == before


@pytest.mark.parametrize("byteorder", ["=", ">" if np.little_endian else "<"])
@pytest.mark.parametrize("name", ["median_absolute_deviation", "mad_std"])
def test_dtype_metadata_values_and_cycles_remain_aliased_without_callbacks(byteorder, name):
    class NoCallbacks:
        def __eq__(self, other):
            raise AssertionError("metadata equality callback")

        def __repr__(self):
            raise AssertionError("metadata repr callback")

        def __deepcopy__(self, memo):
            raise AssertionError("metadata deepcopy callback")

    token = NoCallbacks()
    cycle = []
    cycle.append(cycle)
    nested = {"payload": [token, cycle]}
    dtype = np.dtype(byteorder + "f8", metadata={"token": token, "nested": nested})
    data = np.empty((2, 64, 3), dtype=dtype)
    data[...] = np.random.default_rng(703).normal(size=data.shape)
    before = data.tobytes()
    expected = getattr(reference, name)(data, axis=1)
    with capture_dispatch() as events:
        actual = getattr(stats, name)(data, axis=1)
    assert actual.tobytes() == expected.tobytes()
    assert actual.flags.owndata == expected.flags.owndata
    assert actual.base is expected.base is None
    assert actual.dtype.metadata["token"] is expected.dtype.metadata["token"] is token
    assert actual.dtype.metadata["nested"] is expected.dtype.metadata["nested"] is nested
    assert nested["payload"][1][0] is cycle
    assert (actual.dtype is data.dtype) == (expected.dtype is data.dtype)
    assert data.tobytes() == before and data.dtype is dtype
    assert sum(count for (_, backend, _), count in events.items() if backend == "rust") == 1


@pytest.mark.parametrize(
    "dtype_kind", ["native_clone", "native_metadata", "foreign", "foreign_metadata"]
)
@pytest.mark.parametrize("length", [599, 600])
@pytest.mark.parametrize("ndim", [1, 2, 3, 4])
@pytest.mark.parametrize("negative", [False, True])
@pytest.mark.parametrize("name", ["median_absolute_deviation", "mad_std"])
def test_nanmedian_layout_boundary_and_base_chain(dtype_kind, length, ndim, negative, name):
    shape, axis = {
        1: ((length,), 0),
        2: ((2, length), 1),
        3: ((2, length, 3), 1),
        4: ((2, 3, length, 2), 2),
    }[ndim]
    if negative:
        axis -= ndim
    data = np.empty(shape, dtype=make_dtype(dtype_kind))
    data[...] = np.random.default_rng(376).normal(size=shape)
    before = data.tobytes(), data.dtype, data.flags.writeable
    expected, expected_warnings = observe(
        getattr(reference, name), data, axis=axis, ignore_nan=True
    )
    with capture_dispatch() as events:
        actual, actual_warnings = observe(getattr(stats, name), data, axis=axis, ignore_nan=True)
    assert actual_warnings == expected_warnings
    assert_output_state(actual, expected, data)
    assert (data.tobytes(), data.dtype, data.flags.writeable) == before
    audited = np.__version__ == "2.5.5" and stats._ASTROPY_VERSION == "7.2.4"
    if audited:
        assert stats._NANMEDIAN_LAYOUT_SOURCE_AUDITED
        assert stats._nanmedian_layout_supported()
    backend = "rust" if ndim == 1 or audited else "astropy"
    assert sum(count for (_, route, _), count in events.items() if route == backend) == 1
    if ndim > 1 and name == "median_absolute_deviation":
        assert not actual.flags.owndata
        assert type(actual.base) is np.ndarray and actual.base.flags.owndata
        assert actual.base.base is None
        actual.base.flat[0] = 17.3
        expected.base.flat[0] = 17.3
        assert actual.tobytes() == expected.tobytes()
        actual.flags.writeable = False
        expected.flags.writeable = False
        assert actual.base.flags.writeable == expected.base.flags.writeable is True
    if ndim > 1 and length == 599:
        assert actual.dtype.metadata == data.dtype.metadata
    else:
        assert actual.dtype is np.dtype("f8") and actual.dtype.metadata is None


@pytest.mark.parametrize("length", [599, 600])
@pytest.mark.parametrize("byteorder", ["=", ">" if np.little_endian else "<"])
@pytest.mark.parametrize("name", ["median_absolute_deviation", "mad_std"])
def test_nanmedian_nested_metadata_identity_and_mutable_base(length, byteorder, name):
    token = object()
    cycle = []
    cycle.append(cycle)
    nested = {"payload": [token, cycle]}
    dtype = np.dtype(byteorder + "f8", metadata={"nested": nested})
    data = np.empty((2, length, 3), dtype=dtype)
    data[...] = np.random.default_rng(706).normal(size=data.shape)
    expected = getattr(reference, name)(data, axis=1, ignore_nan=True)
    actual = getattr(stats, name)(data, axis=1, ignore_nan=True)
    assert actual.tobytes() == expected.tobytes()
    assert actual.flags.owndata == expected.flags.owndata
    assert (actual.base is None) == (expected.base is None)
    if length == 599:
        assert actual.dtype.metadata["nested"] is expected.dtype.metadata["nested"] is nested
        assert actual.dtype.metadata["nested"]["payload"][1][0] is cycle
    else:
        assert actual.dtype.metadata is expected.dtype.metadata is None
    if actual.base is not None:
        assert actual.base.flags.owndata and expected.base.flags.owndata
        assert actual.base.dtype is actual.dtype and expected.base.dtype is expected.dtype
        actual.flat[1] = 89.0
        expected.flat[1] = 89.0
        assert actual.base.tobytes() == expected.base.tobytes()


@pytest.mark.parametrize("guard", ["version", "source"])
@pytest.mark.parametrize("name", ["median_absolute_deviation", "mad_std"])
def test_unverified_nanmedian_representation_uses_original(guard, name, monkeypatch):
    data = np.empty((2, 600, 3), dtype=make_dtype("foreign_metadata"))
    data[...] = np.random.default_rng(607).normal(size=data.shape)
    expected = getattr(reference, name)(data, axis=1, ignore_nan=True)
    if guard == "version":
        monkeypatch.setattr(np, "__version__", "unverified-layout-test")
    else:
        monkeypatch.setattr(stats, "_NANMEDIAN_LAYOUT_SOURCE_AUDITED", False)
    with capture_dispatch() as events:
        actual = getattr(stats, name)(data, axis=1, ignore_nan=True)
    assert_output_state(actual, expected, data)
    assert all(backend == "astropy" for _, backend, _ in events)


def test_nanmedian_source_reader_rejects_changed_pin(monkeypatch):
    if np.__version__ != "2.5.5" or stats._ASTROPY_VERSION != "7.2.4":
        assert not stats._nanmedian_layout_sources_audited()
        return
    assert stats._nanmedian_layout_sources_audited()
    changed = dict(stats._NANMEDIAN_LAYOUT_SOURCES)
    changed["numpy.lib._nanfunctions_impl"] = "0" * 64
    monkeypatch.setattr(stats, "_NANMEDIAN_LAYOUT_SOURCES", changed)
    assert not stats._nanmedian_layout_sources_audited()


def test_different_reference_nanmedian_callback_is_not_bypassed(monkeypatch):
    original = stats._reference_nanfunctions.nanmedian
    calls = []

    def callback(data, **kwargs):
        calls.append((data.shape, kwargs.copy()))
        return original(data, **kwargs)

    monkeypatch.setattr(stats._reference_nanfunctions, "nanmedian", callback)
    data = np.random.default_rng(507).normal(size=(2, 128, 3))
    expected = reference.median_absolute_deviation(data, axis=1, ignore_nan=True)
    expected_calls = calls.copy()
    calls.clear()
    with capture_dispatch() as events:
        actual = stats.median_absolute_deviation(data, axis=1, ignore_nan=True)
    assert_output_state(actual, expected, data)
    assert calls == expected_calls and len(calls) == 2
    assert all(backend == "astropy" for _, backend, _ in events)
