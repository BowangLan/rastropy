"""Differential coverage of public radius queries and their cache transitions."""

import inspect
import itertools
import pickle
import warnings

import astropy.coordinates as a
import astropy.units as u
import numpy as np
import pytest
from scipy.spatial import KDTree

import rastropy as r
import rastropy.coordinates as b
from rastropy import _native


def exact(x, y):
    assert type(x) is type(y)
    if isinstance(x, tuple):
        for lval, rval in zip(x, y, strict=True):
            exact(lval, rval)
    elif isinstance(x, np.ndarray):
        assert getattr(x, "unit", None) == getattr(y, "unit", None)
        assert (x.dtype, x.shape, x.strides, x.flags.num, type(x.base)) == (
            y.dtype,
            y.shape,
            y.strides,
            y.flags.num,
            type(y.base),
        )
        assert np.asarray(x).tobytes() == np.asarray(y).tobytes()
    else:
        assert x == y


def catalog(cls, n=137, frame="icrs", unit=None, seed=117):
    rng = np.random.default_rng(seed)
    # Neighbours span RA wrap and the poles. Duplicate rows are intentional.
    offsets = rng.normal(0, 0.012, (2, n))
    offsets[:, :6] = np.array([[0, 0, 0, 0, 180, 180], [0, 0, 0, 0, 90, -90]])
    kw = {} if unit is None else {"distance": rng.uniform(1499, 1501, n) * u.pc.to(unit) * unit}
    return cls(offsets[0] * u.deg, offsets[1] * u.deg, frame=frame, **kw)


def arrays(coords):
    data = coords.frame.data
    return tuple(np.asarray(getattr(data, k)).tobytes() for k in data.components)


def test_every_four_row_catalog_of_quarter_turns():
    """All 4**4 labelled catalogues, including duplicates and empty query rows."""
    groups = np.arange(32) % 4
    queries = a.SkyCoord(groups * 90.0, np.zeros(32), unit="deg")
    for labels in itertools.product(range(4), repeat=4):
        targets = a.SkyCoord(np.asarray(labels) * 90.0, np.zeros(4), unit="deg")
        # One leaf for four catalogue entries. Only equal group IDs can
        # match because the largest aperture is less than a degree.
        expected_i, expected_j = np.nonzero(groups[:, None] == labels)
        for radius in (1.0 * u.arcsec, np.arange(1.0, 33.0) * u.arcsec):
            with r.capture_dispatch() as log:
                result = b.search_around_sky(queries, targets, radius)
            assert log == {("coordinates.search_around_sky", "rust", "sparse radius pairs"): 1}
            assert np.array_equal(result[0], expected_i)
            assert np.array_equal(result[1], expected_j)
            assert len(result[0]) == 32
            assert not np.any(result[2].value) and not np.any(result[3].value)
            exact(result, a.search_around_sky(queries, targets, radius))


def caches(actual, expected):
    assert list(actual.cache) == list(expected.cache)
    for k, x in actual.cache.items():
        y = expected.cache[k]
        if isinstance(y, KDTree):
            assert type(x) is type(y)
            assert (x.n, x.m, x.leafsize, x.size) == (y.n, y.m, y.leafsize, y.size)
            for value in ("data", "indices", "mins", "maxes"):
                exact(getattr(x, value), getattr(y, value))
        else:
            assert list(x) == list(y)
            for name in x:
                assert type(x[name]) is type(y[name])
                for field in y[name].components:
                    exact(getattr(x[name], field), getattr(y[name], field))


@pytest.mark.parametrize("kind", ["sky", "3d"])
@pytest.mark.parametrize("frame", ["icrs", "galactic"])
@pytest.mark.parametrize("store", [True, False, "my_tree", "method"])
@pytest.mark.parametrize("variable", [False, True])
def test_cached_search_pair_order_and_public_types(kind, frame, store, variable):
    def create(cls):
        return catalog(cls, frame=frame, unit=u.pc), catalog(
            cls, n=89, frame=frame, unit=u.kpc, seed=43
        )

    ref, fast = create(a.SkyCoord), create(b.SkyCoord)
    old = [arrays(c) for c in fast]
    limit = (np.linspace(0.25, 1.0, 137) if variable else 0.7) * (
        30 * u.arcsec if kind == "sky" else 0.4 * u.pc
    )
    old_radius = np.asarray(limit).tobytes()
    name = "search_around_" + kind

    def call(package, coords):
        if store == "method":
            return getattr(coords[1], name)(coords[0], limit)
        return getattr(package, name)(*coords, limit, storekdtree=store)

    saved = {}
    for step in range(2):
        expected = call(a, ref)
        with r.capture_dispatch() as log:
            actual = call(b, fast)
        assert (
            sum(
                count
                for (op, backend, _), count in log.items()
                if op == "coordinates." + name and backend == "rust"
            )
            == 1
        )
        exact(actual, expected)
        assert type(actual) is a.matching.CoordinateSearchResult
        assert np.all(actual[0][1:] >= actual[0][:-1])
        assert len(actual[0]) > 0
        for x, y in zip(fast, ref, strict=True):
            caches(x, y)
        if step and saved:
            for key, value in saved.items():
                # Sky store=True reads True and writes "kdtree", so
                # Astropy replaces its previous tree on each call.
                assert (fast[1].cache[key] is value) == (store is not True or kind != "sky")
        saved = {key: v for key, v in fast[1].cache.items() if type(v) is KDTree}
        assert [arrays(c) for c in fast] == old
        assert old_radius == np.asarray(limit).tobytes()
        actual[0][:] = -1
        actual[1][:] = -2
        actual[2].value[:] = 0
        assert np.all(expected[0] >= 0) and np.all(expected[1] >= 0)


@pytest.mark.parametrize("unit", [u.rad, u.deg, u.arcmin, u.arcsec, u.mas])
@pytest.mark.parametrize("radii_kind", ["quantity", "angle"])
def test_radius_dtype_stride_and_no_distance(unit, radii_kind):
    x = catalog(a.SkyCoord)
    y = catalog(a.SkyCoord, 89, seed=120)
    lim = (np.linspace(0.001, 0.03, 274) * u.deg).to(unit)
    if radii_kind == "angle":
        lim = a.Angle(lim)
    lim = lim[::-2]
    lim.flags.writeable = False
    expected = a.search_around_sky(x, y, lim)
    with r.capture_dispatch() as log:
        actual = b.matching.search_around_sky(x, y, lim)
    assert any(k[1] == "rust" for k in log)
    exact(actual, expected)
    assert actual[3].unit == u.one and not lim.flags.writeable


@pytest.mark.parametrize("physical", [False, True])
def test_exact_boundaries_and_both_neighbors(physical):
    n = 96
    first = np.zeros(n)
    if physical:
        x = a.SkyCoord(first * u.deg, first * u.deg, distance=np.full(n, 1000.0) * u.pc)
        y = a.SkyCoord(
            [0.0, 0.0, 0.0] * u.deg, [0.0, 0.0, 0.0] * u.deg, distance=[1000, 1001, 1002] * u.pc
        )
        base = 1.0
        unit = u.pc
        name = "search_around_3d"
    else:
        x = a.SkyCoord(first * u.deg, first * u.deg)
        y = a.SkyCoord([0.0, 1.0, 2.0] * u.arcsec, [0.0, 0.0, 0.0] * u.deg)
        base = 1.0
        unit = u.arcsec
        name = "search_around_sky"
    limits = (
        np.resize([0.0, base, np.nextafter(base, 0), np.nextafter(base, np.inf), 0.5, 3.0], n)
        * unit
    )
    expected = getattr(a, name)(x, y, limits)
    with r.capture_dispatch() as log:
        actual = getattr(b, name)(x, y, limits)
    assert log == {("coordinates." + name, "rust", "boundary repair"): 1}
    exact(actual, expected)
    with r.capture_dispatch() as log:
        actual = getattr(b, name)(x, y, base * unit)
    assert log == {("coordinates." + name, "astropy", "reference radius search"): 1}
    exact(actual, getattr(a, name)(x, y, base * unit))


@pytest.mark.parametrize(
    "case",
    [
        "nan",
        "masked",
        "scalar",
        "empty",
        "short",
        "matrix",
        "bad-unit",
        "missing",
        "negative",
        "too-wide",
        "bad-key",
        "bad-cache",
        "different",
        "mixed-distance",
    ],
)
def test_outside_domain_follows_reference_and_preserves_errors(case):
    def run(package):
        x = catalog(package.SkyCoord)
        y = catalog(package.SkyCoord, 33, seed=88)
        limit = np.full(137, 12.0) * u.arcsec
        key = "saved"
        if case == "nan":
            y.data.lon[7] = np.nan * u.deg
        elif case == "masked":
            from astropy.utils.masked import Masked

            limit = Masked(limit, mask=np.arange(137) == 20)
        elif case == "scalar":
            x = x[3]
        elif case == "empty":
            x = x[:0]
            limit = limit[:0]
        elif case == "short":
            limit = limit[:-1]
        elif case == "matrix":
            x = x.reshape(137, 1)
        elif case == "bad-unit":
            limit = limit.value * u.s
        elif case == "missing":
            limit = None
        elif case == "negative":
            limit[8] = -1 * u.arcsec
        elif case == "too-wide":
            limit = 3 * u.deg
        elif case == "bad-key":
            key = 10
        elif case == "bad-cache":
            y.cache[key] = "corrupt"
        elif case == "different":
            y = y.galactic
        elif case == "mixed-distance":
            x = catalog(package.SkyCoord, unit=u.pc)
        with warnings.catch_warnings(record=True) as seen, r.capture_dispatch() as log:
            warnings.simplefilter("always")
            try:
                result = package.search_around_sky(x, y, limit, key)
            except Exception as exc:
                result = (type(exc), exc.args)
        return result, [(w.category, str(w.message)) for w in seen], list(y.cache), log

    ref = run(a)
    fast = run(b)
    exact(fast[0], ref[0])
    assert ref[1:3] == fast[1:3]
    if case != "mixed-distance":
        assert fast[3][("coordinates.search_around_sky", "astropy", "reference radius search")] == 1


@pytest.mark.parametrize("kind", ["sky", "3d"])
def test_public_signatures_deep_imports_disable_empty_results(kind, monkeypatch):
    name = "search_around_" + kind
    public = getattr(b, name)
    assert public is getattr(b.matching, name)
    assert public is not getattr(a, name)
    assert inspect.signature(public) == inspect.signature(getattr(a, name))
    assert pickle.loads(pickle.dumps(public)) is public
    x = catalog(a.SkyCoord, unit=u.pc)
    y = a.SkyCoord([90.0] * u.deg, [1.0] * u.deg, distance=[1500.0] * u.pc)
    lim = np.ones(x.size) * (1 * u.arcsec if kind == "sky" else 1 * u.pc)
    expected = getattr(a, name)(x, y, lim)
    assert not len(expected[0])
    with r.capture_dispatch() as log:
        exact(public(x, y, lim), expected)
        with r.use_backend("astropy"):
            exact(public(x, y, lim), expected)
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        exact(public(x, y, lim), expected)
    assert log[("coordinates." + name, "rust", "sparse radius pairs")] == 1
    assert log[("coordinates." + name, "astropy", "reference radius search")] == 2


def test_native_declines_broken_shapes_and_extreme_inputs():
    good = np.zeros(96)
    ids = np.arange(32, dtype=np.int64)
    rads = np.full(32, 0.001)
    assert _native.sparse_radius_pairs(good, good, rads, ids, True) is not None
    for bad in [good[:0], good[:-1], np.full(96, np.inf), np.full(96, np.nan), np.full(96, 1e90)]:
        assert _native.sparse_radius_pairs(bad, good, rads, ids, True) is None
    for radii in [rads[:-1], rads * 100, -rads, rads * np.inf, rads * np.nan]:
        assert _native.sparse_radius_pairs(good, good, radii, ids, True) is None
    for pos in range(4):
        args = [good, good, rads, ids]
        data = args[pos]
        broken = np.ndarray(
            data.shape, dtype=data.dtype, buffer=bytearray(1 + data.nbytes), offset=1
        )
        args[pos] = broken
        with pytest.raises(ValueError, match="aligned"):
            _native.sparse_radius_pairs(*args, True)
