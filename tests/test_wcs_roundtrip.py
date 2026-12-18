"""Data, cache state, warnings and fallback tests for small-field round trips."""

import warnings
from contextlib import nullcontext

import numpy as np
import pytest

import rastropy as rt
from rastropy import _native
from rastropy.wcs import _grid

helpers = pytest.importorskip("reproject._wcs_utils")
from test_pixel_mappings import axes, state, views, wcs  # noqa: E402

LABEL = "reproject.pixel_to_pixel_with_roundtrip"
IDENTITY = np.eye(3).ravel().tolist()


def run(a, b, x, y):
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        try:
            result = views(helpers.pixel_to_pixel_with_roundtrip(a, b, x, y))
        except Exception as exc:
            result = type(exc), str(exc)
        return result, [(w.category, str(w.message)) for w in log]


@pytest.mark.parametrize("frame", ["ICRS", "FK5"])
@pytest.mark.parametrize(
    "first,second", [("TAN", "TAN"), ("TAN", "SIN"), ("SIN", "TAN"), ("SIN", "SIN")]
)
@pytest.mark.parametrize("shape", [(65536,), (65537,), (197, 337)])
def test_small_fields_and_cache(frame, first, second, shape):
    def models():
        return wcs(first, frame, convention="cd"), wcs(second, frame, center=123.12)

    x, y = axes(shape)
    x.flags.writeable = False
    saved = x.tobytes(), y.tobytes()
    a, b = models()
    expected = run(a, b, x, y)
    before = state(a), state(b)
    original = helpers.pixel_to_pixel_with_roundtrip
    with (
        rt.accelerate_pixel_mappings(
            reproject=True, bounded_roundtrip=True, max_bytes=2**23
        ) as scope,
        rt.capture_dispatch() as dispatch,
    ):
        c, d = models()
        assert run(c, d, x, y) == expected
        assert (state(c), state(d)) == before
        pair = helpers.pixel_to_pixel_with_roundtrip(c, d, x, y)
        assert views(pair) == expected[0]
        pair[0].base[...] = 0
        assert run(*models(), x, y) == expected
        assert scope.projected == 1 and scope.stores == 1 and scope.hits == 2
        assert scope.bounded_pixels == x.size
        assert dispatch[LABEL, "rust", "bounded roundtrip"] == 1
    assert helpers.pixel_to_pixel_with_roundtrip is original
    assert (x.tobytes(), y.tobytes()) == saved
    assert scope.restored and scope.retained_bytes == 0


@pytest.mark.parametrize(
    "reason", ["edge", "pole", "scale", "wrap", "nonfinite", "unavailable", "missing", "default"]
)
def test_uncertain_or_disabled(reason, monkeypatch):
    def models():
        a, b = wcs(), wcs("SIN")
        if reason == "pole":
            a.wcs.crval[1] = b.wcs.crval[1] = 70
        if reason == "wrap":
            a.wcs.crval[0] = b.wcs.crval[0] = 359.99
        if reason == "scale":
            a.wcs.cdelt = [-0.000001, 0.000001]
        if reason == "missing":
            b.wcs.ctype = ["RA---CAR", "DEC--CAR"]
        return a, b

    x, y = axes((65536,))
    if reason == "edge":
        x += 7000
    if reason == "nonfinite":
        x[40] = np.nan
    if reason == "unavailable":
        monkeypatch.setattr(_native, "wcs_roundtrip_close", None)
    expected = run(*models(), x, y)
    opts = {} if reason == "default" else dict(bounded_roundtrip=True)
    with rt.accelerate_pixel_mappings(reproject=True, **opts) as scope:
        assert run(*models(), x, y) == expected
        assert scope.bounded_pixels == 0


def test_mixed_tiles_and_changes():
    x, y = axes((65537,))
    x[8191] = 5200.0
    a, b = wcs(), wcs("SIN")
    old = run(a, b, x, y)
    x[8191] = 51
    new = run(a, b, x, y)
    c, d = wcs(), wcs("SIN")
    with rt.accelerate_pixel_mappings(
        reproject=True, bounded_roundtrip=True, max_bytes=2**23
    ) as scope:
        x[8191] = 5200.0
        assert run(c, d, x, y) == old
        assert scope.bounded_pixels == 32769
        x[8191] = 51
        assert run(c, d, x, y) == new
        assert scope.bounded_pixels == 32769 + x.size
        d.wcs.crval[0] += 0.01
        b.wcs.crval[0] += 0.01
    expected = run(a, b, x, y)
    with rt.accelerate_pixel_mappings(reproject=True, bounded_roundtrip=True) as scope:
        assert run(c, d, x, y) == expected
        assert scope.bounded_pixels == x.size


def test_parallel_tiles_and_failures():
    x, y = axes((513, 512))
    expected = run(wcs(), wcs("SIN"), x, y)
    original = helpers.pixel_to_pixel_with_roundtrip
    with pytest.raises(TypeError, match="bounded_roundtrip must be a bool"):
        rt.accelerate_pixel_mappings(bounded_roundtrip=1)
    for active in (False, True):
        with (
            rt.accelerate_pixel_mappings(reproject=True, workers=2, bounded_roundtrip=True)
            if active
            else nullcontext() as scope
        ):
            if active:
                assert run(wcs(), wcs("SIN"), x, y) == expected
                assert scope.bounded_pixels == x.size
            failure = run(wcs(), wcs("SIN"), x, y[:-2])
            assert failure[0][0] is ValueError
            if not active:
                original_error = failure
            else:
                assert failure == original_error
    assert helpers.pixel_to_pixel_with_roundtrip is original


@pytest.mark.parametrize("kind", ["TAN", "SIN"])
def test_geometry_gate_and_interior_disagreement(kind):
    m = wcs(kind)
    model = _grid._description(m)
    n = 65537
    y, x = np.indices((1, n), dtype=np.float64)
    x = x.ravel() % 257
    y = y.ravel()
    out = np.column_stack([x, y])
    close = _native.wcs_roundtrip_close
    assert close(x, y, out, model, model, IDENTITY)
    for bad in (1e-3, 1.0, 1e7, np.inf, np.nan):
        damaged = out.copy()
        damaged[123, 1] = bad
        assert not close(x, y, damaged, model, model, IDENTITY)
    assert not close(x[1:], y, out, model, model, IDENTITY)
    assert not close(x, y, out[1:], model, model, IDENTITY)
    assert not close(x, y, out, model, model, [0.0] * 9)
    with pytest.raises(ValueError, match="N by 2"):
        close(x, y, out[:, :1].copy(), model, model, IDENTITY)
