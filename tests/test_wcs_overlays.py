"""WCSAxes transforms, including cache state, invalid data and both call aliases."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from itertools import permutations

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import FK5, ICRS, Galactic
from astropy.time import Time

import rastropy as rt

pytest.importorskip("matplotlib")
from rastropy import _wcs_overlay as g  # noqa: E402

pytestmark = pytest.mark.skipif(not g._supported(), reason="requires the WCSAxes profile")
C = g._C
RUST = (g._OP, "rust", "rotation")
FIRST = (g._OP, "astropy", "first")
REF = (g._OP, "astropy", "reference")


def overlay(start=Galactic, end=FK5):
    return C(start(), [u.deg] * 2, end(), [u.deg] * 2)


def snapshot(a):
    return type(a), a.dtype.str, a.shape, a.strides, a.flags.num, a.tobytes()


def compare(call, c, points):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            out = call(c, points)
        except Exception as exc:
            value = type(exc), str(exc)
        else:
            value = snapshot(out), out is points, np.shares_memory(out, points)
    return value, [(w.category, str(w.message)) for w in caught]


@pytest.mark.parametrize("start,end", list(permutations((Galactic, ICRS, FK5), 2)))
@pytest.mark.parametrize("order", ["C", "F"])
def test_projections(start, end, order):
    c = overlay(start, end)
    rng = np.random.default_rng(3182026)
    edge = [-360, -180, -1e-30, -0.0, 0.0, 1.0, np.nextafter(360.0, 0), 360, 540, 719]
    pairs = np.array([(x, y) for x in edge for y in (-90, -45, -0.0, 0, 45, 90)], order=order)
    # A single sample can hide double rounding in an intermediate FK5 conversion.
    inputs = [pairs[:1].copy(), pairs]
    for n in [2, 3, 32, 63, 64, 65, 127, 1000, 5000, 65537]:
        inputs.append(np.array(rng.uniform([-360, -90], [720, 90], (n, 2)), order=order))
    saved = []
    with rt.capture_dispatch() as calls, rt.accelerate_wcs_overlays():
        for i, points in enumerate(inputs):
            points.flags.writeable = i % 2 == 0
            before = snapshot(points)
            expected = g._ORIGINAL(c, points)
            fn = c.transform_non_affine if i % 2 else c.transform
            got = fn(points)
            assert snapshot(got) == snapshot(expected)
            assert not np.shares_memory(got, points)
            got[0] = 0
            assert snapshot(fn(points)) == snapshot(expected)
            saved.append((got, snapshot(got)))
            assert before == snapshot(points)
    assert all(snapshot(a) == b for a, b in saved)
    assert calls == {FIRST: 1, RUST: 2 * len(inputs) - 1}


@pytest.mark.parametrize(
    "case",
    [
        "missing",
        "invalid",
        "range",
        "empty",
        "endian",
        "float32",
        "strides",
        "unaligned",
        "shape",
        "one",
        "subclass",
        "unit",
        "equinox",
        "data",
        "same",
        "masked",
        "long",
        "infinite",
    ],
)
def test_reference_cases(case):
    p = np.array([[141.0, 2.0], [144.0, 1.5]])
    c = overlay()
    with rt.capture_dispatch() as log, rt.accelerate_wcs_overlays():
        c.transform(p)
        if case == "missing":
            p[-1, 0] = np.nan
        elif case == "invalid":
            p[-1, 1] = np.nextafter(90.0, np.inf)
        elif case == "range":
            p[-1, 0] = -361
        elif case == "empty":
            p = p[:0]
        elif case == "endian":
            p = p.astype(">f8")
        elif case == "float32":
            p = p.astype("f4")
        elif case == "strides":
            p = p[::-1]
        elif case == "unaligned":
            view = np.ndarray(p.shape, dtype=float, buffer=bytearray(p.nbytes + 1), offset=1)
            view[...] = p
            p = view
        elif case == "shape":
            p = p[:, :1]
        elif case == "one":
            p = p[0]
        elif case == "subclass":
            c = type("Other", (C,), {})(Galactic(), [u.deg] * 2, FK5(), [u.deg] * 2)
        elif case == "unit":
            c._output_units[0] = u.rad
        elif case == "equinox":
            c.output_system = FK5(equinox=Time("J2025", scale="tai"))
        elif case == "data":
            c.input_system = Galactic(l=15 * u.deg, b=60 * u.deg)
        elif case == "same":
            c = overlay(ICRS, ICRS)
        elif case == "masked":
            p = np.ma.array(p, mask=[[True, False], [False, False]])
        elif case == "long":
            p = np.column_stack([p, p[:, 0]])
        elif case == "infinite":
            p[-1, 0] = np.inf
        before = p.tobytes()
        assert compare(g._ORIGINAL, c, p) == compare(C.transform, c, p)
        assert p.tobytes() == before
    assert log == {FIRST: 1, REF: 1}


def test_cache_lifetime_bindings_and_exceptions(monkeypatch):
    c = overlay()
    x = np.array([[21.5, -39.7], [89.0, 12.3]])
    expected = g._ORIGINAL(c, x)
    with rt.capture_dispatch() as log, pytest.raises(RuntimeError, match="interrupt"):
        with rt.accelerate_wcs_overlays():
            c.transform(x)
            with rt.accelerate_wcs_overlays():
                c.transform(x)
            with rt.use_backend("astropy"):
                assert snapshot(c.transform(x)) == snapshot(expected)
            with ThreadPoolExecutor(max_workers=1) as pool:
                assert snapshot(pool.submit(c.transform, x).result()) == snapshot(expected)
            x[0, 0] += 0.25
            assert snapshot(c.transform(x)) == snapshot(g._ORIGINAL(c, x))
            with np.errstate(under="raise"):
                assert snapshot(c.transform(x)) == snapshot(g._ORIGINAL(c, x))
            with monkeypatch.context() as m:
                m.setattr(
                    g.SkyCoord,
                    "transform_to",
                    lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("interrupt")),
                )
                c.transform(x)
    assert log == {FIRST: 1, RUST: 2, REF: 2}
    assert g._ACTIVE.get() is None
    assert C.transform is C.transform_non_affine is g._ORIGINAL
    with rt.capture_dispatch() as calls, rt.accelerate_wcs_overlays():
        c.transform(x)
    assert calls == {FIRST: 1}


def test_mismatched_calibration_or_changed_binding(monkeypatch):
    c = overlay()
    p = np.array([[30.0, 45.0]])
    with monkeypatch.context() as m:
        m.setattr(g, "_rotate", lambda xy, matrices: np.zeros_like(xy))
        with rt.capture_dispatch() as calls, rt.accelerate_wcs_overlays():
            for _ in range(2):
                assert snapshot(c.transform(p)) == snapshot(g._ORIGINAL(c, p))
        assert calls == {FIRST: 1, REF: 1}
    with monkeypatch.context() as m:
        m.setattr(C, "transform_non_affine", g._ORIGINAL)
        with rt.accelerate_wcs_overlays():
            m.setattr(C, "transform_non_affine", None)
            assert snapshot(c.transform(p)) == snapshot(g._ORIGINAL(c, p))
        assert C.transform_non_affine is None
    assert C.transform is C.transform_non_affine is g._ORIGINAL


@pytest.mark.parametrize("other", (Galactic, ICRS))
@pytest.mark.parametrize("reverse", (False, True))
def test_epoch_key_and_two_part_dates(other, reverse):
    rng = np.random.default_rng(2342)
    points = rng.uniform([-360, -90], [720, 90], (400, 2))
    c = overlay(FK5, other)
    if reverse:
        c = c.inverted()

    def change(epoch):
        frame = FK5(equinox=epoch)
        if reverse:
            c.output_system = frame
        else:
            c.input_system = frame

    with rt.capture_dispatch() as log, rt.accelerate_wcs_overlays():
        c.transform(points)
        change(Time("J2000", scale="tt"))
        assert snapshot(g._ORIGINAL(c, points)) == snapshot(c.transform(points))
        assert log == {FIRST: 1, RUST: 1}
        for i in (1e-11, 1e-12, -1e-12, 0.125, 7504.0, -22371.5):
            change(Time(2451545.0, i, format="jd", scale="tt"))
            for _ in range(2):
                assert snapshot(g._ORIGINAL(c, points)) == snapshot(c.transform(points))
        assert log == {FIRST: 7, RUST: 7}


def test_epoch_capacity_and_late_rejection():
    x = np.array([[0.0, -0.0], [180.0, 45.0]])
    c = overlay()
    with rt.capture_dispatch() as log, rt.accelerate_wcs_overlays():
        for i in range(g._MAX_PLANS + 2):
            c.output_system = FK5(equinox=Time(2451545.0 + i, format="jd", scale="tt"))
            assert snapshot(c.transform(x)) == snapshot(g._ORIGINAL(c, x))
        c.output_system = FK5()
        c.transform(x)
        assert log == {FIRST: g._MAX_PLANS, REF: 2, RUST: 1}
        for v in [2399999.0, 2500001.0]:
            c.output_system = FK5(equinox=Time(v, format="jd", scale="tt"))
            assert snapshot(c.transform(x)) == snapshot(g._ORIGINAL(c, x))
        assert log[REF] == 4
    assert g._native.overlay_angles(np.zeros(2), np.ones(3)) is None
    assert g._native.overlay_radians(np.zeros((0, 2))) is None
    assert g._native.overlay_radians(np.zeros((8, 4))[:, ::2]) is None
    assert g._native.overlay_angles(np.zeros(2), np.array([0.0, np.nan])) is None
