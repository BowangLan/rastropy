"""Exact calendar input and output comparisons against Astropy 7.2.4."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context
from datetime import datetime, timedelta

import numpy as np
import pytest
from astropy.extern import _strptime
from astropy.time import Time, formats

import rastropy as r
from rastropy.time import Time as Local
from rastropy.time import _text

STAMP = "%Y-%m-%dT%H:%M:%S.%fZ"
MIN = 256


def array(x):
    a = np.asanyarray(x)
    return (
        type(x),
        a.dtype.str,
        a.shape,
        a.strides,
        a.flags.num,
        a.tobytes(),
        type(a.base),
        getattr(a.base, "shape", None),
        getattr(getattr(a.base, "flags", None), "num", None),
        np.ma.getmaskarray(a).tobytes() if hasattr(a, "mask") else None,
    )


def state(t):
    return (
        tuple(sorted(vars(t))),
        tuple(sorted(vars(t._time))),
        t.scale,
        t.format,
        t.precision,
        t.in_subfmt,
        t.out_subfmt,
        t.shape,
        t.isscalar,
        t.masked,
        t.writeable,
        array(t.jd1),
        array(t.jd2),
        np.shares_memory(t.jd1, t.jd2),
        sorted(t.__dict__.get("cache", {})),
    )


def events(fn):
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        try:
            out = fn()
        except Exception as exc:
            out = ("error", type(exc), str(exc), repr(exc.args))
        return out, [(w.category, str(w.message)) for w in log]


def check_result(t):
    before = state(t)
    iso = t.iso
    cache = t.iso is iso
    after = state(t)
    t.precision = 6
    cleared = state(t)
    fields = t.strftime("%Y-%jT%H:%M:%S.%f")
    # Editing one row must leave repeated siblings independent.
    if t.size and not t.isscalar:
        t[(0,) * t.ndim] = Time("2014-02-23T11:32:16.111111", scale=t.scale)
    return before, array(iso), cache, after, cleared, array(fields), state(t)


def dates(n):
    start = datetime(1999, 12, 30, 12, 21, 19, 1001)
    return [start + timedelta(days=i, seconds=37 * i, microseconds=1337 * i) for i in range(n)]


@pytest.mark.parametrize(
    "pattern",
    [
        STAMP,
        "%Y-%m-%d",
        "%d/%m/%y",
        "%Y%j",
        "%Y:%j:%H:%M:%S.%f",
        "%Y%m%dT%H%M%SZ",
        "%Y-%m-%d %H:%M",
        "%Y%m%d_%H",
        "%Y%m%d%H%M%S%f",
        "run%%-%Y-%m-%d %H:%M:%S",
    ],
)
@pytest.mark.parametrize("repeated", [False, True])
@pytest.mark.parametrize("storage", ["U", "S", "list", "tuple"])
def test_numeric_parse_and_later_mutation(pattern, repeated, storage):
    values = np.resize([v.strftime(pattern) for v in dates(7 if repeated else 258)], 258)
    if storage in ("U", "S"):
        values = values.astype(storage + "42").reshape(3, 2, 43)
        values.flags.writeable = False
    else:
        values = (
            values.tolist() if storage == "list" else tuple(v.encode() for v in values.tolist())
        )

    def run(cls):
        t = cls.strptime(values, pattern, precision=4, scale="utc")
        assert type(t) is cls
        return check_result(t)

    expected = run(Time)
    for cls, ctx in ((Time, r.accelerate_time_strings()), (Local, nullcontext())):
        with ctx, r.capture_dispatch() as calls:
            assert run(cls) == expected
        assert calls["time.strptime", "rust", "repeated" if repeated else "distinct"] == 1


@pytest.mark.parametrize("kind", ["iso", "isot"])
@pytest.mark.parametrize("repeat", [False, True])
@pytest.mark.parametrize("dtype", ["U34", "S34"])
@pytest.mark.parametrize("precision", [0, 3, 6, 9])
def test_utc_z_direct_python_parser_exact_seconds(kind, repeat, dtype, precision):
    separator = "T" if kind == "isot" else " "
    samples = [
        f"2016-12-31{separator}23:59:60.000000001Z",
        f"2016-12-31{separator}23:59:59.999999999Z",
        f"2016-12-31{separator}23:59:60.999999999Z",
        f"2017-01-01{separator}00:00:00.0Z",
    ]
    samples += [
        f"2000-02-29{separator}12:01:{i % 60:02d}.{str(100000000 + i * 15199)[: i % 9 + 1]}Z"
        for i in range(8 if repeat else 290)
    ]
    values = np.resize(np.array(samples, dtype=dtype), (17, 19))

    def run(cls):
        t = cls(values, format=kind, precision=precision)
        return state(t), array(t.value), array(t.strftime(STAMP))

    expected = run(Time)
    for cls, ctx in ((Time, r.accelerate_time_strings()), (Local, nullcontext())):
        with ctx, r.capture_dispatch() as calls:
            assert run(cls) == expected
        if r._native.short_stack_fp_supported():
            assert calls["time.utc_strings", "rust", "repeated" if repeat else "distinct"] == 1


@pytest.mark.parametrize("scale", Time.SCALES)
@pytest.mark.parametrize("precision", range(10))
def test_rounding_leap_second_ordinals_and_precision(scale, precision):
    base = np.resize(
        [
            "2000-02-29T11:59:59.999999999",
            "2016-12-31T23:59:59.999999",
            "2017-01-01T00:00:00.123456789",
            "2019-12-31T12:01:00.000000001",
            "2016-12-31T23:59:60.5" if scale == "utc" else "2018-01-01T00:00:01",
        ],
        (16, 17),
    )
    fmt = "%% %Y-%m-%d %H:%M:%S.%f %j %y %f"

    def work(cls):
        t = cls(base, format="isot", scale=scale, precision=precision)
        initial = state(t)
        a = t.strftime(fmt)
        b = t.strftime(fmt)
        assert not np.shares_memory(a, b)
        return initial, array(a), array(b), state(t)

    expected = work(Time)
    with r.capture_dispatch() as counts, r.accelerate_time_strings():
        assert work(Time) == expected
    assert counts["time.strftime", "rust", "repeated"] == 2
    assert work(Local) == expected


@pytest.mark.parametrize(
    "option",
    [
        {},
        dict(precision=9),
        dict(scale="tai"),
        dict(format="mjd"),
        dict(format="iso"),
        dict(format="not-a-format"),
        dict(precision=11),
        dict(scale="invalid"),
        dict(format=None),
        dict(out_subfmt="date_hm"),
    ],
)
def test_arguments_format_transition_and_failure(option):
    v = np.full(300, "2004-11-02T18:26:19.0458Z")

    def run():
        return check_result(Time.strptime(time_string=v, format_string=STAMP, **option))

    expected = events(run)
    with r.accelerate_time_strings():
        assert events(run) == expected


@pytest.mark.parametrize(
    "stamp",
    [
        "1900-02-29T00:00:00.1Z",
        "1999-12-31T24:22:33.333Z",
        "2019-01-01T01:01:60.111Z",
        "2021-01-01T01:01:61.1Z",
        "2150-01-01T00:00:00.1Z",
        "0000-01-02T00:00:00.100Z",
        "2000-01-01T04:05:06.1234567Z",
        "2000-01-01T04:05:06.1234567890Z",
        "broken",
        "2000-01-02T21:30:29.Z",
        "2000-01-01T00:00:00.9z",
        "2000-01-01T00:00:00.٠٠Z",
        "2010-01-01T00:00:00.4\0Z",
    ],
)
@pytest.mark.parametrize("api", ["strptime", "isot"])
def test_first_failure_or_whole_warning_count(stamp, api):
    v = np.full(513, "2017-11-12T01:00:00.015Z", dtype="U48")
    v[12::4] = stamp
    before = v.tobytes()

    def run():
        t = Time.strptime(v, STAMP) if api == "strptime" else Time(v, format="isot")
        return state(t), array(t.strftime(STAMP))

    expected = events(run)
    with r.accelerate_time_strings():
        assert events(run) == expected
    assert v.tobytes() == before


@pytest.mark.parametrize("setting", ["True", "False", "force"])
def test_strict_parser_configuration(setting):
    a = np.full(260, "2022-10-20T10:05:06.001Z")
    with formats.conf.set_temp("use_fast_parser", setting):
        for fn in (lambda: Time(a, format="isot"), lambda: Time.strptime(a, STAMP)):
            ref = events(lambda: state(fn()))
            with r.accelerate_time_strings():
                assert events(lambda: state(fn())) == ref
            assert formats.conf.use_fast_parser == setting


@pytest.mark.parametrize("size", [0, 1, 255, 256, 257, 8193])
def test_shape_thresholds_and_array_storage(size):
    a = np.array([f"2021-01-01T01:02:03.{i:06d}Z" for i in range(size)], dtype="U27")

    def work():
        t = Time.strptime(a, STAMP)
        return state(t), array(t.strftime(STAMP))

    ref = events(work)
    with r.capture_dispatch() as routes, r.accelerate_time_strings():
        assert events(work) == ref
    for name in ("strptime", "strftime"):
        assert routes["time." + name, "rust", "distinct"] == int(size >= MIN)


@pytest.mark.parametrize("levels", [0, 1, 4, 5, 6])
def test_regex_cache_transitions(levels):
    cache = _strptime._regex_cache
    original = cache.copy()

    def run():
        cache.clear()
        for i in range(levels):
            _strptime._strptime("2014-" + str(i), "%Y-" + str(i))
        t = Time.strptime(np.full(288, "2014-01-01T01:02:03.1Z"), STAMP)
        return tuple((key, v.pattern) for key, v in cache.items()), state(t)

    try:
        expected = run()
        with r.accelerate_time_strings():
            assert run() == expected
    finally:
        cache.clear()
        cache.update(original)


def test_hook_identity_restoration_and_exceptions(monkeypatch):
    before = (
        vars(Time)["strptime"],
        Time.strftime,
        formats.TimeISO.get_jds_python,
        formats.TimeString.value,
    )
    t = Time(np.full(400, 60000.0), format="mjd")
    with pytest.raises(LookupError), r.capture_dispatch() as calls, r.accelerate_time_strings():
        saved = t.strftime
        copied = copy_context()
        with r.accelerate_time_strings():
            saved(STAMP)
        with r.use_backend("astropy"):
            t.strftime(STAMP)
        Context().run(saved, STAMP)
        with ThreadPoolExecutor(max_workers=1) as executor:
            executor.submit(saved, STAMP).result()
            with pytest.raises(RuntimeError, match="main thread"):
                executor.submit(lambda: r.accelerate_time_strings().__enter__()).result()
        raise LookupError
    assert before == (
        vars(Time)["strptime"],
        Time.strftime,
        formats.TimeISO.get_jds_python,
        formats.TimeString.value,
    )
    assert calls["time.strftime", "rust", "repeated"] == 1
    copied.run(saved, STAMP)
    assert calls["time.strftime", "rust", "repeated"] == 1
    with r.accelerate_time_strings(), r.capture_dispatch() as calls:
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        t.strftime(STAMP)
        assert not calls


def test_registry_overrides_and_drift(monkeypatch):
    t = Time(np.arange(256) + 59000, format="mjd")
    with monkeypatch.context() as changes:
        with r.accelerate_time_strings():
            changes.setattr(Time, "strftime", lambda self, format_spec: "custom")
            assert t.strftime(STAMP) == "custom"
        assert t.strftime(STAMP) == "custom"
    with r.capture_dispatch() as calls, r.accelerate_time_strings():
        monkeypatch.setattr(_text._native, "time_text_format", lambda *_: pytest.fail("unexpected"))
        t.strftime(STAMP)
        assert not calls


def test_scalar_mask_custom_and_byteorder():
    text = np.full(514, "2000-01-01T12:00:01.9Z")
    bad = text.astype("S30")
    bad[266] = b"\xff"
    masked = Time(np.ma.array(np.full(260, 60000.0), mask=np.arange(260) % 2), format="mjd")

    class Child(Time):
        pass

    def work():
        return [
            events(lambda: state(Time.strptime(s, STAMP)))
            for s in (
                text[0],
                text[::-1],
                bad,
                text.astype(">U30"),
                text.astype("O"),
                np.arange(300),
            )
        ] + [
            events(lambda: array(masked.strftime(STAMP))),
            events(lambda: state(Child.strptime(text, STAMP))),
        ]

    expected = work()
    with r.capture_dispatch() as calls, r.accelerate_time_strings():
        assert work() == expected
    assert not any(op == "time.strptime" for op, _, _ in calls)


@pytest.mark.parametrize(
    "pattern",
    [
        "%a",
        "%b/%d/%y",
        "%s",
        "%c %B",
        "%Z",
        "%x %X",
        "%F",
        "%%f",
        "%",
        "%H:%M:%S %z",
        "🕒 %Y",
        "",
        None,
    ],
)
def test_unsupported_output_patterns(pattern):
    t = Time(np.arange(257) + 53000, format="mjd", scale="tai")
    expected = events(lambda: array(t.strftime(pattern)))
    with r.accelerate_time_strings(), r.capture_dispatch() as records:
        assert events(lambda: array(t.strftime(pattern))) == expected
    assert not records


def test_private_dictionary_collision_and_buffers():
    keys = np.zeros((2048, 8), dtype=np.uint8)
    alternate = keys.copy()
    alternate[::2, -1] = 128
    first, codes = r._native.time_text_groups(keys, alternate)
    assert first.tolist() == [0, 1]
    np.testing.assert_array_equal(alternate[first][codes], alternate)
    with pytest.raises(ValueError):
        r._native.time_text_groups(keys, alternate[:12])
    with pytest.raises(ValueError):
        r._native.time_text_parse(keys[::-1], 1, STAMP)
    with pytest.raises(TypeError):
        r._native.time_text_format(np.zeros((7, 256), dtype=">i4"), 3, STAMP)
    assert r._native.time_text_parse(keys, 0, STAMP) is None
    assert r._native.time_text_format(np.zeros((7, 256), dtype="i4"), 10, STAMP) is None
    assert r._native.time_text_format(np.zeros((6, 256), dtype="i4"), 0, STAMP) is None
