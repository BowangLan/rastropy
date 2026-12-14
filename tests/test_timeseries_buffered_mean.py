"""18 finite buffered-cast mean obligations; staged for Root, never run here."""

import warnings

import astropy.timeseries.downsample as downsample
import numpy as np
import pytest
from astropy.table import Column

import rastropy._timeseries_scope as scope_module


def fixture(route, width):
    singletons = np.arange(63, dtype=np.int64) - 31
    # Each nominal8192-element chunk has a controlled sum. Two exactly
    # representable large inputs produce a sum beyond the individual int64
    # <=2**53 admission bound; this is not lossy integer input conversion.
    large = 2**24 if "f32" in route else 2**53
    long = np.zeros(width, dtype=np.int64 if "i64" in route else np.float64)
    for block, coefficient in enumerate([2, 1, -2, 1, 1, 1, 1, 1]):
        start = block * 8192
        if start >= width:
            break
        if abs(coefficient) == 2:
            long[start] = large if coefficient > 0 else -large
            if start + 1 < width:
                long[start + 1] = long[start]
        else:
            long[start] = coefficient
    values = np.concatenate((singletons, long))
    if route in ("native_f32", "bigendian_f32"):
        dtype = np.dtype("=f4" if route == "native_f32" else ">f4")
    elif route in ("native_f64", "bigendian_f64"):
        dtype = np.dtype("=f8" if route == "native_f64" else ">f8")
    else:
        dtype = np.dtype("=i8" if route == "native_i64_column" else ">i8")
    values = values.astype(dtype)
    if "column" in route:
        values = Column(values, name="cadenceno", format="{:d}")
        # Exercise the bridge's original first-group metadata initialization.
        vars(values).pop("_meta", None)
    # Long group MUST be last: the integer-Column bridge genuinely replays and
    # overwrites group0, which would mask a native error in a first long group.
    starts = np.arange(64, dtype=np.intp)
    return values, starts


def input_state(value):
    result = {
        "dtype": value.dtype.str,
        "shape": value.shape,
        "strides": value.strides,
        "writeable": value.flags.writeable,
        "bytes": value.tobytes(),
    }
    if type(value) is Column:
        raw = object.__getattribute__(value, "__dict__")
        result["column_selected"] = {
            "meta_present": "_meta" in raw,
            "meta": raw.get("_meta"),
            "info_present": "info" in raw,
            "groups_present": "_groups" in raw,
            "indices_count": len(raw["indices"]),
            "name": raw.get("_name"),
            "format": raw.get("_format"),
            "description": raw.get("description"),
            "unit": raw.get("_unit"),
        }
    return result


def capture(function, *args):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", RuntimeWarning)
        try:
            value = function(*args)
            failure = None
        except Exception as error:
            value, failure = None, (type(error), str(error))
    rows = [(type(row.message), str(row.message), row.filename, row.lineno) for row in caught]
    return value, failure, rows


@pytest.mark.parametrize("width", [8193, 16384, 65536])
@pytest.mark.parametrize(
    "route",
    [
        "native_f32",
        "native_f64",
        "bigendian_f32",
        "bigendian_f64",
        "native_i64_column",
        "bigendian_i64_column",
    ],
)
def test_long_last_group_packing_matches_genuine_original_bits_storage_and_selected_state(
    route, width
):
    # A broken source/native admission must fail this cohort, not skip all18.
    assert scope_module._SOURCE_OK and scope_module._runtime_supported()
    expected_input, starts = fixture(route, width)
    actual_input, actual_starts = fixture(route, width)
    original_slot = downsample.reduceat
    before = input_state(actual_input)
    starts_before = actual_starts.tobytes(), actual_starts.dtype, actual_starts.flags.writeable
    expected, expected_error, expected_warnings = capture(
        scope_module._EXPECTED_ORIGINAL, expected_input, starts, np.nanmean
    )
    with scope_module.accelerate_downsampling() as scope:
        assert scope.installed
        actual, actual_error, actual_warnings = capture(
            downsample.reduceat, actual_input, actual_starts, np.nanmean
        )
    assert actual_error == expected_error is None
    assert actual_warnings == expected_warnings == []
    assert type(actual) is type(expected) is np.ndarray
    assert actual.dtype is expected.dtype and actual.shape == expected.shape == (64,)
    assert actual.strides == expected.strides and actual.flags == expected.flags
    assert type(actual.base) is type(expected.base)
    assert actual.tobytes() == expected.tobytes(), {
        "route": route,
        "width": width,
        "long_group": 63,
        "actual_last_hex": actual[-1:].tobytes().hex(),
        "expected_last_hex": expected[-1:].tobytes().hex(),
    }
    assert not np.shares_memory(actual, actual_input)
    assert input_state(actual_input) == input_state(expected_input)
    after = input_state(actual_input)
    for key in ("dtype", "shape", "strides", "writeable", "bytes"):
        assert after[key] == before[key]
    assert starts_before == (
        actual_starts.tobytes(),
        actual_starts.dtype,
        actual_starts.flags.writeable,
    )
    supported = route in ("native_f32", "native_f64")
    assert scope.counts["native_attempts"] == scope.counts["accepted"] == int(supported)
    assert scope.counts["groups"] == (64 if supported else 0)
    assert scope.counts["rows"] == (width + 63 if supported else 0)
    assert scope.counts["column_original_groups"] == 0
    assert scope.fallbacks == ({} if supported else {"buffered_mean_requires_original": 1})
    assert scope.restored and not scope.active and downsample.reduceat is original_slot
