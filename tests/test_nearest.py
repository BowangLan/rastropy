"""Exact differential checks of first-hit spherical catalogue matching."""

import inspect
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context

import astropy
import astropy.coordinates as ac
import numpy as np
import pytest
import scipy
from astropy import units as u
from scipy.spatial import KDTree
from test_sky_search import arrays, caches, exact

import rastropy as rt
from rastropy import _native
from rastropy import coordinates as local

OP = "coordinates.match_coordinates_sky"
EVENT = (OP, "rust", "fresh nearest")
RECOVER = (OP, "scipy", "ambiguous nearest rows")
pytestmark = pytest.mark.skipif(
    (astropy.__version__, np.__version__, scipy.__version__) != ("7.2.4", "2.5.5", "1.18.1")
    or not _native.short_stack_fp_supported()
    or sys.byteorder != "little",
    reason="pinned fresh-tree profile",
)


def make(cls, frame, n, seed, dtype="f8", unit=u.deg):
    rng = np.random.default_rng(seed)
    x = rng.uniform(0, 360, n)
    y = rng.uniform(-89.9, 89.9, n)
    if unit is u.rad:
        x, y = np.deg2rad(x), np.deg2rad(y)
    return cls(x.astype(dtype), y.astype(dtype), unit=unit, frame=frame)


def compare(x, y):
    exact(x, y)
    for a, b in zip(x, y, strict=True):
        while isinstance(a, np.ndarray) and a.base is not None and b.base is not None:
            a, b = a.base, b.base
            exact(a, b)
        if isinstance(a, memoryview):
            for prop in ("format", "strides", "shape", "readonly", "itemsize", "suboffsets"):
                assert getattr(a, prop) == getattr(b, prop)
            assert type(a.obj) is type(b.obj)
            assert a.obj[0, 0] == b.obj[0, 0]
            a, b = a.obj.base, b.obj.base
            exact(a, b)
        assert a.base is b.base is None


@pytest.mark.parametrize("frame", ["icrs", "galactic"])
@pytest.mark.parametrize("dtype,unit", [("f8", u.deg), ("f4", u.deg), ("f8", u.rad)])
@pytest.mark.parametrize("mode", ["scope", "local", "function", "nostore"])
def test_public_storage_cache_and_reuse(frame, dtype, unit, mode):
    def case(cls):
        return make(cls, frame, 8192, 65, dtype, unit), make(cls, frame, 9819, 84, dtype, unit)

    def call(pkg, a, b):
        if mode in ("scope", "local"):
            return a.match_to_catalog_sky(b)
        return pkg.match_coordinates_sky(a, b, storekdtree=key)

    key = False if mode == "nostore" else ("other" if mode == "function" else "_kdtree_sky")
    ref = case(ac.SkyCoord)
    test = case(local.SkyCoord if mode == "local" else ac.SkyCoord)
    before = list(map(arrays, test))
    original = ac.SkyCoord.match_to_catalog_sky
    saved = None
    for step in ("first", "repeat", "clear"):
        if step == "clear" and key:
            for _, c in (ref, test):
                del c.cache[key]
        expected = call(ac, *ref)
        with rt.capture_dispatch() as events:
            if mode == "scope":
                with rt.accelerate_geometry():
                    assert inspect.signature(ac.SkyCoord.match_to_catalog_sky) == inspect.signature(
                        original
                    )
                    actual = call(ac, *test)
            else:
                actual = call(local, *test)
        assert ac.SkyCoord.match_to_catalog_sky is original
        assert events[EVENT] == int(step != "repeat" or not key)
        compare(actual, expected)
        for x, y in zip(test, ref, strict=True):
            caches(x, y)
        if key:
            assert type(test[1].cache[key]) is KDTree
            if step == "repeat":
                assert test[1].cache[key] is saved
            saved = test[1].cache[key]
        assert list(map(arrays, test)) == before
        actual[0][0] = 0
        assert list(map(arrays, test)) == before


@pytest.mark.parametrize("workers", [1, 2, 8])
def test_duplicate_ties_wrap_poles_and_self(workers):
    def pair():
        c = make(ac.SkyCoord, "icrs", 131105, 64)
        c.data.lon[:9] = [
            0.0,
            0.0,
            180.0,
            90.0,
            270.0,
            0.0,
            0.0,
            np.nextafter(360.0, 0.0),
            180.0,
        ] * u.deg
        c.data.lat[:9] = [0.0, 0.0, 90.0, -90.0, 0.0, -90.0, 90.0, 0.0, -0.0] * u.deg
        c.cache.clear()
        return c

    first, second = pair(), pair()
    expected = first.match_to_catalog_sky(first)
    with rt.accelerate_geometry(workers=workers), rt.capture_dispatch() as log:
        got = second.match_to_catalog_sky(second, nthneighbor=1)
    compare(got, expected)
    assert log[EVENT] == log[RECOVER] == 1
    caches(second, first)


def evaluate(query, catalog, k):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            out = query.match_to_catalog_sky(catalog, nthneighbor=k)
        except Exception as exc:
            out = (type(exc), exc.args)
    return out, [(x.category, str(x.message)) for x in seen]


@pytest.mark.parametrize(
    "case",
    [
        "empty",
        "small",
        "second",
        "bad_rank",
        "boolean",
        "nan_query",
        "nan_catalog",
        "physical",
        "frame",
        "invalid",
        "cache",
        "mutated_cache",
        "hook",
        "disabled",
        "thread",
        "error_policy",
        "kernel",
        "backend",
    ],
)
def test_unhandled_calls_and_exceptions(case, monkeypatch):
    def prepare():
        q = make(ac.SkyCoord, "icrs", 8191 if case == "small" else 8192, 57)
        c = make(ac.SkyCoord, "galactic" if case == "frame" else "icrs", 8203, 55)
        if case == "empty":
            c = c[:0]
        if case == "physical":
            c = ac.SkyCoord(c.ra, c.dec, distance=np.ones(len(c)) * u.pc)
        if case == "invalid":
            c = object()
        if case == "nan_query":
            q.data.lat[-1] = np.nan * u.deg
        if case == "nan_catalog":
            c.data.lon[-1] = np.nan * u.deg
        if case == "cache":
            c.cache["_kdtree_sky"] = "damaged"
        if case == "mutated_cache":
            q.match_to_catalog_sky(c)
            tree = c.cache["_kdtree_sky"]
            tree.data.flags.writeable = True
            tree.data[0] = tree.data[-1]
        return q, c

    ref, test = prepare(), prepare()
    k = {"second": 2, "bad_rank": 0, "boolean": True}.get(case, 1)
    if case == "hook":

        def fail(*args, **kwargs):
            raise RuntimeError("caller query")

        monkeypatch.setattr(KDTree, "query", fail)
    if case == "disabled":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    if case == "kernel":
        monkeypatch.setattr(_native, "nearest_rows", None)
    expected = evaluate(*ref, k)
    with rt.accelerate_geometry(), rt.capture_dispatch() as events:
        if case == "thread":
            with ThreadPoolExecutor(1) as pool:
                actual = pool.submit(copy_context().run, evaluate, *test, k).result()
        elif case == "error_policy":
            with np.errstate(over="raise"):
                actual = evaluate(*test, k)
        elif case == "backend":
            with rt.use_backend("astropy"):
                actual = evaluate(*test, k)
        else:
            actual = evaluate(*test, k)
    assert actual[1] == expected[1] and events[EVENT] == 0
    exact(actual[0], expected[0])
    if case in ("nan_query", "nan_catalog", "hook", "bad_rank"):
        assert "_kdtree_sky" not in test[1].cache


@pytest.mark.parametrize("seed", [0, 11, 87])
def test_arbitrary_order_with_brute_force_and_uncertainty(seed):
    rng = np.random.default_rng(seed)
    c = rng.uniform(-1, 1, (317, 3))
    q = rng.uniform(-1, 1, (569, 3))
    c[:5] = [[0, 0, 0], [0, 0, 0], [1, 1, 1], [1, 0.99, 1], [1, 0.99 + 1e-13, 1]]
    q[:3] = [[0, 0, 0], [1, 0.995, 1], [1, 0.995 - 1e-14, 1]]
    expected = ((q[:, None] - c) ** 2).sum(axis=2)
    ids = expected.argmin(axis=1)
    ordered = np.sort(expected, axis=1)
    ambiguous = ordered[:, 1] <= ordered[:, 0] * (1 + 1e-8) + 1e-290
    assert ambiguous[:3].all()
    for perm in (rng.permutation(len(c)), np.arange(len(c)), KDTree(c).indices):
        ds, ix = _native.nearest_rows(q, c, perm, 1)
        assert np.array_equal(ix[:, 0] < 0, ambiguous)
        assert np.array_equal(ix[~ambiguous, 0], ids[~ambiguous])
        assert ds[:, 0].tobytes() == np.sqrt(ordered[:, 0]).tobytes()


def tiny_angles(groups):
    # Distinct pairs, including rounded-zero chords and subnormal squares.
    # The second member of each pair straddles the absolute tie margin.
    close = [2.0**-1074, 2.0**-538, 2.0**-537, 2.0**-520, 2.0**-500]
    edge = np.sqrt(1e-290)
    far = [np.nextafter(edge, 0), edge, np.nextafter(edge, 1), 2 * edge]
    lon = np.empty(2 * groups)
    lon[::2] = np.resize(close, groups)
    lon[1::2] = np.resize(far, groups)
    lat = np.repeat(np.arange(groups) * (4 * edge), 2)
    return lon, lat


def test_rounded_subnormal_distances_and_ambiguity_across_boxes():
    lon, lat = tiny_angles(128)
    catalog = np.column_stack((np.ones_like(lon), lon, lat))
    query = catalog.copy()
    query[:, 1] = 0
    with np.errstate(under="ignore"):
        squared = ((query[:, None] - catalog) ** 2).sum(axis=2)
        order = np.argsort(squared, axis=1)
        first, second = np.take_along_axis(squared, order[:, :2], axis=1).T
        ambiguous = second <= first * (1 + 1e-8) + 1e-290
    assert ambiguous.any() and not ambiguous.all()
    assert np.any(first == 0) and np.any((first > 0) & (first < np.finfo(float).tiny))
    for perm in (np.arange(len(lat)), np.arange(len(lat))[::-1].copy(), KDTree(catalog).indices):
        dist, index = _native.nearest_rows(query, catalog, perm, 1)
        assert np.array_equal(index[:, 0], np.where(ambiguous, -1, order[:, 0]))
        assert dist[:, 0].tobytes() == np.sqrt(first).tobytes()


def test_subnormal_chords_through_public_match():
    def pair():
        lon, lat = tiny_angles(4096)
        return ac.SkyCoord(np.zeros_like(lon), lat, unit=u.rad), ac.SkyCoord(lon, lat, unit=u.rad)

    ref, test = pair(), pair()
    expected, warnings = evaluate(*ref, 1)
    with rt.accelerate_geometry(), rt.capture_dispatch() as calls:
        result, actual_warnings = evaluate(*test, 1)
    assert calls[EVENT] == calls[RECOVER] == 1
    assert actual_warnings == warnings
    compare(result, expected)
    for x, y in zip(test, ref, strict=True):
        caches(x, y)


def test_refusal_and_malformed_buffers():
    x = np.eye(3)
    for bad in ([-1, 0, 2], [0, 2, 3], [0, 0, 2]):
        assert _native.nearest_rows(x, x, np.array(bad, "i8"), 1) is None
    order = np.arange(3, dtype=np.int64)
    for bad in (np.nan, np.inf, 3.0):
        data = x.copy()
        data[0, 0] = bad
        assert _native.nearest_rows(data, x, order, 1) is None
        assert _native.nearest_rows(x, data, order, 1) is None
    for a, b, k, w in (
        (x.T, x, order, 1),
        (x, x.copy()[:, :2], order, 1),
        (x, x, order[:1], 1),
        (x, x, order, 9),
    ):
        with pytest.raises(ValueError, match="nearest coordinate"):
            _native.nearest_rows(a, b, k, w)


def test_failed_final_separation_no_install(monkeypatch):
    a, b = make(ac.SkyCoord, "icrs", 8371, 2), make(ac.SkyCoord, "icrs", 8203, 9)
    original = ac.SkyCoord.match_to_catalog_sky

    def fail(*args, **kwargs):
        raise ValueError("bad separation")

    monkeypatch.setattr(ac.ICRS, "separation", fail)
    with (
        pytest.raises(ValueError, match="bad separation"),
        rt.accelerate_geometry(),
        rt.capture_dispatch() as calls,
    ):
        a.match_to_catalog_sky(b)
    assert calls[EVENT] == 1
    assert ac.SkyCoord.match_to_catalog_sky is original
    assert "_kdtree_sky" not in b.cache
