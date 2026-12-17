"""Differential behavior of exact fixed-point Julian input and output."""

import decimal
import sys
import warnings
from contextlib import nullcontext
from fractions import Fraction

import astropy
import erfa
import numpy as np
import pytest
from astropy.time import Time, conf, core, formats, utils

import rastropy as r
from rastropy import _native
from rastropy.time import Time as Local

N = 4096
ACTIVE = (
    sys.version_info[:2] == (3, 12)
    and astropy.__version__ == "7.2.4"
    and np.__version__ == "2.5.5"
    and erfa.__version__ == "2.0.1.5"
    and erfa.version.erfa_version == "2.0.1"
    and _native.short_stack_fp_supported()
)


def array(a):
    return type(a), a.shape, a.dtype, a.flags.num, a.strides, type(a.base), a.tobytes()


def state(t):
    return (
        type(t._time),
        t.format,
        t.in_subfmt,
        t.out_subfmt,
        t.scale,
        t.precision,
        t.writeable,
        array(t.jd1),
        array(t.jd2),
        np.asarray(t.mask).tobytes(),
        "_id_cache" in vars(t),
        tuple(t.cache["format"]),
    )


def outcome(fn, cls):
    with warnings.catch_warnings(record=True) as messages:
        warnings.simplefilter("always")
        try:
            value = fn(cls)
        except (TypeError, ValueError, core.ScaleValueError, decimal.DecimalException) as exc:
            value = type(exc), str(exc), type(exc.__cause__)
        return value, [(w.category, str(w.message)) for w in messages]


def compare(fn, cls):
    before = (Time._get_time_fmt, Time.to_value, formats.day_frac)
    expected = outcome(fn, Time)
    with (
        r.capture_dispatch() as calls,
        r.accelerate_time_scales() if cls is Time else nullcontext(),
    ):
        actual = outcome(fn, cls)
    assert before == (Time._get_time_fmt, Time.to_value, formats.day_frac)
    assert actual == expected
    return calls


def samples(fmt):
    rng = np.random.default_rng(3117)
    start = 10002 if fmt == "mjd" else 2410001
    values = []
    for w in range(1, 20):
        den = 10**w
        ns = [0, 1, den // 2 - 1, den // 2, den // 2 + 1, den - 1]
        ns += rng.integers(0, den, size=227, dtype=np.uint64).tolist()
        for i, n in enumerate(ns):
            values.append(f"{start + i % 2}.{n:0{w}d}")
    return np.resize([str(start), *values], (3, 2, 811))


@pytest.mark.parametrize("cls", [Time, Local])
@pytest.mark.parametrize("fmt", ["jd", "mjd"])
@pytest.mark.parametrize(("dtype", "sub"), [("S32", "bytes"), ("U27", "str")])
def test_fractional_decimal_inputs_and_outputs(cls, fmt, dtype, sub):
    data = samples(fmt).astype(dtype)
    data.flags.writeable = False
    original = array(data)

    def trial(cls):
        t = cls(data, format=fmt, scale="tdb", precision=9, in_subfmt=sub, out_subfmt=sub)
        before = state(t)
        first = t.value
        assert first is getattr(t, fmt)
        first.flat[0] = "1.0"
        assert first is t.to_value(fmt, None)
        other = "jd" if fmt == "mjd" else "mjd"
        converted = getattr(t, other)
        assert converted is t.to_value(other, sub)
        saved = array(converted)
        t[:][0, 0, 0] = t[0, 0, 1]
        assert not t.cache["format"]
        assert first is not t.value
        with conf.set_temp("masked_array_type", "numpy"):
            assert converted is not getattr(t, other)
        return before, array(first), saved, array(t.value), state(t)

    calls = compare(trial, cls)
    assert array(data) == original
    assert calls["time.input", "rust", fmt + ".text"] == int(ACTIVE)
    assert calls["time.output", "rust", "jd.text"] >= int(ACTIVE)
    assert calls["time.output", "rust", "mjd.text"] >= int(ACTIVE)


def around_ties(mjd):
    # Solve m * 5^16 == half +/- offset modulo 2^shift, at and
    # immediately either side of the Decimal rounding interval.
    for shift in range(37, 52):
        den = 1 << shift
        half = den // 2
        radius = half // (10 ** (13 if mjd else 11))
        for offset in {0, 1, radius, radius + 1}:
            for sign in (1, -1):
                m = (half + sign * offset) * pow(5**16, -1, den) % den
                for low in (m, m + den):
                    yield float((2**52 + low) * Fraction(1, 2 ** (shift + 16)))


@pytest.mark.parametrize("fmt", ["jd", "mjd"])
def test_rounding_band_and_tiny_values(fmt):
    ties = list(around_ties(fmt == "mjd"))
    f = np.array([*ties, 0.5, 0.0, np.nextafter(0.0, 1.0), *np.exp2(np.arange(-1074.0, 0.0))])
    f = np.resize(np.r_[f, -f], N)
    day = np.full(N, 2450000.0)
    # Pin witnesses for which going directly to .16f is incorrect.
    base = Fraction(99999, 2) if fmt == "mjd" else Fraction(2450000)
    direct = [round((base + Fraction(x)) * 10**16) for x in ties]
    oracle = Time(day, f, format="jd").to_value(fmt, "str")
    assert any(
        int(decimal.Decimal(s) * 10**16) != d
        for s, d in zip(oracle[: len(ties)], direct, strict=True)
    )

    def trial(cls):
        t = cls(day, f, format="jd")
        return array(t.to_value(fmt, "str")), array(t.to_value(fmt, "bytes"))

    calls = compare(trial, Local)
    assert calls["time.output", "rust", fmt + ".text"] == 2 * int(ACTIVE)


@pytest.mark.parametrize("sub", ["bytes", "str"])
@pytest.mark.parametrize("digits", ["0", "5", "125", "0000000000000001"])
def test_narrowest_dtype_and_padding(sub, digits):
    data = np.resize(["59000." + digits, "59001", "59000.000"], N)

    def trial(cls):
        t = cls(data, format="mjd", out_subfmt=sub)
        return array(t.value), array(t.jd), state(t)

    calls = compare(trial, Time)
    assert calls["time.input", "rust", "mjd.text"] == int(ACTIVE)


@pytest.mark.parametrize(
    "last",
    [
        b"59000.12345678901234567890",
        b"5.9e4",
        b" 59000.1 ",
        b"59000.\xff",
        b"59000.\x0001",
        b"inf",
        b"NaN",
        b"-1.25",
        b"00000",
        b"59000.",
        b"59000.2x",
        b"",
        "５９０００.０",
        "59000.ı",
        "59000.\U0001f600",
    ],
)
def test_last_element_replays_original_failures(last):
    a = np.full(N, "59000.75", dtype="S32" if isinstance(last, bytes) else "U32")
    a[-1] = last
    before = array(a)
    calls = compare(lambda cls: state(cls(a, format="mjd")), Time)
    assert not calls["time.input", "rust", "mjd.text"]
    assert array(a) == before


@pytest.mark.parametrize(
    "kind",
    [
        "mask",
        "subfmt",
        "small",
        "reverse",
        "round",
        "trap",
        "tiny",
        "vector",
        "two",
        "scale",
        "environment",
        "backend",
        "select",
        "unit",
        "outlier",
        "unicode",
        "readonly",
    ],
)
def test_guarded_behavior(kind, monkeypatch):
    data = np.full(N, "58000.1234567890123456")
    if kind == "mask":
        data = np.ma.array(data, mask=np.arange(N) == 1)
    if kind == "small":
        data = data[:42]
    if kind == "reverse":
        data = data[::-1]
    if kind == "outlier":
        data[-1] = "123.4"
    if kind == "unicode":
        data = data.astype(">U22")
    if kind == "readonly":
        data.flags.writeable = False
    if kind == "environment":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
    if kind == "vector":
        monkeypatch.setattr(utils.twoval_to_string, "pyfunc", lambda *a, **kw: "replacement")
    if kind == "select":
        monkeypatch.setattr(utils.decimal_to_twoval, "pyfunc", lambda *a, **kw: (58431.0, 0.0))
    if kind == "unit":
        monkeypatch.setattr(formats.TimeMJD, "unit", 86400, raising=False)

    def trial(cls):
        t = cls(
            data,
            np.zeros_like(data) if kind == "two" else None,
            format="mjd",
            scale="bad" if kind == "scale" else None,
            in_subfmt="bytes" if kind == "subfmt" else "*",
        )
        return state(t), array(t.to_value("mjd", "str"))

    with decimal.localcontext() as ctx, r.use_backend("astropy" if kind == "backend" else "auto"):
        if kind == "round":
            ctx.rounding = decimal.ROUND_DOWN
        if kind == "trap":
            ctx.traps[decimal.Inexact] = True
        if kind == "tiny":
            ctx.Emax = 3
        ctx.clear_flags()
        calls = compare(trial, Local)
        assert not any(ctx.flags.values())
    if kind not in ("unicode", "readonly", "unit"):
        assert not calls["time.input", "rust", "mjd.text"]
    if kind not in ("unicode", "readonly", "reverse"):
        assert not calls["time.output", "rust", "mjd.text"]


def test_malformed_native_layouts_and_endpoints():
    for raw in [
        np.zeros((2, 0), "u1"),
        np.ones((3, 6), "u1"),
        np.ones((3, 132), "u1"),
        np.ones(5, "u1"),
    ]:
        with pytest.raises(ValueError):
            _native.julian_parse(raw, True, True)
    d = np.full(N, 2456123.0)
    f = np.zeros_like(d)
    with pytest.raises(ValueError):
        _native.julian_render(d, f[:-1], False, True)
    for bad in (2410000.0, 2500000.0, 2455010.125, np.nan, np.inf):
        d[-1] = bad
        assert _native.julian_render(d, f, True, False) is None
    for malformed in ("12345Z", "99999.", "12345.00000000000000000001"):
        raw = np.array([malformed], dtype="S32").view("u1").reshape(1, 32)
        assert _native.julian_parse(raw, False, True) is None


@pytest.mark.parametrize("name", ["jd", "mjd"])
def test_fixed_16_at_binary_and_decimal_boundaries(name):
    rng = np.random.default_rng(101)
    digits = [0, 1, 2, 10**16 - 1, 10**16 - 2, *(5 * 10**15 + i for i in range(-5, 6))]
    digits += list(rng.integers(0, 10**16, size=N))
    days = [2410001, 2499998, 2499999] if name == "jd" else [10000, 10001, 99999]
    a = np.array([f"{day}.{n:016d}" for day in days for n in digits], dtype="S")

    def trial(cls):
        t = cls(a, format=name)
        return state(t), array(t.to_value(name, "bytes"))

    calls = compare(trial, Time)
    assert calls["time.input", "rust", name + ".text"] == int(ACTIVE)


@pytest.mark.skipif(not ACTIVE, reason="native Julian text profile")
def test_all_bytes_in_all_sixteen_digits():
    row = np.array([b"59000.1234567890123456"]).view("u1")
    for i in range(6, 22):
        raw = row.copy().reshape(1, 22)
        for byte in range(1, 256):
            raw[0, i] = byte
            assert (_native.julian_parse(raw, False, True) is not None) == (48 <= byte <= 57)
        raw[0, i] = 0
        assert (_native.julian_parse(raw, False, True) is not None) == (i == 21)


def test_public_example(tmp_path):
    from examples.julian_dates import export

    source, target = tmp_path / "mjd.txt", tmp_path / "jd.txt"
    source.write_bytes(b"59000.0000000000000001\n59000.5000000000000000\n" * (N // 2))
    export(source, target)
    ref = target.read_bytes()
    with r.accelerate_time_scales(), r.capture_dispatch() as calls:
        export(source, target)
    assert ref == target.read_bytes()
    assert ref[:50] == b"2459000.5000000000000001\n2459001.0               \n"
    assert calls["time.output", "rust", "jd.text"] == int(ACTIVE)
    source.write_bytes(b"x\n")
    with pytest.raises(ValueError, match="22-byte"):
        export(source, target)
    assert target.read_bytes() == ref


@pytest.mark.skipif(not ACTIVE, reason="native Julian text profile")
@pytest.mark.parametrize(
    ("wide", "mjd"), [(True, True), (True, False), (False, True), (False, False)]
)
def test_native_owner_and_subsequent_narrowing(wide, mjd):
    a = np.full((16, 256), 2455150.0)
    b = np.full_like(a, 1e-16)
    name = "mjd" if mjd else "jd"
    sub = "str" if wide else "bytes"
    for part in (b, np.zeros_like(b)):
        raw, used = _native.julian_render(a, part, wide, mjd)
        assert raw.shape == a.shape and raw.base is None and raw.flags.owndata
        oracle = Time(a, part, format="jd").to_value(name, sub)
        assert raw.dtype.kind == oracle.dtype.kind
        assert raw.dtype.itemsize == (22 if mjd else 24) * (4 if wide else 1)
        assert oracle.dtype.itemsize == used * (4 if wide else 1)
        narrowed = raw.astype(oracle.dtype, copy=False)
        assert (narrowed is raw) == (part is b)
        assert array(narrowed) == array(oracle)
        assert not np.shares_memory(raw, a)
        raw.flat[0] = "abc"
        assert a.flat[0] == 2455150.0
