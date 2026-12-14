"""Datetime64 final ownership, cache behavior, and unchanged other routes."""

import numpy as np
import pytest
from astropy.time import Time as ReferenceTime
from rastropy_storage_test_helpers import (
    backend_count,
    layout,
    outcome,
    resize_outcome,
    same_array,
    snapshot,
    storage_runtime,  # noqa: F401
)

from rastropy import _native, capture_dispatch, use_backend
from rastropy.time import Time


def time_state(time):
    return (
        time.format,
        time.scale,
        time.precision,
        time.in_subfmt,
        time.out_subfmt,
        time.writeable,
        snapshot(time.jd1),
        snapshot(time.jd2),
    )


def time_input(kind):
    data = np.linspace(51544.0, 51545.0, 512)
    if kind == "C1":
        return data
    data = data.reshape(16, 32)
    if kind == "F2":
        return np.asfortranarray(data)
    if kind == "stride2":
        return np.repeat(data, 2, axis=1)[:, ::2]
    if kind == "readonly2":
        data.flags.writeable = False
    if kind == "endian2":
        return data.astype(">f8")
    return data


@pytest.mark.parametrize("kind", ["C1", "C2", "F2", "stride2", "readonly2", "endian2"])
@pytest.mark.parametrize("subfmt,unit", [("date_hms", "ns"), ("date_hm", "m"), ("date", "D")])
def test_datetime64_final_storage_and_cache(kind, subfmt, unit, monkeypatch):
    data = time_input(kind)
    before_input = snapshot(data)
    reference = ReferenceTime(data, format="mjd", scale="tai", precision=7, copy=False)
    candidate = Time(data, format="mjd", scale="tai", precision=7, copy=False)
    before_candidate, before_reference = time_state(candidate), time_state(reference)

    def forbid_unicode(*args, **kwargs):
        raise AssertionError("accepted datetime64 counts must not allocate Unicode output")

    monkeypatch.setattr(_native, "format_calendar", forbid_unicode)
    expected, expected_error, expected_warnings = outcome(
        lambda: reference.to_value("datetime64", subfmt)
    )
    with capture_dispatch() as routes:
        actual, error, warnings = outcome(lambda: candidate.to_value("datetime64", subfmt))
    assert error == expected_error is None
    assert warnings == expected_warnings
    same_array(actual, expected)
    assert actual.dtype == np.dtype(f"datetime64[{unit}]")
    assert actual.flags.owndata and actual.base is None
    assert getattr(actual, "unit", None) == getattr(expected, "unit", None)
    assert not np.shares_memory(actual, data)
    assert backend_count(routes, "time.format", "rust") == 1
    assert time_state(candidate) == before_candidate
    assert time_state(reference) == before_reference
    assert snapshot(data) == before_input
    assert set(candidate.cache["format"]) == set(reference.cache["format"])
    with capture_dispatch() as cache_routes:
        assert candidate.to_value("datetime64", subfmt) is actual
    assert not cache_routes
    assert reference.to_value("datetime64", subfmt) is expected

    # Owned storage permits a real caller operation that the old capsule view rejected.
    assert resize_outcome(actual) == resize_outcome(expected) is None
    same_array(actual, expected)
    actual[0] = expected[0] = np.datetime64("2001-02-03", unit)
    assert candidate.to_value("datetime64", subfmt) is actual
    assert reference.to_value("datetime64", subfmt) is expected
    same_array(actual, expected)
    candidate.precision = reference.precision = 8
    fresh_actual = candidate.to_value("datetime64", subfmt)
    fresh_expected = reference.to_value("datetime64", subfmt)
    assert fresh_actual is not actual and fresh_expected is not expected
    same_array(fresh_actual, fresh_expected)
    assert fresh_actual.shape == data.shape
    assert snapshot(data) == before_input


@pytest.mark.parametrize("size", [0, 1, 255, 256, 257])
@pytest.mark.parametrize("subfmt", ["date_hms", "date_hm", "date"])
def test_datetime64_admission_boundary(size, subfmt):
    data = np.linspace(51544.0, 51545.0, size)
    reference = ReferenceTime(data, format="mjd", scale="tai")
    candidate = Time(data, format="mjd", scale="tai")
    expected, expected_error, expected_warnings = outcome(
        lambda: reference.to_value("datetime64", subfmt)
    )
    with capture_dispatch() as routes:
        actual, error, warnings = outcome(lambda: candidate.to_value("datetime64", subfmt))
    assert error == expected_error and warnings == expected_warnings
    if error is None:
        same_array(actual, expected)
    assert backend_count(routes, "time.format", "rust") == int(size >= 256)
    if size >= 256:
        assert actual.base is None and actual.flags.owndata


@pytest.mark.parametrize("order", ["C", "F"])
@pytest.mark.parametrize("subfmt", ["date_hms", "date_hm", "date"])
def test_datetime64_wrap_nat_bits_and_final_shape(order, subfmt):
    labels = (
        np.array(
            [
                "1677-09-21T00:12:43.145224191",
                "1677-09-21T00:12:43.145224192",
                "1677-09-21T00:12:43.145224193",
                "2262-04-11T23:47:16.854775807",
                "2262-04-11T23:47:16.854775808",
                "2262-04-11T23:47:16.854775809",
                "1600-02-29T00:00:00.000000000",
                "2300-03-01T12:34:56.123456789",
            ]
            * 40
        )
        .reshape(16, 20)
        .copy(order=order)
    )
    reference = ReferenceTime(labels, format="isot", scale="tai", precision=7)
    candidate = Time(labels, format="isot", scale="tai", precision=7)
    with capture_dispatch() as routes:
        actual = candidate.to_value("datetime64", subfmt)
    expected = reference.to_value("datetime64", subfmt)
    same_array(actual, expected)
    assert actual.flags.owndata and actual.base is None
    assert backend_count(routes, "time.format", "rust") == 1
    np.testing.assert_array_equal(np.isnat(actual), np.isnat(expected))


@pytest.mark.parametrize("format", ["iso", "isot", "yday"])
@pytest.mark.parametrize("order", ["C", "F"])
def test_unicode_storage_route_is_unchanged(format, order, monkeypatch):
    data = np.linspace(51544.0, 51545.0, 512).reshape(16, 32).copy(order=order)

    def forbid_counts(*args, **kwargs):
        raise AssertionError("Unicode route must not call datetime64 counts")

    monkeypatch.setattr(_native, "datetime64_calendar", forbid_counts)
    reference = ReferenceTime(data, format="mjd", scale="tai")
    candidate = Time(data, format="mjd", scale="tai")
    with capture_dispatch() as routes:
        actual = candidate.to_value(format)
    expected = reference.to_value(format)
    # The public result now exposes the original owning Unicode vector.
    same_array(actual, expected)
    same_array(actual.base, expected.base)
    assert (actual.base is None) == (expected.base is None)
    assert layout(actual) == layout(expected)
    assert backend_count(routes, "time.format", "rust") == 1


def test_datetime64_counts_decline_preserves_existing_unicode_fallback(monkeypatch):
    calls = []

    def decline(*args):
        calls.append(True)
        return None

    monkeypatch.setattr(_native, "datetime64_calendar", decline)
    data = np.linspace(51544.0, 51545.0, 512).reshape(16, 32)
    reference = ReferenceTime(data, format="mjd", scale="tai", precision=4)
    candidate = Time(data, format="mjd", scale="tai", precision=4)
    with capture_dispatch() as routes:
        actual = candidate.to_value("datetime64", "date_hms")
    same_array(actual, reference.to_value("datetime64", "date_hms"))
    assert calls == [True]
    assert routes[("time.format", "rust", "ERFA calendar fields; native Unicode assembly")] == 1
    assert candidate.precision == reference.precision == 4


@pytest.mark.parametrize("kind", ["masked", "disabled", "invalid_subfmt", "leap"])
def test_datetime64_reference_fallback_and_failure_state(kind):
    labels = np.full(512, "2016-12-31T23:59:60" if kind == "leap" else "2000-01-01")
    reference = ReferenceTime(labels, format="isot", scale="utc", precision=4)
    candidate = Time(labels, format="isot", scale="utc", precision=4)
    if kind == "masked":
        reference[0] = np.ma.masked
        candidate[0] = np.ma.masked
    subfmt = "invalid_subfmt" if kind == "invalid_subfmt" else "date_hms"
    with use_backend("astropy" if kind == "disabled" else "auto"):
        with capture_dispatch() as routes:
            actual, error, warnings = outcome(lambda: candidate.to_value("datetime64", subfmt))
    expected, expected_error, expected_warnings = outcome(
        lambda: reference.to_value("datetime64", subfmt)
    )
    assert error == expected_error and warnings == expected_warnings
    assert candidate.precision == reference.precision
    assert candidate.format == reference.format and candidate.scale == reference.scale
    assert set(candidate.cache["format"]) == set(reference.cache["format"])
    if error is None:
        # Astropy's own masked subclass provides the same public storage view.
        same_array(actual, expected, bases=False)
        if kind == "masked":
            np.testing.assert_array_equal(actual.mask, expected.mask)
    if kind in {"masked", "disabled"}:
        assert backend_count(routes, "time.format", "rust") == 0
