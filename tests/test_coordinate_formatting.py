"""Differential formatting of real Astropy arrays, including frame and warning state."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context
from itertools import product
from pathlib import Path

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import Angle, Latitude, Longitude, SkyCoord, SphericalRepresentation
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy
from rastropy import _native
from rastropy.coordinates import SkyCoord as Local
from rastropy.coordinates import _format

SAVED = SkyCoord.to_string, Angle.to_string
SKY = "coordinates.SkyCoord.to_string"
SINGLE = ("coordinates.Angle.to_string", "rust", "batch")
N = 128


def values():
    boundaries = np.array(
        [
            0.0,
            -0.0,
            1e-12,
            -1e-12,
            1e-4,
            1e-5,
            9.99999999e-5,
            -0.5,
            0.5,
            1.0,
            2.675,
            1.125,
            -1.375,
            59.5 / 3600,
            59.995 / 3600,
            0.999999999999,
            0.99999,
            1.5,
            9.99999999,
            15.0,
            89.99999,
            90.0,
        ]
    )
    a = np.r_[
        boundaries, np.nextafter(boundaries[4:], -np.inf), np.nextafter(boundaries[4:], np.inf)
    ]
    return np.resize(a, N)


def array(a):
    if type(a) is list:
        return type(a), tuple((type(item), item) for item in a)
    if not isinstance(a, np.ndarray):
        return type(a), a
    return (
        type(a),
        a.dtype,
        a.shape,
        a.strides,
        a.flags.num,
        np.asarray(a).tobytes(),
        None if a.base is None else (type(a.base), a.base.shape, a.base.strides, a.base.flags.num),
    )


def state(obj):
    if isinstance(obj, Angle):
        return obj.unit, array(obj), tuple(vars(obj))
    frame = obj.frame
    cache = frame.cache.get("representation", {})
    return (
        array(frame.data.lon),
        array(frame.data.lat),
        tuple(vars(frame)),
        [(k, type(v), v is frame.data, array(v.lon), array(v.lat)) for k, v in cache.items()],
    )


def observe(obj, args, kw, scope, invalid="ignore", action="default", twice=False):
    before = state(obj)
    with (
        np.errstate(invalid=invalid),
        warnings.catch_warnings(record=True) as seen,
        rastropy.capture_dispatch() as calls,
    ):
        warnings.resetwarnings()
        warnings.simplefilter(action)
        with rastropy.accelerate_coordinate_formatting() if scope else nullcontext():
            try:
                out = obj.to_string(*args, **kw)
                result = array(out)
                if twice:
                    first = obj.frame.represent_as(SphericalRepresentation)
                    second = obj.to_string(*args, **kw)
                    assert result == array(second)
                    assert obj.frame.represent_as(SphericalRepresentation) is first
                    assert out is not second
            except (AssertionError, KeyboardInterrupt):
                raise
            except Exception as exc:
                result = (type(exc), str(exc))
        messages = [(w.category, str(w.message), Path(w.filename).name, w.lineno) for w in seen]
    assert (SkyCoord.to_string, Angle.to_string) == SAVED
    return (before, result, state(obj), messages), calls


def compare(make, args=(), kw=None, *, local=False, **params):
    kw = {} if kw is None else kw
    ref, calls = observe(make(SkyCoord), args, kw, False, **params)
    assert not calls
    got, calls = observe(make(Local if local else SkyCoord), args, kw, not local, **params)
    assert got == ref
    return calls


@pytest.mark.parametrize("style", ["decimal", "hmsdms", "dms"])
@pytest.mark.parametrize("frame", ["icrs", "galactic", "fk5", "fk4"])
@pytest.mark.parametrize("dtype", ["<f8", ">f8", "f4"])
def test_frame(style, frame, dtype):
    rng = np.random.default_rng(245)
    a = rng.uniform(0, 360, N).astype(dtype)
    b = rng.uniform(-90, 90, N).astype(dtype)

    def make(cls):
        return cls(a, b, unit="deg", frame=frame)

    assert compare(make, (style,), twice=True) == {(SKY, "rust", style): 2}


@pytest.mark.parametrize("local", [False, True])
@pytest.mark.parametrize("shape", [(128,), (2, 8, 8), (1, 128)])
@pytest.mark.parametrize(
    "style,kw",
    [
        ("decimal", dict(precision=3, alwayssign=True)),
        ("decimal", dict(unit=u.hourangle, format="unicode")),
        ("hmsdms", dict(sep=":", precision=2)),
        ("dms", dict(format="latex", fields=1, pad=True)),
        ("hmsdms", dict(format="latex_inline", fields=2)),
        ("hmsdms", dict(format="unicode", precision=0)),
        ("dms", dict(sep=("x", " y ", "z"), precision=9)),
        ("decimal", dict(decimal=False, sep="", precision=5)),
    ],
)
def test_arrays(local, shape, style, kw):
    def make(cls):
        a = np.linspace(1, 359, N).reshape(shape)
        b = np.linspace(-89.99, 89.99, N).reshape(shape)
        return cls(a, b, distance=np.ones(shape) * u.pc, unit=(u.deg, u.deg, u.pc))

    assert compare(make, (style,), kw, local=local) == {(SKY, "rust", style): 1}


@pytest.mark.parametrize("precision", [None, 0, 1, 2, 3, 5, 8, 10, 12])
@pytest.mark.parametrize("fields", [1, 2, 3])
@pytest.mark.parametrize("sep", ["fromunit", ":", "", "-:", ("°", "′", "″")])
def test_sexagesimal(precision, fields, sep):
    assert compare(
        lambda _: Angle(values(), u.deg),
        kw=dict(precision=precision, fields=fields, sep=sep, alwayssign=True, pad=True),
    ) == {SINGLE: 1}


@pytest.mark.parametrize("precision", [None, 0, 1, 2, 6, 12])
@pytest.mark.parametrize("fmt", [None, "generic", "unicode", "latex", "latex_inline"])
def test_decimal(precision, fmt):
    a = np.r_[values(), np.linspace(-36000.0, 36000.0, 128)]
    assert compare(
        lambda _: Angle(a, u.deg), kw=dict(decimal=True, format=fmt, precision=precision)
    ) == {SINGLE: 1}


@pytest.mark.parametrize("cls", [Angle, Latitude, Longitude])
@pytest.mark.parametrize(
    "source,target",
    [
        (u.deg, "hour"),
        (u.deg, u.rad),
        (u.rad, u.deg),
        (u.hourangle, u.deg),
        (u.deg, u.arcmin),
        (u.deg, "arcsec"),
        (u.arcmin, None),
        (u.deg, "degree"),
    ],
)
def test_public_angle_conversions(cls, source, target):
    def make(_):
        return cls(np.linspace(0.001, 1.0, N).reshape(16, 8), source)

    assert compare(make, (target, False, "fromunit", 3)) == {SINGLE: 1}


@pytest.mark.parametrize("n", [0, 1, 127, 128, 129])
@pytest.mark.parametrize("sky", [False, True])
def test_thresholds(n, sky):
    def make(cls):
        x = np.arange(n) * 0.1
        return cls(x, x, unit="deg") if sky else Angle(x, "deg")

    route = (SKY, "rust", "decimal") if sky else SINGLE
    assert compare(make) == ({route: 1} if n >= N else {})


@pytest.mark.parametrize(
    "style,kw",
    [
        ("foo", {}),
        ("decimal", dict(sep=":")),
        ("dms", dict(precision=-1)),
        ("hmsdms", dict(fields=0)),
        ("dms", dict(fields=4)),
        ("hmsdms", dict(format="invalid")),
        ("dms", dict(sep=["::", "'"])),
        ("dms", dict(sep="abcd")),
        ("decimal", dict(unit="kg")),
        ("decimal", dict(unknown=True)),
        ("hmsdms", dict(precision=14)),
        ("hmsdms", dict(sep=("\0", "x"))),
        ("decimal", dict(precision=np.int32(2))),
    ],
)
def test_failure_or_delegation(style, kw):
    assert not compare(lambda cls: cls(np.zeros(N), np.zeros(N), unit="deg"), (style,), kw)


@pytest.mark.parametrize("x", [np.nan, np.inf, -np.inf, 1e-30, 36000.0001, 2.0**800])
def test_late_decline(x):
    a = np.ones(N)
    a[-1] = x
    assert not compare(lambda _: Angle(a, u.deg))


@pytest.mark.parametrize(
    "invalid,action",
    list(product(["warn", "ignore", "raise"], ["default", "always", "error", "ignore"])),
)
@pytest.mark.parametrize("sky", [False, True])
def test_floating_warnings(invalid, action, sky):
    def make(cls):
        a = np.full(N, 1.25)
        return cls(a, a, unit="deg") if sky else Angle(a, u.deg)

    calls = compare(make, invalid=invalid, action=action)
    assert bool(calls) == (
        invalid == "ignore" or (invalid == "warn" and action in ("default", "ignore"))
    )


@pytest.mark.parametrize("style", ["decimal", "hmsdms", "dms"])
@pytest.mark.parametrize("last", [0.0, -0.0, 0.21, 0.99999999999999, 1.0, 13.75])
def test_warning_position(style, last):
    a = np.zeros(N)
    a[:2] = [38.0, 19.0]
    a[-1] = last
    assert compare(lambda cls: cls(a, a, unit="deg"), (style,), dict(precision=2), invalid="warn")
    assert compare(
        lambda _: Angle(a, u.deg), kw=dict(decimal=style == "decimal", precision=2), invalid="warn"
    )


def test_class_inheritance_and_saved_alias(monkeypatch):
    class Child(Angle):
        pass

    class Other(SkyCoord):
        pass

    x = np.ones(N)
    c = SkyCoord(x, x, unit="deg")
    original = c.to_string

    def exercise():
        with rastropy.capture_dispatch() as calls, np.errstate(invalid="ignore"):
            c.to_string()
        return calls

    with pytest.raises(LookupError), rastropy.accelerate_coordinate_formatting():
        with rastropy.accelerate_coordinate_formatting():
            assert exercise() == {(SKY, "rust", "decimal"): 1}
        with rastropy.capture_dispatch() as calls, np.errstate(invalid="ignore"):
            assert original() == ["1 1"] * N
            Other(x, x, unit="deg").to_string()
            Child(x, u.deg).to_string()
            assert not calls
        assert not Context().run(exercise)
        with ThreadPoolExecutor(1) as ex:
            assert not ex.submit(copy_context().run, exercise).result()
        with rastropy.use_backend("astropy"):
            assert not exercise()
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        assert not exercise()
        raise LookupError
    assert (SkyCoord.to_string, Angle.to_string) == SAVED


def test_replacement_and_restoration(monkeypatch):
    def original(self, *args, **kw):
        return SAVED[1](self, *args, **kw)

    monkeypatch.setattr(Angle, "to_string", Angle.to_string)
    with rastropy.accelerate_coordinate_formatting():
        Angle.to_string = original
        with rastropy.capture_dispatch() as calls, np.errstate(invalid="ignore"):
            x = np.ones(N)
            SkyCoord(x, x, unit="deg").to_string()
            assert not calls
    assert Angle.to_string is original and SkyCoord.to_string is SAVED[0]


def test_readonly_noncontiguous_and_cached_representation():
    def make(cls):
        x = np.linspace(1, 35, 2 * N).reshape(16, 16).T[:, ::2]
        x.flags.writeable = False
        c = cls(x, x, unit="deg", copy=False)
        c.frame.represent_as(SphericalRepresentation)
        return c

    assert compare(make, ("hmsdms",), twice=True) == {(SKY, "rust", "hmsdms"): 2}
    assert not compare(lambda _: Angle(np.arange(256.0).reshape(16, 16).T, u.deg))


def test_private_invalid_args():
    spec = (False, 2, 3, False, True, (": ", ":", ""), False)
    x = np.ones(N)
    for left, right in ((x[::2], x), (x, x[::2]), (x, x[1:]), (x[:0], x[:0])):
        with pytest.raises(ValueError):
            _native.render_angles(left, right, spec, spec)
    for i, arg in [(1, 13), (1, -2), (2, 0), (2, 4), (5, ("A" * 65, "", ""))]:
        bad = list(spec)
        bad[i] = arg
        with pytest.raises(ValueError):
            _native.render_angles(x, x, tuple(bad), spec)
    for invalid in (np.nan, np.inf, 36001.0, 1e-13):
        x[-1] = invalid
        assert _native.render_angles(x, x, spec, spec) is None


@given(
    st.lists(
        st.floats(min_value=1e-12, max_value=36000.0, allow_nan=False, allow_infinity=False),
        min_size=4,
        max_size=128,
    ),
    st.sampled_from([None, 0, 1, 2, 6, 8, 12]),
    st.booleans(),
)
@settings(max_examples=50, deadline=None)
def test_randomized_float_text(xs, p, d):
    a = np.resize(xs, N)
    a[::3] *= -1
    assert compare(lambda _: Angle(a, u.deg), kw=dict(precision=p, decimal=d)) == {SINGLE: 1}


def test_different_astropy_version(monkeypatch):
    monkeypatch.setattr(_format.astropy, "__version__", "8.0.0")
    assert not compare(lambda _: Angle(np.ones(N), u.deg))


@pytest.mark.parametrize("kind", ["masked", "motion", "cartesian", "scalar", "tiny", "nan"])
def test_unsupported_sky(kind):
    def make(cls):
        a = np.linspace(0.1, 10, N)
        if kind == "scalar":
            return cls(2.0, -0.0, unit="deg")
        if kind == "cartesian":
            return cls(x=a, y=a, z=a, representation_type="cartesian")
        if kind == "motion":
            return cls(a * u.deg, a * u.deg, pm_ra_cosdec=a * u.mas / u.yr, pm_dec=a * u.mas / u.yr)
        if kind == "masked":
            from astropy.utils.masked import Masked

            return cls(Masked(a * u.deg, mask=a > 3), a * u.deg)
        a[-1] = 1e-22 if kind == "tiny" else np.nan
        return cls(a, a, unit="deg")

    ref, fast = make(SkyCoord), make(SkyCoord)

    def exercise(c, scope):
        with (
            np.errstate(invalid="ignore"),
            rastropy.capture_dispatch() as calls,
            rastropy.accelerate_coordinate_formatting() if scope else nullcontext(),
        ):
            try:
                out = array(c.to_string("dms"))
            except Exception as exc:
                out = (type(exc), str(exc))
            assert not calls
            return out

    assert exercise(ref, False) == exercise(fast, True)


@pytest.mark.parametrize("style", ["hmsdms", "dms", "decimal"])
def test_duplicate_conversion_keeps_cache_and_avoids_stale_text(style):
    with (
        np.errstate(invalid="ignore"),
        rastropy.accelerate_coordinate_formatting(),
        rastropy.capture_dispatch() as calls,
    ):
        c = SkyCoord(np.ones(N), np.zeros(N), unit="deg")
        first = c.to_string(style)
        first[0] = "mutated"
        second = c.to_string(style)
        assert second[0] != first[0] and second[0] == second[1]
        c.frame.represent_as(SphericalRepresentation).lon[1] = 7 * u.deg
        third = c.to_string(style)
        assert third[0] == second[0] and third[1] != second[1]
        assert calls == {(SKY, "rust", style): 3}


@pytest.mark.parametrize("style", ["decimal", "hmsdms"])
def test_broadcast_to_grid(style):
    def make(cls):
        x = np.linspace(1, 20, 16)
        return cls(x[:, None], x[None, :], unit="deg")

    assert compare(make, (style,), twice=True) == {(SKY, "rust", style): 2}
