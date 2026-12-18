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


@pytest.mark.parametrize("frame", ["ICRS", "FK5"])
@pytest.mark.parametrize(
    "first,second", [("SIN", "TAN"), ("TAN", "SIN"), ("SIN", "SIN"), ("TAN", "TAN")]
)
@pytest.mark.parametrize("shape", [(65536,), (65537,), (219, 327)])
def test_project_before_reuse(frame, first, second, shape):
    def models():
        return wcs(first, frame, center=359.99, convention="cd"), wcs(second, frame, center=0.01)

    x, y = axes(shape)
    y.flags.writeable = False
    before = x.tobytes(), y.tobytes()
    a, b = models()
    expected = execute((a, b, x, y))
    states = state(a), state(b)
    with r.accelerate_pixel_mappings() as scope, r.capture_dispatch() as audit:
        c, d = models()
        out = utils.pixel_to_pixel(c, d, x, y)
        assert (views(out), []) == expected
        assert (state(c), state(d)) == states
        out[0].base[:] = 0
        assert execute((c, d, x, y)) == expected
        assert (scope.projected, scope.stores, scope.hits, scope.peak_bytes) == (2, 0, 0, 0)
        assert audit == {("wcs.pixel_to_pixel", "rust", "tiled mapping"): 2}
    assert (x.tobytes(), y.tobytes()) == before
    assert scope.restored


@pytest.mark.parametrize("count", [65535, 65536, 65537, 98303, 98304, 98305])
def test_grid_cache_dispatch_and_mutation(count):
    a, b = wcs(), wcs("SIN")
    x, y = axes((count,))
    expected = execute((a, b, x, y))
    with r.accelerate_pixel_mappings(max_bytes=16 * 2**20) as scope:
        out = utils.pixel_to_pixel(a, b, x, y)
        assert (views(out), []) == expected
        out[0].base.fill(42)
        assert execute((a, b, x, y)) == expected
        x[32768] += 1
        with r.use_backend("astropy"):
            changed = execute((a, b, x, y))
        assert execute((a, b, x, y)) == changed != expected
        b.wcs.crpix[1] += 0.25
        with r.use_backend("astropy"):
            shifted = execute((a, b, x, y))
        assert execute((a, b, x, y)) == shifted != changed
        assert scope.hits == 1 and scope.stores == scope.misses == 3
        assert scope.projected == 3 * int(count >= 65536)
    assert scope.restored and scope.retained_bytes == 0


@pytest.mark.parametrize(
    "case",
    [
        "nan_tail",
        "inf",
        "reject_second_block",
        "frame",
        "frame_edit",
        "bounds",
        "coord",
        "dtype",
        "strided",
        "policy",
        "late_hook",
        "singular",
        "metadata",
        "wrong_shape",
        "disabled",
        "control_mismatch",
        "invalid_rotation",
        "opposite",
        "tiny_budget",
    ],
)
def test_guarded_first_mapping(case, monkeypatch):
    from rastropy.wcs import _grid

    a, b = wcs("SIN", "FK5"), wcs("TAN", "FK5")
    x, y = axes((65537,))
    if case == "nan_tail":
        x[-1] = np.nan
    if case == "inf":
        y[185] = np.inf
    if case == "reject_second_block":
        y[48000] = 1e6
    if case == "frame":
        a = wcs()
    if case == "frame_edit":
        a.world_axis_object_classes["celestial"][2]["frame"].representation_type = "cartesian"
    if case == "bounds":
        b.pixel_bounds = [(0, 110), (0, 110)]
    if case == "coord":
        x[123] = -1.1e8
    if case == "dtype":
        x = x.astype("f4")
    if case == "strided":
        y = y[::-1]
    if case == "singular":
        b.wcs.pc = np.zeros((2, 2))
    if case == "metadata":
        y = y.view(np.dtype("f8", metadata={"a": None}))
    if case == "wrong_shape":
        y = y[1:]
    if case == "opposite":
        b.wcs.crval[0] += 180
    before = x.tobytes(), y.tobytes()
    args = a, b, x, y
    with np.errstate(invalid="ignore" if case == "policy" else "warn"):
        if case == "disabled":
            monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        if case == "late_hook":
            original = _grid.CartesianRepresentation.transform
            monkeypatch.setattr(
                _grid.CartesianRepresentation,
                "transform",
                lambda *args, **kw: original(*args, **kw),
            )
        expected = execute(args)
        if case == "control_mismatch":

            def bad(a, b):
                return np.eye(3)[::-1].ravel().tolist()

            monkeypatch.setattr(_grid, "_rotation", bad)
        if case == "invalid_rotation":
            monkeypatch.setattr(_grid, "_rotation", lambda *args: [0.0] * 9)
        with r.accelerate_pixel_mappings(max_bytes=1 if case == "tiny_budget" else 0) as scope:
            assert execute(args) == expected
            assert scope.projected == int(case == "tiny_budget")
            assert scope.hits == scope.stores == scope.peak_bytes == 0
    assert scope.restored and (x.tobytes(), y.tobytes()) == before


@pytest.mark.parametrize("shift", [0, 1, 2, 3])
def test_native_rotation_against_erfa(shift):
    import erfa
    from astropy import units as u
    from astropy.coordinates import FK5, Longitude

    from rastropy import _native

    rng = np.random.default_rng(8734 + shift)
    sky = rng.uniform([-360, -90], [720, 90], size=(65536, 2))
    sky[:8, 0] = [0, -180, 180, 360, -360, np.nextafter(0.0, -1.0), 1e-12, 359.999999999]
    sky[:8, 1] = [-90, 90, 0, -0.0, 89.95, 0, -60, 1e-14]
    saved = sky.tobytes()
    sky.flags.writeable = False
    lon = Longitude(sky[:, 0], unit=u.deg)
    icrs = _native.wcs_frame_rows(sky, None)
    assert icrs.tobytes() == np.column_stack((lon.value, sky[:, 1])).tobytes()
    cart = erfa.ufunc.s2c(lon.to_value(u.rad), sky[:, 1] * u.deg.to(u.rad))
    t = FK5().equinox
    matrix = FK5._precession_matrix(t, t)
    ra, dec = erfa.ufunc.c2s(erfa.ufunc.rxp(matrix, cart))
    expected = np.column_stack((Longitude(ra, unit=u.rad).to_value(u.deg), dec * u.rad.to(u.deg)))
    fk5 = _native.wcs_frame_rows(sky, matrix.ravel().tolist())
    assert fk5.tobytes() == expected.tobytes()
    detached = _native.wcs_frame_rows(sky, matrix.ravel().tolist(), detached=True)
    assert detached.tobytes() == expected.tobytes()
    assert detached.flags.writeable and not np.shares_memory(detached, sky)
    detached.fill(9.0)
    assert fk5.tobytes() == expected.tobytes()
    assert sky.tobytes() == saved


def test_longitude_signed_zero_cross_block():
    from astropy import units as u
    from astropy.coordinates import Longitude

    from rastropy import _native

    sky = np.ones((65536, 2))
    sky[2, 0] = -0.0
    sky[-1, 0] = -30.0
    local = Longitude(sky[:32768, 0], unit=u.deg)
    global_angles = Longitude(sky[:, 0], unit=u.deg)
    assert np.signbit(local.value[2]) and not np.signbit(global_angles.value[2])
    assert _native.wcs_frame_rows(sky[:32768], None) is None
    assert _native.wcs_frame_rows(sky, np.eye(3).ravel().tolist(), detached=True) is None
    for v in (np.nan, np.inf, -361, 720):
        sky[2, 0] = v
        assert _native.wcs_frame_rows(sky, None) is None


@pytest.mark.parametrize("shape", [(65537, 2), (0, 2), (2048, 1), (1, 3)])
def test_grid_native_limits(shape):
    from rastropy import _native

    with pytest.raises(ValueError):
        _native.wcs_frame_rows(np.zeros(shape), None)


@pytest.mark.parametrize("frame", ["ICRS", "FK5"])
def test_tiled_roundtrip_and_cache(frame):
    helpers = pytest.importorskip("reproject._wcs_utils")
    direct = utils.pixel_to_pixel
    check = helpers.pixel_to_pixel_with_roundtrip
    a, b = wcs("TAN", frame), wcs("SIN", frame)
    x, y = axes((257, 257))
    before = (x.tobytes(), y.tobytes())
    expected = views(check(a, b, x, y))
    with r.accelerate_pixel_mappings(reproject=True, max_bytes=16 * 2**20) as scope:
        for op in (utils.pixel_to_pixel, helpers.pixel_to_pixel_with_roundtrip):
            for _ in range(2):
                out = op(a, b, x, y)
                assert views(out) == expected
                out[0].base.fill(0.0)
        assert scope.projected == scope.hits == scope.stores == 2
    assert scope.restored and not scope.retained_bytes
    assert (x.tobytes(), y.tobytes()) == before
    assert utils.pixel_to_pixel is direct and helpers.pixel_to_pixel_with_roundtrip is check


def test_rotation_change_preempts_cached_output(monkeypatch):
    from astropy.coordinates import FK5

    args = wcs(frame="FK5"), wcs("SIN", "FK5"), *axes((65536,))
    with r.accelerate_pixel_mappings(max_bytes=4 * 2**20) as scope:
        baseline = execute(args)
        with monkeypatch.context() as patch:
            patch.setattr(FK5, "_precession_matrix", staticmethod(lambda a, b: np.eye(3)))
            with r.use_backend("astropy"):
                expected = execute(args)
            assert execute(args) == expected != baseline
            assert scope.fallbacks == 1 and scope.hits == 0
        assert execute(args) == baseline
        assert scope.hits == scope.stores == 1


@pytest.mark.parametrize("first,second", [(0, 0), (0, 1), (1, 0), (1, 1)])
@pytest.mark.parametrize("frame", ["ICRS", "FK5"])
def test_direct_import_without_patching(first, second, frame):
    import inspect
    import pickle

    from rastropy.wcs import WCS as Local
    from rastropy.wcs import utils as local_utils
    from rastropy.wcs.utils import pixel_to_pixel

    orig = utils.pixel_to_pixel
    assert pixel_to_pixel is local_utils.pixel_to_pixel and pixel_to_pixel is not orig
    assert pickle.loads(pickle.dumps(pixel_to_pixel)) is pixel_to_pixel
    assert inspect.signature(pixel_to_pixel) == inspect.signature(orig)
    assert local_utils.__all__ == utils.__all__
    for name in set(utils.__all__) - {"pixel_to_pixel"}:
        assert getattr(local_utils, name) is getattr(utils, name)
    types = (WCS, Local)
    ha = wcs("TAN", frame, center=359.97).to_header()
    hb = wcs("SIN", frame, center=0.01).to_header()
    x, y = axes((258, 259))
    expected = views(orig(WCS(ha), WCS(hb), x, y))
    a, b = types[first](ha), types[second](hb)
    with r.capture_dispatch() as audit:
        actual = pixel_to_pixel(a, b, x, y)
    assert views(actual) == expected
    assert audit["wcs.pixel_to_pixel", "rust", "tiled mapping"] == 1
    assert utils.pixel_to_pixel is orig
    with r.use_backend("astropy"), r.capture_dispatch() as audit:
        assert views(pixel_to_pixel(a, b, x, y)) == expected
    assert not any(key[1] == "rust" for key in audit)
    with r.accelerate_pixel_mappings() as scope:
        pixel_to_pixel(WCS(ha), WCS(hb), x, y)
        assert scope.projected == 1
    assert utils.pixel_to_pixel is orig


def test_direct_import_invalid_calls_and_hooks(monkeypatch):
    from rastropy.wcs.utils import pixel_to_pixel

    a, b = wcs(), wcs("SIN")
    x, y = axes((65536,))

    def error(fn, *args, **kwargs):
        with pytest.raises(Exception) as failure:
            fn(*args, **kwargs)
        return type(failure.value), str(failure.value)

    for args in [(), (a,), (a, b), (a, b, x), (a, b, x, y[:3])]:
        assert error(pixel_to_pixel, *args) == error(utils.pixel_to_pixel, *args)
    # For this two-axis WCS, Astropy ignores an extra pixel coordinate.
    assert views(pixel_to_pixel(a, b, x, y, y)) == views(utils.pixel_to_pixel(a, b, x, y, y))
    assert error(pixel_to_pixel, a, b, x, y, origin=1) == error(
        utils.pixel_to_pixel, a, b, x, y, origin=1
    )
    monkeypatch.setattr(utils, "pixel_to_pixel", lambda *args: args)
    assert pixel_to_pixel(a, b, x, y) == (a, b, x, y)


@pytest.mark.parametrize("workers", [0, 9, -1, 2.0, True, "2", np.int64(2)])
def test_mapping_worker_limits(workers):
    with pytest.raises(ValueError, match="workers"):
        r.accelerate_pixel_mappings(workers=workers)


def test_mapping_partitions(monkeypatch):
    from rastropy.wcs import _grid

    monkeypatch.setattr(_grid.os, "sched_getaffinity", lambda pid: set(range(16)), raising=False)
    size = 1 << 17
    assert [
        _grid.partitions(n) for n in (2 * size - 1, 2 * size, 3 * size, 4 * size, 8 * size)
    ] == [1, 2, 3, 4, 4]
    assert _grid.partitions(8 * size, 8) == 8
    assert _grid.partitions(16 * size, 1) == 1
    monkeypatch.setattr(_grid.os, "sched_getaffinity", lambda pid: {1, 4})
    assert _grid.partitions(8 * size, 5) == 2

    def denied(pid):
        raise OSError("unavailable")

    monkeypatch.setattr(_grid.os, "sched_getaffinity", denied)
    assert _grid.partitions(8 * size, 3) == 1


@pytest.fixture
def four_cpus(monkeypatch):
    from rastropy.wcs import _grid

    # Deterministic path coverage even on a one-CPU test runner.
    monkeypatch.setattr(_grid.os, "sched_getaffinity", lambda pid: {0, 1, 2, 3}, raising=False)
    return _grid


@pytest.mark.parametrize("frame", ["ICRS", "FK5"])
@pytest.mark.parametrize(
    "first,second", [("TAN", "TAN"), ("SIN", "TAN"), ("TAN", "SIN"), ("SIN", "SIN")]
)
@pytest.mark.parametrize("shape,count", [((512, 512), 2), ((393217,), 3)])
def test_parallel_grid_bytes_and_state(four_cpus, frame, first, second, shape, count):
    def pair():
        a, b = wcs(first, frame, convention="cd", center=359.97), wcs(second, frame, center=0.01)
        a.wcs.crpix[1] += 0.125
        b.wcs.pc[0, 1] += 0.02
        return a, b

    x, y = axes(shape)
    x.flags.writeable = False
    raw = (x.tobytes(), y.tobytes())
    a, b = pair()
    expected = execute((a, b, x, y))
    states = state(a), state(b)
    c, d = pair()
    with r.accelerate_pixel_mappings(workers=8) as run:
        assert execute((c, d, x, y)) == expected
        assert (state(c), state(d)) == states
        assert run.parallel == run.projected == 1
        assert run.max_partitions == count
        assert run.fallbacks == 0
    assert run.restored and (x.tobytes(), y.tobytes()) == raw


@pytest.mark.parametrize("count", range(4, 9))
def test_parallel_grid_requested_width_and_tail(count, monkeypatch):
    from rastropy.wcs import _grid

    # Exercise all supported widths even on a small runner. Only the
    # reported affinity changes. Every task performs a real transformation.
    monkeypatch.setattr(_grid.os, "sched_getaffinity", lambda pid: set(range(8)), raising=False)
    x, y = axes((count * 131072 + 1,), seed=count)

    def pair():
        return wcs("TAN", "FK5", convention="cd"), wcs("SIN", "FK5")

    a, b = pair()
    expected = execute((a, b, x, y))
    c, d = pair()
    with r.accelerate_pixel_mappings(workers=count) as scope:
        assert execute((c, d, x, y)) == expected
        assert (state(c), state(d)) == (state(a), state(b))
    assert scope.parallel == scope.projected == 1
    assert scope.max_partitions == count
    assert scope.restored and scope.fallbacks == scope.retained_bytes == 0


def test_parallel_mapping_independent_low_level_state(four_cpus, monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    grid = four_cpus
    a = wcs("SIN", "FK5")
    x, y = axes((513, 513))
    target = views(utils.pixel_to_pixel(a, a, x, y))
    called = []
    barrier = threading.Barrier(2, timeout=20)
    work = grid._tiles

    def run(*args):
        called.append((threading.current_thread(), args[0], args[1], args[4]))
        barrier.wait()
        return work(*args)

    def unsafe_copy(memo):
        raise AssertionError("copied Python attribute")

    # An arbitrary attribute should never be sent through deepcopy.
    a.private = type("Custom", (), {"__deepcopy__": staticmethod(unsafe_copy)})()
    monkeypatch.setattr(grid, "_tiles", run)
    with (
        r.capture_dispatch() as audit,
        r.accelerate_pixel_mappings(workers=2, max_bytes=1 << 25) as scope,
    ):
        answer = utils.pixel_to_pixel(a, a, x, y)
        assert views(answer) == target
        answer[0].base.fill(12.0)
        assert views(utils.pixel_to_pixel(a, a, x, y)) == target
        with ThreadPoolExecutor(1) as pool:
            assert views(pool.submit(utils.pixel_to_pixel, a, a, x, y).result()) == target
    assert scope.parallel == scope.hits == scope.stores == 1
    assert scope.restored and scope.retained_bytes == 0
    assert audit == {
        ("wcs.pixel_to_pixel", "rust", "tiled mapping"): 1,
        ("wcs.pixel_to_pixel", "rust", "repeated mapping"): 1,
    }
    assert len(called) == len({c[0] for c in called}) == 2
    assert all(not c[0].is_alive() for c in called)
    assert len({id(a.wcs)} | {id(w) for c in called for w in c[1:3]}) == 5
    assert not np.shares_memory(called[0][-1], called[1][-1])
    assert sum(c[-1].size for c in called) == 2 * x.size


@pytest.mark.parametrize("case", ["late", "overflow", "error", "copy", "refusal", "startup"])
def test_parallel_discard_and_delegate(four_cpus, case, monkeypatch):
    grid = four_cpus
    a, b = wcs("SIN", "FK5"), wcs("TAN", "FK5")
    x, y = axes((262145,))
    if case == "late":
        x[-1] = np.nan
    if case == "overflow":
        y[-1] = 1e12
    expected = execute((a, b, x, y))
    raw = x.tobytes(), y.tobytes()
    visited = []
    if case in ("error", "refusal"):
        first = float(x[0])
        normal = grid._tiles

        def fault(*args):
            visited.append(args[4].shape)
            if args[2][0] == first:
                args[4].fill(0.0)
                if case == "error":
                    raise RuntimeError("worker failure")
                return False
            return normal(*args)

        monkeypatch.setattr(grid, "_tiles", fault)
    elif case == "copy":
        monkeypatch.setattr(grid, "_copies", lambda *args: None)
    elif case == "startup":

        def failure(**kw):
            raise RuntimeError("worker creation failed")

        monkeypatch.setattr(grid, "ThreadPoolExecutor", failure)
    with r.accelerate_pixel_mappings() as scope:
        assert execute((a, b, x, y)) == expected
        assert scope.fallbacks == 1 and scope.parallel == scope.projected == 0
    assert (x.tobytes(), y.tobytes()) == raw
    if case in ("error", "refusal"):
        assert len(visited) == 2


def test_parallel_cache_after_task_failure(four_cpus, monkeypatch):
    grid = four_cpus
    a, b = wcs("TAN", "FK5"), wcs("SIN", "FK5")
    x, y = axes((524289,))
    expected = execute((a, b, x, y))
    with r.accelerate_pixel_mappings(max_bytes=1 << 26) as scope:
        with monkeypatch.context() as m:

            def reject(a, b, x, y, out, *args):
                out.fill(1.0)
                return False

            m.setattr(grid, "_tiles", reject)
            assert execute((a, b, x, y)) == expected
            assert scope.misses == scope.stores == 1 and scope.projected == 0
        assert execute((a, b, x, y)) == expected and scope.hits == 1
        b.wcs.crpix[0] += 0.25
        with r.use_backend("astropy"):
            moved = execute((a, b, x, y))
        assert execute((a, b, x, y)) == moved != expected
        assert scope.parallel == 1 and scope.max_partitions == 4
    assert scope.restored and not scope.retained_bytes


def test_direct_parallel_import_and_serial_override(four_cpus, monkeypatch):
    from rastropy.wcs import WCS as Local
    from rastropy.wcs.utils import pixel_to_pixel

    x, y = axes((262145,))
    a, b = wcs("TAN", "FK5"), wcs("SIN", "FK5")
    a = Local(a.to_header())
    with r.use_backend("astropy"):
        expected = views(utils.pixel_to_pixel(a, b, x, y))
    calls = []
    normal = four_cpus._parallel

    def observe(*args):
        calls.append(args[-1])
        return normal(*args)

    monkeypatch.setattr(four_cpus, "_parallel", observe)
    with r.capture_dispatch() as audit:
        assert views(pixel_to_pixel(a, b, x, y)) == expected
    # The 17-point high-level control deliberately uses the reference WCS.
    assert calls == [2] and audit == {
        ("wcs.pixel_to_pixel", "rust", "tiled mapping"): 1,
        ("wcs.WCS.all_pix2world", "astropy", "outside fast domain"): 1,
    }
    with r.accelerate_pixel_mappings(workers=1) as scope:
        utils.pixel_to_pixel(wcs(), wcs(), x, y)
        assert scope.parallel == 0 and scope.max_partitions == 1
    assert calls == [2]


@pytest.mark.parametrize("frame", ["ICRS", "FK5"])
def test_parallel_roundtrip_with_cache(four_cpus, frame):
    helpers = pytest.importorskip("reproject._wcs_utils")
    a, b = wcs("TAN", frame), wcs("SIN", frame)
    x, y = axes((262145,))
    original = helpers.pixel_to_pixel_with_roundtrip
    expected = views(original(a, b, x, y))
    with r.accelerate_pixel_mappings(reproject=True, max_bytes=1 << 25) as s:
        for _ in range(2):
            output = helpers.pixel_to_pixel_with_roundtrip(a, b, x, y)
            assert views(output) == expected
            output[0].base.fill(-1.0)
        assert s.parallel == s.projected == s.hits == s.stores == 1
    assert s.restored and s.retained_bytes == 0
    assert helpers.pixel_to_pixel_with_roundtrip is original


def _reprojection_state(result):
    return [
        (type(a), a.shape, a.dtype.str, a.strides, a.flags.num, a.base is None, a.tobytes())
        for a in (result if isinstance(result, tuple) else (result,))
    ]


@pytest.mark.parametrize("frame", ["ICRS", "FK5"])
@pytest.mark.parametrize("dtype", ["f4", ">f4", "f8", ">f8"])
@pytest.mark.parametrize("order", [0, 1])
@pytest.mark.parametrize("shape", [(64, 128), (263, 251)])
def test_fused_repeat_matches_fresh_and_mutated_detectors(frame, dtype, order, shape):
    rp = pytest.importorskip("reproject")
    from reproject.interpolation import _high_level as high

    original = high._reproject_full
    raw = np.random.default_rng(311).normal(size=(199, 170)).astype(dtype)
    raw[31:34, 80] = np.nan
    raw[9, 9] = -0.0

    def models():
        return wcs("SIN", frame, 0.0009), wcs("TAN", frame)

    def call(image, mode, footprint):
        detector, sky = models()
        initial = image.tobytes()
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            data = rp.reproject_interp(
                (image, detector), sky, shape_out=shape, order=mode, return_footprint=footprint
            )
        assert image.tobytes() == initial
        return data, (
            _reprojection_state(data),
            state(detector),
            state(sky),
            [(w.category, str(w.message)) for w in seen],
        )

    changed = raw.copy()
    changed[19:79, 20:80] = 11.0
    expected = [
        call(raw, 1 - order, True)[1],
        call(changed, order, True)[1],
        call(raw, order, False)[1],
    ]
    image = raw.copy()
    with r.accelerate_pixel_mappings(reproject=True, max_bytes=8 << 20) as ctx:
        assert high._reproject_full is not original
        a, one = call(image, 1 - order, True)
        assert one == expected[0]
        for plane in a:
            plane.fill(94.0)
        image[:] = changed
        b, two = call(image, order, True)
        assert two == expected[1]
        assert not np.shares_memory(b[0], b[1])
        for plane in b:
            plane.fill(-80.0)
        raw.flags.writeable = False
        assert call(raw, order, False)[1] == expected[2]
        assert (ctx.stores, ctx.hits, ctx.sampled, ctx.grid_samples) == (1, 2, 3, 2)
    assert ctx.restored and high._reproject_full is original and ctx.retained_bytes == 0


@pytest.mark.parametrize(
    "problem", ["one_bit", "negative_zero", "shape", "origin", "unchecked", "evicted"]
)
def test_similar_pixel_list_is_not_a_grid_hit(problem):
    rp = pytest.importorskip("reproject")
    from reproject import _wcs_utils as helpers

    a, b = wcs(), wcs("SIN")
    image = np.random.default_rng(311).normal(size=(128, 128))
    shape = (72, 128)
    y, x = (v.ravel().copy() for v in np.indices(shape, dtype=float))
    forward = {}
    if problem == "one_bit":
        x.view("u8")[-11] ^= 1
    elif problem == "negative_zero":
        y[15] = -0.0
    elif problem == "shape":
        shape = (128, 72)
    elif problem == "origin":
        y += 1
    elif problem == "unchecked":
        forward["roundtrip_coords"] = False

    def call():
        return _reprojection_state(rp.reproject_interp((image, b), a, shape_out=shape, **forward))

    expected = call()
    with r.accelerate_pixel_mappings(reproject=True, max_bytes=2**22, max_entries=1) as ctx:
        helpers.pixel_to_pixel_with_roundtrip(a, b, x, y)
        if problem == "evicted":
            helpers.pixel_to_pixel_with_roundtrip(a, b, x + 1, y)
        assert call() == expected
        assert ctx.hits == ctx.grid_samples == 0
        assert call() == expected and ctx.hits == 1
        assert ctx.grid_samples == int(problem != "unchecked")


@pytest.mark.parametrize(
    "case",
    [
        "infinity",
        "nan",
        "transposed",
        "workspace",
        "order",
        "readonly",
        "mutation",
        "alias",
        "mask",
        "patched",
        "thread",
        "disabled",
        "numpy",
    ],
)
def test_sampling_fallback_and_buffer_state(case, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import nullcontext

    rp = pytest.importorskip("reproject")
    from reproject.interpolation import _core, _high_level

    original = _high_level._reproject_full

    def trip(enabled):
        sky, detector = wcs(), wcs("SIN")
        image = np.random.default_rng(77).normal(size=(112, 128))
        shape = image.shape
        dest = np.full(shape, -1.0)
        coverage = np.zeros(shape)
        kw = dict(shape_out=shape, order=1)

        def op():
            return rp.reproject_interp((image, detector), sky, **kw)

        with (
            r.accelerate_pixel_mappings(reproject=True, max_bytes=2**22)
            if enabled
            else nullcontext()
        ) as scope:
            op()
            if case == "infinity":
                image[10, 10] = np.inf
            if case == "nan":
                image[1, 1], image[0, 1] = np.nan, -np.nan
            if case == "transposed":
                image = image.T
            if case == "workspace":
                kw["output_footprint"] = coverage
            if case == "order":
                kw["order"] = 3
            if case == "readonly":
                dest.flags.writeable = False
                kw["output_array"] = dest
            if case == "mutation":
                detector.wcs.crpix[0] += 1.75
            if case == "alias":
                kw["output_array"] = image
            if case == "mask":
                kw["output_array"] = np.ma.array(dest)
            with warnings.catch_warnings(record=True) as seen, monkeypatch.context() as mp:
                warnings.simplefilter("always")
                if case == "patched":
                    old = _core._validate_wcs
                    mp.setattr(_core, "_validate_wcs", lambda *a: old(*a))
                try:
                    if case == "thread":
                        with ThreadPoolExecutor(1) as pool:
                            result = pool.submit(op).result()
                    elif case == "disabled":
                        with r.use_backend("astropy"):
                            result = op()
                    elif case == "numpy":
                        with np.errstate(invalid="raise"):
                            result = op()
                    else:
                        result = op()
                except Exception as exc:
                    outcome = type(exc), str(exc)
                else:
                    outcome = (
                        _reprojection_state(result),
                        result[0] is image,
                        result[1] is coverage,
                    )
                if enabled:
                    assert scope.grid_samples == 0
        assert _high_level._reproject_full is original
        return (
            outcome,
            [(v.category, str(v.message)) for v in seen],
            image.tobytes(),
            dest.tobytes(),
            coverage.tobytes(),
        )

    assert trip(False) == trip(True)


@pytest.mark.parametrize("footprint", [True, False])
@pytest.mark.parametrize("order", ["nearest-neighbor", "bilinear"])
@pytest.mark.parametrize("invalid", ["dtype", "shape", "return_type"])
def test_grid_output_view_after_dispatch_error(order, footprint, invalid):
    """A rejected call must preserve both caller storage and the next valid mapping."""
    from contextlib import nullcontext

    rp = pytest.importorskip("reproject")

    def run(enabled):
        sky, detector = wcs(), wcs("SIN")
        image = np.random.default_rng(311).normal(size=(80, 140))
        data_before = image.tobytes()
        shape = (64, 128)
        # Successful writes must be confined to a non-owning contiguous destination.
        base = np.full(64 * 128 + 16, -77.0)
        target = base[8:-8].reshape(shape)
        bad = {"dtype": np.zeros(shape, "f4"), "shape": target[:-1]}.get(invalid, target)
        kwargs = {"return_type": "invalid"} if invalid == "return_type" else {}
        before = base.tobytes(), bad.tobytes()
        with (
            warnings.catch_warnings(record=True) as seen,
            r.accelerate_pixel_mappings(reproject=True, max_bytes=2**22, workers=1)
            if enabled
            else nullcontext() as scope,
        ):
            warnings.simplefilter("always")
            rp.reproject_interp((image, detector), sky, shape_out=shape)
            with pytest.raises(ValueError) as exc:
                rp.reproject_interp(
                    (image, detector), sky, shape_out=shape, output_array=bad, **kwargs
                )
            assert (base.tobytes(), bad.tobytes()) == before
            if enabled:
                assert scope.stores == 1 and scope.hits == scope.grid_samples == 0
            result = rp.reproject_interp(
                (image, detector),
                sky,
                shape_out=shape,
                order=order,
                output_array=target,
                return_footprint=footprint,
            )
            assert (result[0] if footprint else result) is target
            assert (base[:8] == -77).all() and (base[-8:] == -77).all()
            assert image.tobytes() == data_before
            if enabled:
                assert scope.stores == scope.hits == scope.grid_samples == 1
        if enabled:
            assert scope.restored and scope.retained_bytes == 0
        return (
            type(exc.value),
            exc.value.args,
            _reprojection_state(result),
            base.tobytes(),
            [(w.category, str(w.message)) for w in seen],
            state(sky),
            state(detector),
        )

    expected = run(False)
    assert run(True) == expected
