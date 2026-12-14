"""Exact string/calendar values and reference time state transitions."""

import importlib
import pickle
import warnings

import erfa
import numpy as np
import pytest
from astropy.table import QTable
from astropy.time import Time as ReferenceTime
from astropy.time.formats import TimeISOT, TimeJD
from hypothesis import given, settings
from hypothesis import strategies as st

from rastropy import _native, capture_dispatch, use_backend
from rastropy.time import Time


def equal(actual, expected):
    assert type(actual) is type(expected)
    assert np.shape(actual) == np.shape(expected)
    assert np.asarray(actual).dtype == np.asarray(expected).dtype
    np.testing.assert_array_equal(actual, expected)


def outcome(function):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            result, error = function(), None
        except Exception as exc:
            result, error = None, (type(exc), str(exc))
    return result, error, [(w.category, str(w.message)) for w in caught]


@pytest.mark.parametrize("format", ["iso", "isot", "yday", "datetime64"])
@pytest.mark.parametrize("precision", range(10))
@pytest.mark.parametrize("shape", [(256,), (16, 16)])
def test_exact_values_dtype_shape_and_native_dispatch(format, precision, shape):
    values = np.random.default_rng(54).uniform(50000, 60000, np.prod(shape)).reshape(shape)
    a = ReferenceTime(values, format="mjd", scale="utc", precision=precision)
    r = Time(values, format="mjd", scale="utc", precision=precision)
    snapshot = r.jd1.copy(), r.jd2.copy()
    with capture_dispatch() as routes:
        actual = r.to_value(format)
    equal(actual, a.to_value(format))
    assert any(k[1] == "rust" for k in routes)
    np.testing.assert_array_equal(r.jd1, snapshot[0])
    np.testing.assert_array_equal(r.jd2, snapshot[1])
    assert r.precision == precision and r.format == "mjd"


@pytest.mark.parametrize("format", ["iso", "isot", "yday"])
@pytest.mark.parametrize("subfmt", ["date_hms", "date_hm", "date", "date*", "*hm", "*"])
@pytest.mark.parametrize("scale", ["utc", "tai", "tt", "tcg", "tcb", "tdb", "ut1", "local"])
def test_subformat_and_scale_exact(format, subfmt, scale):
    values = np.linspace(52000, 52001, 256)
    a = ReferenceTime(values, format="mjd", scale=scale, precision=6)
    r = Time(values, format="mjd", scale=scale, precision=6)
    with capture_dispatch() as routes:
        actual = r.to_value(format, subfmt)
    equal(actual, a.to_value(format, subfmt))
    assert any(k[1] == "rust" for k in routes)


@pytest.mark.parametrize("precision", range(10))
def test_leap_seconds_day_rollover_and_exact_rounding(precision):
    labels = np.array(
        [
            "2016-12-31T23:59:59.9994",
            "2016-12-31T23:59:59.9995",
            "2016-12-31T23:59:60",
            "2016-12-31T23:59:60.999999999",
            "2017-01-01T00:00:00",
            "2000-02-29T23:59:59.9995",
        ]
        * 64
    )
    a = ReferenceTime(labels, format="isot", scale="utc", precision=precision)
    r = Time(labels, format="isot", scale="utc", precision=precision)
    for format in ["iso", "isot", "yday", "datetime64"]:
        actual, error, warns = outcome(lambda: r.to_value(format))
        expected, ref_error, ref_warns = outcome(lambda: a.to_value(format))
        assert error == ref_error and warns == ref_warns
        if error is None:
            equal(actual, expected)
        assert r.precision == a.precision


def test_variable_width_years_and_year_day_specified_failure():
    years = np.tile([-1000, -1, 0, 1, 999, 1000, 10000, 100000], 40).astype(np.int32)
    jd1, jd2 = erfa.cal2jd(years, np.ones_like(years), np.ones_like(years))
    a = ReferenceTime(jd1, jd2, format="jd", scale="tai")
    r = Time(jd1, jd2, format="jd", scale="tai")
    for format in ["iso", "isot", "yday", "datetime64"]:
        actual, error, warns = outcome(lambda: r.to_value(format))
        expected, ref_error, ref_warns = outcome(lambda: a.to_value(format))
        assert error == ref_error and warns == ref_warns
        if error is None:
            equal(actual, expected)


@pytest.mark.parametrize("format", ["iso", "isot", "yday", "datetime64"])
def test_dubious_year_warning_is_not_duplicated(format):
    values = np.tile([30000.0, 90000.0], 128)
    a = ReferenceTime(values, format="mjd", scale="utc")
    r = Time(values, format="mjd", scale="utc")
    actual, error, warns = outcome(lambda: r.to_value(format))
    expected, ref_error, ref_warns = outcome(lambda: a.to_value(format))
    assert error == ref_error and warns == ref_warns
    if error is None:
        equal(actual, expected)
    assert any(w[0] is erfa.ErfaWarning for w in warns)
    # Cached values do not repeat the ERFA warning.
    assert outcome(lambda: r.to_value(format))[2] == outcome(lambda: a.to_value(format))[2] == []


def test_cache_identity_mutation_precision_subformat_and_assignment():
    a = ReferenceTime(np.linspace(50000, 60000, 512), format="mjd")
    r = Time(np.linspace(50000, 60000, 512), format="mjd")
    av, rv = a.isot, r.isot
    assert a.isot is av and r.isot is rv
    equal(rv, av)
    av[0] = "changed"
    rv[0] = "changed"
    assert r.isot[0] == a.isot[0] == "changed"
    r.precision = a.precision = 8
    equal(r.isot, a.isot)
    r.format = a.format = "isot"
    r.out_subfmt = a.out_subfmt = "date_hm"
    equal(r.to_value("isot", None), a.to_value("isot", None))
    r[0] = Time("2016-12-31T23:59:60", scale="utc")
    a[0] = ReferenceTime("2016-12-31T23:59:60", scale="utc")
    equal(r.isot, a.isot)
    assert set(r.cache) == set(a.cache)
    assert set(r.cache["format"]) == set(a.cache["format"])


@pytest.mark.parametrize(
    "kind", ["scalar", "small", "empty", "masked", "stride", "readonly", "endian", "existing"]
)
def test_views_copies_masks_and_reference_construction(kind):
    data = np.linspace(50000, 60000, 512)
    a = ReferenceTime(data, format="mjd")
    r = Time(data, format="mjd")
    if kind == "scalar":
        a, r = a[0], r[0]
    elif kind == "small":
        a, r = a[:4], r[:4]
    elif kind == "empty":
        a, r = a[:0], r[:0]
    elif kind == "masked":
        a[[0, 2]] = np.ma.masked
        r[[0, 2]] = np.ma.masked
    elif kind == "stride":
        a, r = a[::2], r[::2]
    elif kind == "readonly":
        a.writeable = r.writeable = False
    elif kind == "endian":
        data = data.astype(">f8")
        a = ReferenceTime(data, format="mjd")
        r = Time(data, format="mjd")
    elif kind == "existing":
        a = ReferenceTime(a.isot, format="isot")
        r = Time(a, copy=False)
    for format in ["isot", "yday", "datetime64"]:
        actual, error, warns = outcome(lambda: r.to_value(format))
        expected, ref_error, ref_warns = outcome(lambda: a.to_value(format))
        assert error == ref_error and warns == ref_warns
        if error is None:
            equal(actual, expected)
    if kind == "existing":
        r.cache.clear()
        with capture_dispatch() as routes:
            r.isot
        assert any(k[1] == "rust" for k in routes)


def test_global_format_registry_and_custom_replacement_remain_reference(monkeypatch):
    assert ReferenceTime.FORMATS["isot"] is TimeISOT
    assert Time.FORMATS["isot"] is not TimeISOT

    class CustomISOT(TimeISOT):
        @property
        def value(self):
            return np.full(self.jd1.shape, "CUSTOM")

    monkeypatch.setitem(ReferenceTime.FORMATS, "isot", CustomISOT)
    assert Time.FORMATS["isot"] is CustomISOT
    r = Time(np.linspace(50000, 60000, 256), format="mjd")
    with capture_dispatch() as routes:
        result = r.isot
    np.testing.assert_array_equal(result, np.full(256, "CUSTOM"))
    assert all(k[1] == "astropy" for k in routes)
    # Explicit mutations through the local live view follow registry state.
    monkeypatch.setitem(Time.FORMATS, "rastropy_test_jd", TimeJD)
    assert ReferenceTime.FORMATS["rastropy_test_jd"] is TimeJD


def test_invalid_formats_and_subformats_match_failures():
    a = ReferenceTime(np.linspace(50000, 60000, 256), format="mjd")
    r = Time(np.linspace(50000, 60000, 256), format="mjd")
    for format, subfmt in [("isot", "not_a_subfmt"), ("not_a_format", "*"), ("ISOT", "*")]:
        assert (
            outcome(lambda: r.to_value(format, subfmt))[1:]
            == outcome(lambda: a.to_value(format, subfmt))[1:]
        )


def test_pickle_yaml_ecsv_and_scale_conversion_state(tmp_path):
    r = Time(np.linspace(50000, 60000, 256), format="mjd", precision=7)
    a = ReferenceTime(r)
    restored = pickle.loads(pickle.dumps(r))
    assert type(restored) is Time
    equal(restored.isot, a.isot)
    from astropy.io.misc import yaml

    loaded = yaml.load(yaml.dump(r))
    equal(loaded.isot, a.isot)
    path = tmp_path / "times.ecsv"
    table = QTable({"time": r})
    table["time"].info.description = "epochs"
    table.write(path)
    read = QTable.read(path)
    equal(read["time"].isot, a.isot)
    assert read["time"].info.description == "epochs"
    equal(r.tai.isot, a.tai.isot)
    np.testing.assert_array_equal(r.jd1, a.jd1)
    np.testing.assert_array_equal(r.jd2, a.jd2)
    assert importlib.import_module("rastropy.time.core").Time is Time
    assert importlib.import_module("astropy.time.core").Time is ReferenceTime


@given(st.integers(0, 2**32 - 1))
@settings(max_examples=20, deadline=None)
def test_random_two_part_jd_precision_boundaries(seed):
    rng = np.random.default_rng(seed)
    a = ReferenceTime(
        rng.uniform(2450000, 2460000, 300),
        rng.uniform(-1e-6, 1e-6, 300),
        format="jd",
        precision=int(rng.integers(0, 10)),
        scale="tai",
    )
    r = Time(a)
    for format in ["iso", "isot", "yday", "datetime64"]:
        equal(r.to_value(format), a.to_value(format))


def test_backend_control_and_native_input_validation():
    r = Time(np.linspace(50000, 60000, 256), format="mjd")
    with use_backend("astropy"), capture_dispatch() as routes:
        r.isot
    assert all(k[1] == "astropy" for k in routes)
    fields = [np.full(256, v, dtype=np.int32) for v in [2000, 1, 1, 0, 0, 0, 0]]
    invalid = fields.copy()
    invalid[1] = np.full(256, 13, dtype=np.int32)
    with pytest.raises(ValueError):
        _native.format_calendar(*invalid, 3, 1, 0)
    with pytest.raises(ValueError):
        _native.format_calendar(*fields, 10, 1, 0)
    with pytest.raises(ValueError):
        _native.format_calendar(fields[0][:3], *fields[1:], 3, 1, 0)


@pytest.mark.parametrize("subfmt,unit", [("date_hms", "ns"), ("date_hm", "m"), ("date", "D")])
@pytest.mark.parametrize("precision", [0, 3, 9])
@pytest.mark.parametrize("scale", ["tai", "utc", "local"])
def test_direct_datetime64_counts_dtype_precision_and_dispatch(subfmt, unit, precision, scale):
    values = np.linspace(50000, 60000, 512).reshape(16, 32)
    actual = Time(values, format="mjd", scale=scale, precision=precision)
    expected = ReferenceTime(values, format="mjd", scale=scale, precision=precision)
    before = actual.jd1.copy(), actual.jd2.copy()
    with capture_dispatch() as audit:
        got = actual.to_value("datetime64", subfmt)
    wanted = expected.to_value("datetime64", subfmt)
    assert got.dtype == np.dtype(f"datetime64[{unit}]")
    np.testing.assert_array_equal(got.view("i8"), wanted.view("i8"))
    np.testing.assert_array_equal(actual.jd1, before[0])
    np.testing.assert_array_equal(actual.jd2, before[1])
    assert actual.precision == expected.precision == precision
    assert actual.format == expected.format == "mjd"
    assert audit[("time.format", "rust", "ERFA calendar fields; native datetime64 counts")] == 1


def test_direct_datetime64_path_skips_unicode_assembly(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("ordinary datetime64 output allocated a Unicode intermediate")

    monkeypatch.setattr(_native, "format_calendar", fail)
    values = np.linspace(50000, 60000, 512)
    for subfmt in ["date_hms", "date_hm", "date"]:
        got = Time(values, format="mjd", scale="tai").to_value("datetime64", subfmt)
        wanted = ReferenceTime(values, format="mjd", scale="tai").to_value("datetime64", subfmt)
        np.testing.assert_array_equal(got.view("i8"), wanted.view("i8"))


@pytest.mark.parametrize("subfmt", ["date_hms", "date_hm", "date"])
def test_datetime64_ns_wrap_nat_boundary_and_extended_years(subfmt):
    labels = np.tile(
        [
            "1677-09-21T00:12:43.145224191",
            "1677-09-21T00:12:43.145224192",
            "1677-09-21T00:12:43.145224193",
            "2262-04-11T23:47:16.854775807",
            "2262-04-11T23:47:16.854775808",
            "2262-04-11T23:47:16.854775809",
            "1600-02-29T00:00:00.000000000",
            "1700-03-01T12:34:56.123456789",
            "2200-03-01T12:34:56.123456789",
            "2300-03-01T12:34:56.123456789",
        ],
        32,
    )
    expected = ReferenceTime(labels, format="isot", scale="tai", precision=7)
    actual = Time(expected)
    got, error, warns = outcome(lambda: actual.to_value("datetime64", subfmt))
    wanted, expected_error, expected_warns = outcome(
        lambda: expected.to_value("datetime64", subfmt)
    )
    assert error == expected_error and warns == expected_warns
    assert actual.precision == expected.precision == 7
    np.testing.assert_array_equal(got.view("i8"), wanted.view("i8"))
    if subfmt == "date_hms":
        assert np.any(wanted.view("i8") == np.iinfo(np.int64).min)
        np.testing.assert_array_equal(np.isnat(got), np.isnat(wanted))


@pytest.mark.parametrize("part,unit", [(0, "ns"), (1, "m"), (2, "D")])
def test_native_datetime64_calendar_against_independent_numpy_parser(part, unit):
    rng = np.random.default_rng(2026120605)
    years = rng.integers(-4000, 100001, 2048, dtype=np.int32)
    years[:16] = [
        -4000,
        -1000,
        -400,
        -4,
        -1,
        0,
        1,
        4,
        400,
        1600,
        1677,
        1970,
        2000,
        2262,
        10000,
        100000,
    ]
    month = rng.integers(1, 13, years.size, dtype=np.int32)
    day = rng.integers(1, 29, years.size, dtype=np.int32)
    hour = rng.integers(0, 24, years.size, dtype=np.int32)
    minute = rng.integers(0, 60, years.size, dtype=np.int32)
    second = rng.integers(0, 60, years.size, dtype=np.int32)
    fraction = rng.integers(0, 1_000_000_000, years.size, dtype=np.int32)
    fields = [years, month, day, hour, minute, second, fraction]
    strings = []
    for y, m, d, h, mm, ss, f in zip(*fields):
        date = f"{y:d}-{m:02d}-{d:02d}"
        strings.append(
            date
            + (
                f"T{h:02d}:{mm:02d}:{ss:02d}.{f:09d}"
                if part == 0
                else f"T{h:02d}:{mm:02d}"
                if part == 1
                else ""
            )
        )
    wanted = np.asarray(strings).astype("datetime64")
    got = _native.datetime64_calendar(*fields, part)
    assert got is not None
    assert wanted.dtype == np.dtype(f"datetime64[{unit}]")
    np.testing.assert_array_equal(got, wanted.view("i8"))


@pytest.mark.parametrize("subfmt", ["date_hms", "date_hm", "date"])
def test_datetime64_leap_exception_precision_and_erfa_warning_count_once(monkeypatch, subfmt):
    labels = np.tile(["2016-12-31T23:59:60", "2017-01-01T00:00:00"], 128)
    actual = Time(labels, format="isot", scale="utc", precision=4).replicate(format="datetime64")
    expected = ReferenceTime(labels, format="isot", scale="utc", precision=4).replicate(
        format="datetime64"
    )
    original = erfa.d2dtf
    calls = []

    def counted(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(erfa, "d2dtf", counted)
    got, error, warns = outcome(lambda: actual.to_value("datetime64", subfmt))
    assert len(calls) == 1
    calls.clear()
    wanted, expected_error, expected_warns = outcome(
        lambda: expected.to_value("datetime64", subfmt)
    )
    assert len(calls) == 1
    assert error == expected_error and warns == expected_warns
    assert actual.precision == expected.precision == 4
    if error is None:
        np.testing.assert_array_equal(got.view("i8"), wanted.view("i8"))
    else:
        assert error[0] is ValueError


def test_native_datetime64_counts_nat_sentinel_leap_and_invalid_arguments():
    fields = [np.full(256, x, dtype=np.int32) for x in [1677, 9, 21, 0, 12, 43, 145224192]]
    result = _native.datetime64_calendar(*fields, 0)
    np.testing.assert_array_equal(result, np.full(256, np.iinfo(np.int64).min))
    assert np.isnat(result.view("datetime64[ns]")).all()
    fields[5] = np.full(256, 60, dtype=np.int32)
    assert _native.datetime64_calendar(*fields, 0) is None
    assert _native.datetime64_calendar(*fields, 1) is not None
    assert _native.datetime64_calendar(*fields, 2) is not None
    with pytest.raises(ValueError, match="layout"):
        _native.datetime64_calendar(*fields, 3)
    with pytest.raises(ValueError, match="length"):
        _native.datetime64_calendar(fields[0][:3], *fields[1:], 0)
    fields[1] = np.full(256, 13, dtype=np.int32)
    with pytest.raises(ValueError, match="range"):
        _native.datetime64_calendar(*fields, 0)
