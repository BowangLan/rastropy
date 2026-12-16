"""Differential and state-transition tests for high-level celestial mapping reuse."""

import warnings

import numpy as np
import pytest
from astropy.wcs import WCS, utils

import rastropy as r

N = 8192


def wcs(kind="TAN", frame="ICRS", scale=0.0008, center=123.0, convention="pc"):
    w = WCS(naxis=2)
    p = w.wcs
    p.ctype = [f"RA---{kind}", f"DEC--{kind}"]
    p.crpix = [64.4, 42.8]
    p.crval = [center, 32.0]
    p.radesys = frame
    if frame == "FK5":
        p.equinox = 2000
    if convention == "cd":
        p.cd = [[-scale, scale / 17], [0, scale]]
    else:
        p.cdelt = [-scale, scale]
        p.pc = [[1, 0.03], [0.01, 1]]
    p.set()
    return w


def axes(shape=(64, 128), seed=0):
    first, second = np.random.default_rng(seed).uniform(-5.3, 125, (2, *shape))
    first.flat[:3] = [0, -0.0, 0.1]
    return first, second


def views(out):
    def observe(z):
        return (type(z), z.shape, z.strides, z.flags.num, z.dtype.str, z.tobytes())

    a, b = out
    return (
        type(out),
        observe(a),
        observe(b),
        type(a.base),
        a.base is b.base,
        None if a.base is None else observe(a.base),
        np.shares_memory(a, b),
    )


def state(w):
    components = vars(w).get("_components_and_classes_cache")
    time = ()
    if components is not None and w.wcs.radesys == "FK5":
        t = components[1][1]["celestial"][2]["frame"].equinox
        time = tuple(vars(t).get("cache", {}).get("format", {}).items())
    return sorted(vars(w)), w.to_header_string(), time


def execute(args):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            result = views(utils.pixel_to_pixel(*args))
        except Exception as exc:
            result = (type(exc), str(exc))
        return result, [(w.category, str(w.message)) for w in seen]


@pytest.mark.parametrize("frame", ["FK5", "ICRS"])
@pytest.mark.parametrize("first,second", [("TAN", "SIN"), ("SIN", "TAN"), ("TAN", "TAN")])
@pytest.mark.parametrize("convention", ["pc", "cd"])
@pytest.mark.parametrize("shape", [(N,), (64, 128), (97, 103)])
def test_grid_views_aliasing_and_fresh_model(frame, first, second, convention, shape):
    def models():
        return (
            wcs(first, frame, center=359.99, convention=convention),
            wcs(second, frame, center=0.03, scale=0.001),
        )

    x, y = axes(shape)
    x.flags.writeable = False
    before = x.tobytes(), y.tobytes()
    a, b = models()
    expected = utils.pixel_to_pixel(a, b, x, y)
    observed = state(a), state(b)
    with r.capture_dispatch() as log, r.reuse_pixel_mappings() as scope:
        first_map = utils.pixel_to_pixel(*models(), x, y)
        assert views(first_map) == views(expected)
        first_map[0].base[:] = 0
        for _ in range(2):
            c, d = models()
            other = utils.pixel_to_pixel(c, d, x.copy(), y.copy())
            assert views(other) == views(expected)
            assert (state(c), state(d)) == observed
            assert not np.shares_memory(first_map[0], other[0])
            with pytest.raises(ValueError):
                other[0].flat[0] = 7
            other[1].base[:] = -1
        assert scope.hits == 2 and scope.stores == scope.misses == 1
        assert scope.retained_bytes == scope.peak_bytes > 32 * x.size
    assert scope.restored and scope.retained_bytes == 0
    assert (x.tobytes(), y.tobytes()) == before
    assert log == {("wcs.pixel_to_pixel", "rust", "repeated mapping"): 2}


@pytest.mark.parametrize("change", ["x", "y", "zero", "a", "b", "shape", "rotation", "order"])
def test_exact_invalidation(change):
    a, b = wcs(), wcs("SIN")
    x, y = axes()
    with r.reuse_pixel_mappings() as scope:
        utils.pixel_to_pixel(a, b, x, y)
        if change in ("x", "y"):
            v = x if change == "x" else y
            v[-1, -1] = np.nextafter(v[-1, -1], np.inf)
        elif change == "zero":
            x[0, 0] = -0.0
        elif change in ("a", "b"):
            v = (a if change == "a" else b).wcs.crval
            v[0] = np.nextafter(v[0], np.inf)
        elif change == "rotation":
            a.wcs.pc[0, 1] += 0.03
        elif change == "shape":
            x, y = x.reshape(128, 64), y.reshape(128, 64)
        else:
            a, b = b, a
        with r.use_backend("astropy"):
            expected = execute((a, b, x, y))
        for _ in range(2):
            assert execute((a, b, x, y)) == expected
        assert scope.misses == 2 and scope.stores == 2 and scope.hits == 1


@pytest.mark.parametrize(
    "reason",
    [
        "small",
        "dtype",
        "reversal",
        "nonfinite",
        "shape",
        "metadata",
        "bound",
        "old_epoch",
        "frame",
        "singular",
        "projection",
        "axes",
        "subclass",
        "object",
        "policy",
        "broadcast",
        "complex",
        "methods",
        "partial",
        "bad_call",
        "wcs_subclass",
    ],
)
def test_unsupported_and_exceptions(reason):
    def make():
        a, b = wcs(), wcs("SIN")
        x, y = axes()
        if reason == "small":
            x, y = x.ravel()[:-1], y.ravel()[:-1]
        if reason == "dtype":
            x = x.astype("f4")
        if reason == "reversal":
            x = x[::-1]
        if reason == "nonfinite":
            y[11, 5] = np.nan
        if reason == "shape":
            y = y[:19]
        if reason == "metadata":
            x = x.view(np.dtype("f8", metadata={"q": 1}))
        if reason == "bound":
            b.pixel_bounds = [(0, 110), (0, 110)]
        if reason == "old_epoch":
            a, b = wcs(frame="FK5"), wcs(frame="FK5")
            a.wcs.equinox = 1990.0
        if reason == "frame":
            b = wcs(frame="FK5")
        if reason == "singular":
            a.wcs.pc = np.zeros((2, 2))
        if reason == "projection":
            a = wcs("CAR")
        if reason == "axes":
            b = WCS(naxis=3)
        if reason == "subclass":
            x = np.ma.masked_array(x, mask=x < 0)
        if reason == "object":
            x = x.astype("O")
        if reason == "broadcast":
            x = np.broadcast_to(x[:1], y.shape)
        if reason == "complex":
            x = x.astype(complex)
        if reason == "methods":
            b.world_to_pixel = b.world_to_pixel
        if reason == "partial":
            b.wcs.crval = [290.0, -32.0]
            b.wcs.set()
        if reason == "bad_call":
            return (a, b, x)
        if reason == "wcs_subclass":

            class Custom(WCS):
                pass

            a = Custom(a.to_header())
        return a, b, x, y

    with np.errstate(invalid="ignore" if reason == "policy" else "warn"):
        expected = execute(make())
        with r.reuse_pixel_mappings() as scope:
            args = make()
            assert execute(args) == expected
            assert execute(make()) == expected
            assert scope.hits == 0 and scope.stores == 0
    assert scope.restored


def test_model_drift_and_warmed_state(monkeypatch):
    a, b = wcs(), wcs("SIN")
    x, y = axes()
    with r.reuse_pixel_mappings() as scope:
        expected = execute((a, b, x, y))
        with monkeypatch.context() as patch:
            orig = WCS.world_to_pixel
            calls = []

            def custom(self, *args):
                calls.append(self)
                return orig(self, *args)

            patch.setattr(WCS, "world_to_pixel", custom)
            assert execute((a, b, x, y)) == expected
            assert calls == [b]
        assert scope.hits == 0 and scope.fallbacks == 1
        assert execute((a, b, x, y)) == expected
        assert scope.hits == 1
        b.pixel_bounds = [(1, 2), (3, 4)]
        assert execute((a, b, x, y)) != expected
        b.pixel_bounds = None
        assert execute((a, b, x, y)) == expected
        assert scope.hits == 2


@pytest.mark.parametrize("frame", ["ICRS", "FK5"])
@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("representation", ["cartesian", "cylindrical", "unitspherical", None])
def test_cached_frame_representation_change(frame, side, representation):
    args = wcs(frame=frame), wcs("SIN", frame), *axes()
    target = args[side].world_axis_object_classes["celestial"][2]["frame"]
    original = target.get_representation_cls(None).copy()
    with r.reuse_pixel_mappings() as scope:
        baseline = execute(args)
        assert execute(args) == baseline
        assert scope.hits == scope.stores == 1
        if representation is None:
            target.set_representation_cls(s=None)
        else:
            target.representation_type = representation
        with r.use_backend("astropy"):
            expected = execute(args)
        if side == 0 and representation in ("cartesian", "cylindrical"):
            assert expected[0][0] in (ValueError, TypeError)
        assert execute(args) == expected
        assert scope.fallbacks == scope.hits == scope.stores == 1
        target.set_representation_cls(**original)
        assert execute(args) == baseline
        assert scope.hits == 2 and scope.stores == 1


def test_eviction_and_disabled_budget():
    a, b = wcs(), wcs("SIN")
    x, y = axes()
    with r.reuse_pixel_mappings(max_entries=2) as scope:
        for k in (0, 1, 0, 2, 0, 1):
            utils.pixel_to_pixel(a, b, x + k, y)
        assert (scope.stores, scope.misses, scope.hits, scope.evictions) == (4, 4, 2, 2)
        single = scope.peak_bytes // 2
    for budget in (0, single - 1, single):
        with r.reuse_pixel_mappings(max_bytes=budget) as scope:
            for _ in range(2):
                utils.pixel_to_pixel(a, b, x, y)
            assert scope.hits == scope.stores == int(budget == single)
            assert scope.peak_bytes <= budget
        assert scope.restored and scope.retained_bytes == 0


def test_lifecycle_and_binding_conflicts(monkeypatch):
    a, b = wcs(), wcs("SIN")
    x, y = axes()
    from concurrent.futures import ThreadPoolExecutor
    from contextvars import Context, copy_context

    func = utils.pixel_to_pixel
    expected = views(func(a, b, x, y))
    with r.reuse_pixel_mappings() as scope:
        wrapped = utils.pixel_to_pixel
        for method in (func, wrapped):
            assert views(method(a, b, x, y)) == expected
        assert views(Context().run(wrapped, a, b, x, y)) == expected
        with monkeypatch.context() as patch:
            patch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            assert views(wrapped(a, b, x, y)) == expected
        with r.use_backend("astropy"):
            assert views(wrapped(a, b, x, y)) == expected
        with ThreadPoolExecutor(1) as pool:
            assert views(pool.submit(copy_context().run, wrapped, a, b, x, y).result()) == expected
            with pytest.raises(RuntimeError, match="main-thread"):
                pool.submit(r.reuse_pixel_mappings().__enter__).result()
        with pytest.raises(RuntimeError, match="active"):
            with r.reuse_pixel_mappings():
                pass
        assert scope.hits == 0 and scope.stores == 1
        ctx = copy_context()
    assert scope.restored and utils.pixel_to_pixel is func
    assert views(ctx.run(wrapped, a, b, x, y)) == expected
    assert scope.hits == scope.retained_bytes == 0
    with pytest.raises(RuntimeError, match="used"):
        with scope:
            pass
    with pytest.raises(KeyError):
        with r.reuse_pixel_mappings() as interrupted:
            utils.pixel_to_pixel(a, b, x, y)
            raise KeyError
    assert interrupted.restored and interrupted.retained_bytes == 0
    try:
        with pytest.raises(RuntimeError, match="replacement"):
            with r.reuse_pixel_mappings() as broken:
                utils.pixel_to_pixel = changed = object()
        assert not broken.restored and utils.pixel_to_pixel is changed
    finally:
        utils.pixel_to_pixel = func


@pytest.mark.parametrize(
    "kw",
    [
        dict(max_bytes=-1),
        dict(max_bytes=2**30 + 1),
        dict(max_bytes=True),
        dict(max_entries=257),
        dict(max_entries=0),
        dict(reproject=1),
    ],
)
def test_bad_limits(kw):
    with pytest.raises((TypeError, ValueError)):
        r.reuse_pixel_mappings(**kw)


def test_native_columns_and_matrix_namespace():
    from rastropy import _native

    cache = _native.WcsGridCache(1024, 2)
    x = np.zeros(5)
    y = np.arange(5, dtype=float)
    matrix = np.stack([x, y], axis=1)
    assert cache.store_columns(b"k", x, y, matrix)
    assert cache.lookup(b"k", False, np.concatenate([x, y]).reshape(5, 2))[1] is None
    assert cache.lookup_columns(b"k", x[:4], y) == (False, None)
    assert cache.lookup_columns(b"k", x, np.full(5, np.inf)) == (False, None)
    assert not cache.store_columns(b"k", x, y, matrix[:-1])
    with pytest.raises(ValueError, match="contiguous"):
        cache.lookup_columns(b"k", x[::-1], y)
    x[0] = -0.0
    assert cache.lookup_columns(b"k", x, y) == (True, None)
    x[0] = 0.0
    a = cache.lookup_columns(b"k", x, y)[1]
    a[:] = np.nan
    assert cache.lookup_columns(b"k", x, y)[1].tobytes() == matrix.tobytes()


@pytest.mark.parametrize("frame", ["FK5", "ICRS"])
def test_reproject_roundtrip_and_interpolation(frame):
    rp = pytest.importorskip("reproject")
    if rp.__version__ != "0.21.0":
        pytest.skip("Reproject 0.21.0 required")
    from reproject import _wcs_utils as helpers
    from reproject.interpolation import _core

    a, b = wcs(frame=frame), wcs("SIN", frame, scale=0.0007)
    image = np.random.default_rng(42).normal(size=(140, 160))
    shape = (98, 122)
    y, x = np.indices(shape, dtype=float)
    first = helpers.pixel_to_pixel_with_roundtrip
    direct = utils.pixel_to_pixel
    expected = views(first(a, b, x.ravel(), y.ravel()))
    reference = [rp.reproject_interp((image + k, b), a, shape_out=shape) for k in range(3)]
    with r.reuse_pixel_mappings(reproject=True) as scope, r.capture_dispatch() as audit:
        assert helpers.pixel_to_pixel_with_roundtrip is not first
        assert views(helpers.pixel_to_pixel_with_roundtrip(a, b, x.ravel(), y.ravel())) == expected
        assert views(utils.pixel_to_pixel(a, b, x.ravel(), y.ravel())) == expected
        assert scope.stores == 2 and scope.hits == 0
        for k, old in enumerate(reference):
            current = rp.reproject_interp((image + k, b.deepcopy()), a.deepcopy(), shape_out=shape)
            for value, check in zip(current, old, strict=True):
                assert value.dtype == check.dtype and value.strides == check.strides
                assert value.tobytes() == check.tobytes()
        assert scope.hits == 3
        assert audit == {("reproject.pixel_to_pixel_with_roundtrip", "rust", "repeated mapping"): 3}
    assert _core.pixel_to_pixel_with_roundtrip is helpers.pixel_to_pixel_with_roundtrip is first
    assert _core.pixel_to_pixel is helpers.pixel_to_pixel is utils.pixel_to_pixel is direct
    assert scope.restored and scope.retained_bytes == 0
