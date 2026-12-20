"""Differential and state tests for unit-spherical directions with proper motions."""

import json
import os
import subprocess
import sys
import threading
import warnings
from contextlib import nullcontext
from hashlib import sha256

import erfa
import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import (
    ICRS,
    AltAz,
    CartesianRepresentation,
    Latitude,
    SkyCoord,
    SphericalCosLatDifferential,
    SphericalDifferential,
    SphericalRepresentation,
    UnitSphericalCosLatDifferential,
    UnitSphericalRepresentation,
)
from astropy.time import Time, TimeDelta

import rastropy as rt
from rastropy.coordinates import _space_motion as impl

SRC = UnitSphericalRepresentation
DEST = SphericalRepresentation
PAIR = UnitSphericalCosLatDifferential
PLAIN = SphericalDifferential
COS = SphericalCosLatDifferential
RATE = u.mas / u.yr
DT = rt.accelerate_space_motion
LIMIT = 1024
BUILD = impl._SUPPORTED and rt._native.short_stack_fp_supported()
ACTIVE = pytest.mark.skipif(not BUILD, reason="qualified motion build required")
RATES = (impl._NAME, "rust", "position and rates")
POSITION = (impl._NAME, "rust", "position")
DECLINE = (impl._NAME, "astropy", "outside fast domain")


def arrays(n=LIMIT, seed=365):
    rng = np.random.default_rng(seed)
    a = rng.uniform(0, 360, n)
    b = rng.uniform(-89.98, 89.98, n)
    p = rng.normal(0, 210, n)
    q = rng.normal(0, 51, n)
    if n >= 6:
        a[:6] = [-0.0, 0.0, 90.0, 180.0, 270.0, np.nextafter(360.0, 0.0)]
        b[:6] = [0.0, -0.0, -89.99, 89.99, -30.0, 45.0]
        p[:6] = [-0.0, 0.0, -1.0, 1.0, 1.0e6, -1.0e6]
        q[:6] = [0.0, -0.0, 1.0, -1.0, -1.0e6, 1.0e6]
    return a, b, p, q


def rep(n=LIMIT, *, rad=False, rate=RATE, raw=None, dtype="f8", extra=False):
    a, b, p, q = arrays(n) if raw is None else raw
    unit = u.rad if rad else u.deg
    if rad:
        a, b = np.deg2rad(a), np.deg2rad(b)
    d = PAIR(p.astype(dtype, copy=False) << rate, q.astype(dtype, copy=False) << rate, copy=False)
    r = SRC(
        a.astype(dtype, copy=False) << unit,
        b.astype(dtype, copy=False) << unit,
        differentials=d,
        copy=False,
    )
    if extra:
        r.lon.info.name = "longitude_deg"
    return r


def image(q):
    chain, x = [], q
    while x is not None:
        chain.append(
            (
                type(x),
                x.dtype.str,
                x.shape,
                x.strides,
                x.flags.num,
                tuple(getattr(x, "__dict__", {})),
                str(getattr(x, "unit", None)),
            )
        )
        x = x.base
    wrap = getattr(q, "wrap_angle", None)
    marker = None if wrap is None else (type(wrap), str(wrap.unit), wrap.value)
    return chain, sha256(np.asarray(q).tobytes()).digest(), marker


def details(r):
    return (
        type(r),
        tuple(vars(r)),
        [(k, image(getattr(r, k))) for k in r.components],
        [(k, details(d)) for k, d in getattr(r, "differentials", {}).items()],
    )


def snap(c):
    return (
        type(c),
        type(c.frame),
        tuple(vars(c)),
        tuple(vars(c.frame)),
        c.differential_type,
        c.representation_type,
        tuple(sorted(c._extra_frameattr_names)),
        details(c.data),
        [(k, details(v), v is c.data) for k, v in c.frame.cache["representation"].items()],
        None
        if c.obstime is None
        else (
            c.obstime.format,
            c.obstime.scale,
            c.obstime.precision,
            image(np.asarray(c.obstime.jd1)),
            image(np.asarray(c.obstime.jd2)),
        ),
    )


def invoke(fn):
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        try:
            value = fn()
        except Exception as e:
            value = type(e), str(e)
    return value, [(note.category, str(note.message)) for note in notes]


def compare(make, call, *, route=None):
    results, states = [], []
    for scope in (nullcontext, DT):
        value = make()
        start = details(value)
        with rt.capture_dispatch() as count, scope():
            target, notes = invoke(lambda: call(value))
        states.append((start, details(value)))
        if isinstance(target, tuple):
            result = target
        else:
            result = details(target)
            if target.differentials:
                key, diff = next(iter(target.differentials.items()))
                result = result, diff is value.differentials.get(key)
        results.append((result, notes))
        if scope is nullcontext:
            assert not count
    assert states[0] == states[1]
    if route in (RATES, POSITION):
        assert states[1][0] == states[1][1]
    assert results[0] == results[1]
    if route is not None:
        assert count == ({route: 1} if BUILD else {})
    return results[0], count


@pytest.mark.parametrize("n", [1, 1023, 1024, 1025, 8193, 65535])
@pytest.mark.parametrize("rad", [False, True])
def test_positions_and_differentials(n, rad):
    compare(
        lambda: rep(n, rad=rad),
        lambda c: c.represent_as(DEST, PLAIN),
        route=RATES if n >= LIMIT else DECLINE,
    )


@pytest.mark.parametrize("kind", [PLAIN, COS])
def test_after_propagation_aliases(kind):
    def make():
        a, b, p, q = arrays()
        d = kind(p * u.rad / u.yr, q * u.rad / u.yr, np.ones(LIMIT) * u.km / u.s)
        return SRC(np.deg2rad(a) * u.rad, np.deg2rad(b) * u.rad, differentials=d)

    (result, notes), _ = compare(make, lambda c: c.represent_as(DEST, COS), route=POSITION)
    assert not notes and result[-1] is (kind is COS)


def test_owners_unit_identity_and_independent_mutations():
    c = rep()
    saved = details(c)
    with DT():
        a, b = (c.represent_as(DEST, PLAIN) for _ in range(2))
    expected = details(b)
    assert details(a) == expected
    diff = a.differentials["s"]
    assert diff.d_lon.unit is not diff.d_lat.unit
    assert diff.d_lon.unit == diff.d_lat.unit == RATE
    assert diff.d_distance.unit == RATE / u.rad
    assert not np.shares_memory(a.lon, c.lon)
    a.lon[0] = 2.0 * u.deg
    diff.d_lon[0] = 1.0 * RATE
    assert details(c) == saved and details(b) == expected
    assert not np.shares_memory(diff.d_lon, b.differentials["s"].d_lon)


@pytest.mark.parametrize(
    "field,word",
    [
        (0, -1.0),
        (0, 360.0),
        (0, 1e-65),
        (0, np.nan),
        (1, 90.0),
        (1, -90.0),
        (1, np.nextafter(89.99, 90.0)),
        (1, 1e-20),
        (1, np.nan),
        (2, np.nan),
        (3, np.inf),
        (2, -np.inf),
        (2, 1e-160),
        (3, -1e-160),
        (2, 1.0e6 + 1),
    ],
)
def test_raw_outliers_delegate(field, word):
    def make():
        obj = rep()
        d = obj.differentials["s"]
        np.asarray((obj.lon, obj.lat, d.d_lon_coslat, d.d_lat)[field])[-1] = word
        return obj

    compare(make, lambda c: c.represent_as(DEST, PLAIN), route=DECLINE)


@pytest.mark.parametrize(
    "mode",
    [
        "float32",
        "radians_per_year",
        "converted",
        "mismatched",
        "grid",
        "stride",
        "wrap",
        "named",
        "masked",
        "other-key",
        "user-attribute",
        "empty",
        "frozen",
        "unaligned",
        "non-native",
    ],
)
def test_nonstandard_layouts(mode):
    def make():
        if mode == "float32":
            return rep(dtype="f4")
        if mode == "radians_per_year":
            return rep(rate=u.rad / u.yr)
        if mode == "converted":
            return rep(rate=u.mas / u.day)
        if mode == "named":
            return rep(extra=True)
        if mode == "empty":
            return rep(0)
        if mode == "stride":
            return rep(2 * LIMIT)[::2]
        c = rep()
        if mode == "mismatched":
            c.differentials["s"]._d_lat = c.differentials["s"].d_lat.to(u.deg / u.day)
        elif mode == "grid":
            return c.reshape((32, 32))
        elif mode == "wrap":
            c.lon.wrap_angle = 180 * u.deg
        elif mode == "user-attribute":
            c.label = "my own"
        elif mode == "other-key":
            c._differentials["time"] = c._differentials.pop("s")
        elif mode == "masked":
            from astropy.utils.masked import Masked

            c._lat = Masked(c.lat, mask=np.arange(LIMIT) == 7)
        elif mode == "frozen":
            c._lat.flags.writeable = False
        elif mode == "non-native":
            c.differentials["s"]._d_lat = c.differentials["s"].d_lat.astype(">f8")
        elif mode == "unaligned":
            a = np.ndarray(
                (LIMIT,), dtype="f8", buffer=np.empty(8 * LIMIT + 1, dtype="u1"), offset=1
            )
            a[:] = np.asarray(c.lat)
            c._lat = Latitude(a, u.deg, copy=False)
        return c

    compare(
        make, lambda c: c.represent_as(DEST, PLAIN), route=RATES if mode == "frozen" else DECLINE
    )


@pytest.mark.parametrize("n", [LIMIT, LIMIT + 1])
@pytest.mark.parametrize("raw,normalized", [(-1.0, 359.0), (360.0, 0.0)])
def test_raw_input_wrap_is_observable(n, raw, normalized):
    for scope in (nullcontext, DT):
        data = rep(n)
        np.asarray(data.lon)[-1] = raw
        with scope(), rt.capture_dispatch() as calls:
            data.represent_as(DEST, PLAIN)
        assert np.asarray(data.lon)[-1] == normalized
        assert RATES not in calls


def star(n=LIMIT, *, distance=False, radial=False, epoch=True):
    a, b, p, q = arrays(n)
    extra = {}
    if epoch:
        extra["obstime"] = Time(2016.0, format="jyear", scale="tcb")
    if distance:
        extra["distance"] = np.linspace(10.0, 2500.0, n) * u.pc
    if radial:
        extra["radial_velocity"] = np.linspace(-50.0, 50.0, n) * u.km / u.s
    return SkyCoord(
        ra=a * u.deg, dec=b * u.deg, pm_ra_cosdec=p * RATE, pm_dec=q * RATE, frame=ICRS, **extra
    )


def motion(scope, kind):
    c = star(
        distance=kind in ("distance", "six"), radial=kind in ("radial", "six"), epoch=kind != "free"
    )
    t = Time(2025.0, format="jyear", scale="tcb")
    args = dict(new_obstime=t)
    if kind in ("duration", "free"):
        args = dict(dt=10 * u.yr)
    elif kind == "delta":
        args = dict(dt=TimeDelta(-123.0, format="jd"))
    elif kind == "vector":
        args = dict(new_obstime=t + TimeDelta(np.arange(len(c)), format="jd"))
    if kind == "warm":
        c.frame.represent_as(DEST, PLAIN)
    if kind == "slice":
        c = star(2 * LIMIT)[::2]
    first = snap(c)
    with scope(), rt.capture_dispatch() as calls:
        out, notes = invoke(lambda: c.apply_space_motion(**args))
        assert isinstance(out, SkyCoord), out
        start = snap(out)
        cols = tuple(
            image(getattr(out, key))
            for key in ("ra", "dec", "pm_ra_cosdec", "pm_dec", "radial_velocity")
        )
        after = snap(out)
        original = snap(c)
        stamp = out.obstime is args.get("new_obstime")
        again, other = invoke(lambda: c.apply_space_motion(**args))
        assert isinstance(again, SkyCoord)
        assert not np.shares_memory(out.data.lon, again.data.lon)
        end = snap(again)
        final = snap(c)
    return (first, original, start, cols, after, stamp, end, final, notes, other), calls


@pytest.mark.parametrize(
    "kind",
    ["basic", "warm", "duration", "free", "delta", "vector", "slice", "distance", "radial", "six"],
)
def test_public_method_states_and_repeated_calls(kind):
    base, none = motion(nullcontext, kind)
    result, calls = motion(DT, kind)
    assert base == result and not none
    if not BUILD:
        assert not calls
    elif kind in ("basic", "warm", "duration", "free", "delta", "vector"):
        # The original frame caches its first change of representation.
        # The two propagations do two position changes each and requesting
        # RA adds one. Without an epoch the final transform is shorter.
        # The backward step crosses the guard at 89.99 degrees.
        total = 3 if kind == "free" else 5
        assert calls[DECLINE] == (total if kind == "delta" else 0)
        assert calls[POSITION] == (0 if kind == "delta" else total)
        assert calls[RATES] == int(kind != "warm")
        assert result[-1] and result[-1][0][0] is erfa.ErfaWarning
    else:
        assert RATES not in calls


@pytest.mark.parametrize(
    "bad",
    [
        "args",
        "both",
        "missing_epoch",
        "no_velocity",
        "frame",
        "invalid_time",
        "error_warning",
        "invalid_delta",
        "vector_length",
    ],
)
def test_failures_and_state(bad):
    def run(scope):
        c = star(epoch=bad != "missing_epoch")
        t = Time("J2025")
        kw = dict(new_obstime=t)
        if bad == "args":
            kw = {}
        elif bad == "both":
            kw.update(dt=1 * u.yr)
        elif bad == "no_velocity":
            c = SkyCoord(1 * u.deg, 3 * u.deg, obstime=t)
        elif bad == "frame":
            c = SkyCoord(
                az=1 * u.deg,
                alt=3 * u.deg,
                pm_az_cosalt=RATE * 2,
                pm_alt=3 * RATE,
                frame=AltAz,
                obstime=t,
            )
        elif bad == "invalid_time":
            kw = dict(new_obstime="not a Time")
        elif bad == "invalid_delta":
            kw = dict(dt=3 * u.m)
        elif bad == "vector_length":
            kw = dict(new_obstime=Time([2018.0, 2019.0], format="jyear"))
        before = snap(c)
        with scope(), rt.capture_dispatch() as calls:

            def action():
                if bad == "error_warning":
                    warnings.simplefilter("error", erfa.ErfaWarning)
                return c.apply_space_motion(**kw)

            err, w = invoke(action)
        assert isinstance(err, tuple) and issubclass(err[0], Exception)
        return (before, snap(c), err, w), calls

    stock, none = run(nullcontext)
    actual, calls = run(DT)
    assert not none and stock == actual
    if bad == "error_warning" and BUILD:
        assert calls[RATES] == 1 and calls[POSITION] == 0


@pytest.mark.parametrize(
    "how",
    [
        "target-only",
        "none",
        "str",
        "absent",
        "bad-key",
        "duplicate",
        "new-kw",
        "bad-rep",
        "keyword",
        "mapping",
        "cartesian",
    ],
)
def test_original_bindings_and_malformed_calls(how):
    def call(c):
        if how == "absent":
            return c.represent_as()
        if how == "duplicate":
            return c.represent_as(DEST, PLAIN, other_class=DEST)
        if how == "new-kw":
            return c.represent_as(DEST, PLAIN, hello=True)
        if how == "str":
            return c.represent_as("spherical", PLAIN)
        if how == "bad-key":
            return c.represent_as(DEST, {"foo": PLAIN})
        if how == "bad-rep":
            return c.represent_as(42, PLAIN)
        if how == "keyword":
            return c.represent_as(DEST, differential_class=PLAIN)
        if how == "mapping":
            return c.represent_as(DEST, {"s": PLAIN})
        if how == "none":
            return c.represent_as(DEST, None)
        if how == "cartesian":
            return c.represent_as(CartesianRepresentation)
        return c.represent_as(DEST)

    _, calls = compare(rep, call)
    assert not calls


@pytest.mark.parametrize(
    "case",
    ["numerr", "caller", "converter", "different_unit", "raw", "disabled", "flag", "arithmetic"],
)
@ACTIVE
def test_live_guards(case, monkeypatch):
    c = rep()
    baseline = details(c.represent_as(DEST, PLAIN))
    with DT(), rt.capture_dispatch() as count, monkeypatch.context() as patch:
        setting = other = nullcontext()
        if case == "numerr":
            setting = np.errstate(all="raise")
        elif case == "caller":
            original = PAIR.to_cartesian
            patch.setattr(PAIR, "to_cartesian", lambda *a, **k: original(*a, **k))
        elif case == "converter":
            helper = impl.UFUNC_HELPERS[erfa.ufunc.pdp]
            patch.setitem(impl.UFUNC_HELPERS, erfa.ufunc.pdp, lambda *a, **k: helper(*a, **k))
        elif case == "arithmetic":
            helper = impl.UFUNC_HELPERS[np.multiply]
            patch.setitem(impl.UFUNC_HELPERS, np.multiply, lambda *a, **k: helper(*a, **k))
        elif case == "different_unit":
            other = u.add_enabled_equivalencies(u.temperature())
        elif case == "raw":
            patch.setattr(rt._native, "motion_components", None)
        elif case == "disabled":
            other = rt.use_backend("astropy")
        elif case == "flag":
            patch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        with setting, other:
            assert details(c.represent_as(DEST, PLAIN)) == baseline
        assert RATES not in count
    with DT(), rt.capture_dispatch() as restored:
        assert details(c.represent_as(DEST, PLAIN)) == baseline
        assert restored == {RATES: 1}


def test_nested_exit_cached_method_and_exception():
    before = SRC.represent_as
    c = rep()
    bound = c.represent_as
    expect = details(bound(DEST, PLAIN))
    with rt.capture_dispatch() as calls:
        with pytest.raises(LookupError, match="observe"):
            with DT():
                inner = c.represent_as
                assert (SRC.represent_as is not before) is BUILD
                with DT():
                    assert c.represent_as.__func__ is inner.__func__
                    assert details(bound(DEST, PLAIN)) == expect and not calls
                    assert details(inner(DEST, PLAIN)) == expect
                raise LookupError("observe")
        assert SRC.represent_as is before
        assert details(inner(DEST, PLAIN)) == expect
    assert calls == ({RATES: 1} if BUILD else {})


def test_foreign_binding_wins(monkeypatch):
    original = SRC.represent_as

    def foreign(*args, **kwargs):
        return original(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(SRC, "represent_as", foreign)
        with DT():
            assert SRC.represent_as is foreign
    try:
        with DT():
            SRC.represent_as = foreign
        assert SRC.represent_as is foreign
    finally:
        SRC.represent_as = original


def test_worker_thread_uses_reference():
    results = []
    before = SRC.represent_as
    c = rep()
    baseline = details(c.represent_as(DEST, PLAIN))

    def worker():
        with DT(), rt.capture_dispatch() as calls:
            results.append((details(c.represent_as(DEST, PLAIN)), dict(calls)))

    for outer in [DT, nullcontext]:
        with outer():
            th = threading.Thread(target=worker)
            th.start()
            th.join()
        assert SRC.represent_as is before
    assert results == [(baseline, {}), (baseline, {})]


@pytest.mark.parametrize(
    "mode",
    [
        "mismatch",
        "missing",
        "unaligned",
        "byteorder",
        "stride",
        "empty",
        "not_finite",
        "invalid_motion",
        "scalar",
        "integer",
    ],
)
@ACTIVE
def test_private_buffer_contract(mode):
    a, b, p, q = arrays()
    if mode == "mismatch":
        p = p[:-1]
    if mode == "missing":
        q = None
    if mode == "unaligned":
        start = np.empty((a.nbytes + 1,), dtype="u1")[1:].view("f8")
        start[:] = a
        a = start
    if mode == "byteorder":
        # rust-numpy rejects a different byte order at the typed boundary.
        p = p.astype(">f8")
        with pytest.raises(TypeError, match="pm_lon"):
            impl._NATIVE(a, b, True, p, q)
        return
    if mode == "stride":
        a = a[::-1]
    if mode == "empty":
        a, b, p, q = [x[:0] for x in (a, b, p, q)]
    if mode == "not_finite":
        b[-1] = np.nan
    if mode == "invalid_motion":
        q[-1] = np.inf
    if mode in ("scalar", "integer"):
        wrong = np.array(0.0) if mode == "scalar" else a.astype(int)
        with pytest.raises(TypeError):
            impl._NATIVE(wrong, b, True, p, q)
        return
    snapshot = [None if x is None else x.tobytes() for x in (a, b, p, q)]
    assert impl._NATIVE(a, b, True, p, q) is None
    assert snapshot == [None if x is None else x.tobytes() for x in (a, b, p, q)]


@ACTIVE
def test_signed_zero_and_private_owners():
    a, b, p, q = arrays(8192)
    arrays1 = impl._NATIVE(a, b, True, p, q)
    arrays2 = impl._NATIVE(a, b, True)
    assert len(arrays1) == 6 and len(arrays2) == 3
    for idx, v in enumerate(arrays1 + arrays2):
        assert type(v) is np.ndarray and v.shape == (len(a),) and v.dtype == float
        assert v.flags.num == 1287 and v.base is None
        for source in [a, b, p, q, *(arrays1 + arrays2)[:idx]]:
            assert not np.shares_memory(v, source)
    for x, y in zip(arrays1[:3], arrays2, strict=True):
        assert x.tobytes() == y.tobytes()
    assert np.signbit(arrays1[0][0]) and not np.signbit(arrays1[1][1])
    assert np.any(arrays1[5] != 0.0)


def test_fresh_script_state_and_cold_helper(tmp_path):
    script = tmp_path / "stars.py"
    script.write_text("""import warnings
import numpy as np
from astropy import units as u
from astropy.coordinates import SkyCoord
from astropy.time import Time
from astropy.units.quantity_helper.converters import UFUNC_HELPERS as registry
import erfa

a = np.arange(17000, dtype=float)/100
c = SkyCoord(a*u.deg,(a/4)*u.deg,pm_ra_cosdec=(a+10)*u.mas/u.yr,
             pm_dec=(-a)*u.mas/u.yr,obstime=Time('J2016'))
with warnings.catch_warnings(record=True) as w:
    y=c.apply_space_motion(Time('J2025'))
print([str(x.message) for x in w])
funcs = (erfa.ufunc.s2c, erfa.ufunc.p2s, erfa.ufunc.pdp)
print([getattr(dict.get(registry, f), '__name__', None) for f in funcs])
print(sorted(registry.modules))
print(y.data.lon.value.tobytes().hex())
""")
    env = {k: v for k, v in os.environ.items() if k != "RASTROPY_DISABLE_ACCELERATION"}
    path = tmp_path / "calls.json"

    def run(*args):
        return subprocess.run(
            [sys.executable, "-B", *args, str(script)],
            env=env,
            text=True,
            check=True,
            capture_output=True,
        )

    base = run()
    scoped = run("-m", "rastropy", "--scope", "space-motion", "--audit-file", str(path))
    assert (base.stdout, base.stderr) == (scoped.stdout, scoped.stderr)
    events = json.loads(path.read_text())["rastropy_dispatch"]
    if BUILD:
        assert {(e["reason"], e["calls"]) for e in events} == {
            ("position and rates", 1),
            ("position", 2),
        }
        assert all(e["backend"] == "rust" for e in events)
    else:
        assert not events
