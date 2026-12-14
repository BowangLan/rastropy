"""Misaligned Quantity views must work even when conversion preserves the view."""

import astropy.coordinates as a
import astropy.units as u
import numpy as np
import pytest

import rastropy
import rastropy.coordinates as b


@pytest.mark.parametrize("offset", range(1, 8))
@pytest.mark.parametrize("space", [False, True])
@pytest.mark.parametrize("scalar", [False, True])
def test_unaligned_radius_in_native_unit(offset, space, scalar):
    n = 48
    raw = bytearray(8 * n + offset)
    arr = np.ndarray(n, dtype=np.float64, buffer=raw, offset=offset)
    arr[:] = np.linspace(1e-6, 1e-5, n)
    radius = u.Quantity(
        arr[:1].reshape(()) if scalar else arr, u.kpc if space else u.rad, copy=False
    )
    radius.flags.writeable = False
    assert radius.flags.c_contiguous and not radius.flags.aligned
    name = "search_around_3d" if space else "search_around_sky"

    def positions(cls):
        return cls(np.arange(n) * u.deg, np.zeros(n) * u.deg, distance=np.ones(n) * u.kpc)

    first, other = positions(a.SkyCoord), positions(b.SkyCoord)
    before = bytes(raw)
    expected = getattr(a, name)(first, first, radius)
    with rastropy.capture_dispatch() as routes:
        result = getattr(b, name)(other, other, radius)
    assert routes["coordinates." + name, "rust", "sparse radius pairs"] == 1
    assert len(result[0]) == n and type(result) is type(expected)
    for x, y in zip(result, expected, strict=True):
        assert type(x) is type(y) and x.dtype == y.dtype and x.shape == y.shape
        assert getattr(x, "unit", None) == getattr(y, "unit", None)
        assert np.asarray(x).tobytes() == np.asarray(y).tobytes()
    assert bytes(raw) == before and not radius.flags.writeable
    assert list(first.cache) == list(other.cache)
