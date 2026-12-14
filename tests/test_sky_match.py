"""Reference comparisons for repeated nearest-neighbor sky matching."""

import gc
import inspect
import itertools
import warnings
import weakref

import astropy.coordinates as a
import astropy.units as u
import numpy as np
import pytest
from test_sky_search import arrays, caches, catalog, exact

import rastropy as r
import rastropy.coordinates as b
from rastropy.coordinates import matching

OP = "coordinates.match_coordinates_sky"


def evaluate(fn):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            out = fn()
        except Exception as exc:
            out = (type(exc), exc.args)
        return out, [(x.category, str(x.message)) for x in seen]


def check(ref, candidate, backend):
    expected, warnings1 = evaluate(ref)
    with r.capture_dispatch() as events:
        actual, warnings2 = evaluate(candidate)
    assert warnings1 == warnings2
    exact(actual, expected)
    if backend is not None:
        assert [(x, n) for (op, x, _), n in events.items() if op == OP] == [(backend, 1)]
    return actual


def immutable(cls, n=2048, owner=bytes):
    def angle(kind, vals):
        raw = owner(vals.tobytes())
        return kind(np.frombuffer(raw, dtype=float), unit=u.deg, copy=False)

    x = np.arange(n, dtype=float)
    frame = a.ICRS(angle(a.Longitude, x % 360), angle(a.Latitude, x % 180 - 90), copy=False)
    return cls(frame, copy=False)


def test_signatures_and_mixed_imports():
    assert matching.match_coordinates_sky is b.match_coordinates_sky
    assert inspect.signature(b.match_coordinates_sky) == inspect.signature(a.match_coordinates_sky)
    assert inspect.signature(b.SkyCoord.match_to_catalog_sky) == inspect.signature(
        a.SkyCoord.match_to_catalog_sky
    )
    for x, y in itertools.product([a.SkyCoord, b.SkyCoord], repeat=2):
        q, c = catalog(x), catalog(y, 2048)
        check(lambda: a.match_coordinates_sky(q, c), lambda: b.match_coordinates_sky(q, c), "rust")


@pytest.mark.parametrize("n", [None, 0, 1, 32, 257, 2048])
@pytest.mark.parametrize("k", [1, 2, 8])
@pytest.mark.parametrize("frame", ["icrs", "galactic"])
@pytest.mark.parametrize("route", ["method", "custom"])
def test_public_transitions(n, k, frame, route):
    def create(cls):
        c = catalog(cls, n=2048, frame=frame)
        q = c[0] if n is None else c if n == len(c) else c[:n].copy()
        return q, c

    key = "_kdtree_sky" if route == "method" else "our_tree"

    def call(package, q, c):
        if route == "method":
            return q.match_to_catalog_sky(c, nthneighbor=k)
        return package.match_coordinates_sky(q, c, k, key)

    ref, fast = create(a.SkyCoord), create(b.SkyCoord)
    before = [arrays(x) for x in fast]
    for turn, backend in enumerate(["astropy", "rust", "rust", "astropy"]):
        if turn == 3:
            for _, c in (ref, fast):
                del c.cache[key]
        result = check(lambda: call(a, *ref), lambda: call(b, *fast), backend)
        assert type(result) is a.matching.CoordinateMatchResult
        if turn == 0:
            tree = fast[1].cache[key]
        assert (fast[1].cache[key] is tree) == (turn < 3)
        assert [arrays(x) for x in fast] == before
        for actual, expected in zip(fast, ref, strict=True):
            caches(actual, expected)


@pytest.mark.parametrize("q_unit", [u.deg, u.rad, u.hourangle, u.mas])
@pytest.mark.parametrize("c_unit", [u.rad, u.deg, u.arcmin, u.arcsec])
def test_independent_units_ties_and_boundary_points(q_unit, c_unit):
    lon = np.array([-0.0, 0.0, 1e-15, 360.0 - 1e-12, 180.0, 270.0, 1.0, 359.0])
    lat = np.array([0.0, -0.0, 90.0, -90.0, 1e-14, -1e-14, -12.0, 12.0])

    def make(unit, n):
        return a.SkyCoord((np.tile(lon, n) * u.deg).to(unit), (np.tile(lat, n) * u.deg).to(unit))

    c, q = make(c_unit, 256), make(q_unit, 3)
    for k in [1, 2, 8]:
        check(
            lambda: a.match_coordinates_sky(q, c, k),
            lambda: b.match_coordinates_sky(q, c, k),
            "rust",
        )


@pytest.mark.parametrize("k", [0, -1, 1.5, True, 9, [1, 2], 2049, np.int64(2)])
def test_other_rank_or_failure(k):
    q, c = catalog(a.SkyCoord, n=6), catalog(a.SkyCoord, 2048)
    a.match_coordinates_sky(q, c)
    check(
        lambda: a.match_coordinates_sky(q, c, k),
        lambda: b.match_coordinates_sky(q, c, k),
        "astropy",
    )


@pytest.mark.parametrize("which", ["query", "catalog"])
@pytest.mark.parametrize(
    "value", [np.inf, -np.inf, np.nan, np.uint64(0x7FF0000000000001).view(np.float64), 23.0]
)
def test_post_cache_edits_warnings_errors_and_stale_trees(which, value):
    def make(cls):
        c = catalog(cls, n=2048)
        q = c[0:6].copy()
        q.match_to_catalog_sky(c)
        (c if which == "catalog" else q).data.lon.value[-1] = value
        return q, c

    p, q = make(a.SkyCoord), make(b.SkyCoord)
    tree = q[1].cache["_kdtree_sky"]
    check(
        lambda: p[0].match_to_catalog_sky(p[1]),
        lambda: q[0].match_to_catalog_sky(q[1]),
        "astropy" if which == "catalog" and not np.isfinite(value) else "rust",
    )
    assert tree is q[1].cache["_kdtree_sky"]
    caches(q[1], p[1])


@pytest.mark.parametrize(
    "change",
    [
        "small",
        "distance",
        "different",
        "masked",
        "strided",
        "shape",
        "disabled",
        "bad_key",
        "cache",
        "patched",
        "policy",
        "float32",
        "empty",
        "scalar",
        "invalid",
        "no_store",
        "legacy",
    ],
)
def test_unsupported_calls_and_failures(change, monkeypatch):
    c = catalog(a.SkyCoord, n=2047 if change == "small" else 2048)
    q = c[:10]
    key = "kdtree_sky"
    a.match_coordinates_sky(q, c)
    if change == "distance":
        q = catalog(a.SkyCoord, unit=u.pc)
    if change == "different":
        q = q.galactic
    if change == "masked":
        q[0] = np.ma.masked
    if change == "strided":
        q = q[::2]
    if change == "shape":
        q = q.reshape((2, 5))
    if change == "disabled":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "true")
    if change == "bad_key":
        key = []
    if change == "cache":
        c.cache[key] = "not-a-tree"
    if change == "patched":
        monkeypatch.setattr(matching._native, "finite_sky_catalog", lambda *x: False)
    if change == "float32":
        q = a.SkyCoord(np.ones(10, dtype="f4") * u.deg, np.ones(10, dtype="f4") * u.deg)
    if change == "empty":
        c = c[:0]
    if change == "scalar":
        c = c[0]
    if change == "invalid":
        c = None
    if change == "no_store":
        key = False
    if change == "legacy":
        key = True
    with np.errstate(invalid="raise" if change == "policy" else "warn"):
        check(
            lambda: a.match_coordinates_sky(q, c, storekdtree=key),
            lambda: b.match_coordinates_sky(q, c, storekdtree=key),
            "astropy",
        )


def test_immutable_proof_depends_on_both_owners_and_tree_lifetime():
    c = immutable(b.SkyCoord)
    q = c[:33]

    def call():
        return q.match_to_catalog_sky(c)

    expected = call()
    check(lambda: expected, call, "rust")
    check(lambda: expected, call, "cache")
    tree = c.cache["_kdtree_sky"]
    ref = weakref.ref(tree)
    assert tree in matching._IMMUTABLE
    for field in ("_lat", "_lon"):
        replacement = immutable(a.SkyCoord)
        setattr(c.data, field, getattr(replacement.data, field))
        check(lambda: expected, call, "rust")
        check(lambda: expected, call, "cache")
    del c.cache["_kdtree_sky"], tree
    gc.collect()
    assert ref() is None


def test_read_only_view_does_not_certify_mutable_backing():
    c = immutable(a.SkyCoord, owner=bytearray)
    q = c[:2].copy()
    a.match_coordinates_sky(q, c)
    writable = c.data.lon.value
    c.data.lon.flags.writeable = False
    for v in (1.0, 2.0, np.inf):
        writable[-1] = v
        check(
            lambda: a.match_coordinates_sky(q, c),
            lambda: b.match_coordinates_sky(q, c),
            "rust" if np.isfinite(v) else "astropy",
        )


def test_rust_classifier_all_binary_exponents():
    x = (np.arange(2048, dtype=np.uint64) << 52).view(float)
    assert r._native.finite_sky_catalog(x[:-1], -x[:-1])
    assert not r._native.finite_sky_catalog(x, -x)
    assert not r._native.finite_sky_catalog(x[:5], x[:4])
    with pytest.raises(Exception):
        r._native.finite_sky_catalog(x[::2], x[::2])
