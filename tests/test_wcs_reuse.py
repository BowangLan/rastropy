"""Compare original WCS calls before, inside and after grid reuse."""

import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context
from pathlib import Path

import astropy
import numpy as np
import pytest
from astropy.io import fits
from astropy.wcs import WCS, FITSFixedWarning, Sip

import rastropy as r
from rastropy import _native

native = pytest.mark.skipif(
    sys.platform != "linux" or astropy.__version__ != "7.2.4" or np.__version__ != "2.5.5",
    reason="locked WCS reuse profile",
)


def model(projection="TAN", matrix="pc", *, preserve=False, center=(359.999, -16.25)):
    w = WCS(naxis=2, preserve_units=preserve)
    p = w.wcs
    p.ctype = ["RA---" + projection, "DEC--" + projection]
    p.crval = center
    p.crpix = [53.0, 49.0]
    if matrix == "cd":
        p.cd = [[-0.003, 0.0001], [0.0002, 0.003]]
    else:
        p.cdelt = [-0.003, 0.003]
        if matrix == "pc":
            p.pc = [[1.0, 0.02], [0.01, 1.0]]
        elif matrix == "crota":
            p.crota = [0.0, -1.375]
    p.set()
    return w


def grid(n=8192):
    y, x = np.divmod(np.arange(n), 128)
    return np.column_stack((x, y)).astype(float)


def state(a):
    if isinstance(a, (tuple, list)):
        return type(a), [state(v) for v in a]
    return (
        type(a),
        a.shape,
        a.dtype.str,
        a.strides,
        a.flags.writeable,
        a.flags.owndata,
        None if a.base is None else (type(a.base), a.base.shape, a.base.strides),
        a.tobytes(),
    )


def observed(fn, *args, **kwargs):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            result = state(fn(*args, **kwargs))
        except Exception as e:
            result = ("error", type(e), e.args)
    return result, [(w.category, str(w.message)) for w in seen]


@native
@pytest.mark.parametrize("projection", ["SIN", "TAN"])
@pytest.mark.parametrize("matrix", ["pc", "cd", "crota", "diagonal"])
@pytest.mark.parametrize("origin", [0, 1])
@pytest.mark.parametrize("inverse", [False, True])
@pytest.mark.parametrize("n", [8191, 8192, 8193])
def test_grid_boundaries_and_ownership(projection, matrix, origin, inverse, n):
    w = model(projection, matrix)
    x = grid(n)
    method = w.all_pix2world
    if inverse:
        x = method(x, origin)
        method = w.all_world2pix
    before = state(x)
    expected = state(method(x, origin))
    header = w.to_header_string()
    with r.capture_dispatch() as calls, r.reuse_wcs_transforms() as s:
        first = method(x, origin)
        assert state(first) == expected
        first.fill(42.0)
        second = method(x, origin)
        assert state(second) == expected
        assert not np.shares_memory(first, second)
        second.fill(np.nan)
        other = model(projection, matrix)
        fn = other.all_world2pix if inverse else other.all_pix2world
        assert state(fn(x.copy(), origin)) == expected
        assert s.retained_bytes == s.peak_bytes
    assert state(x) == before and w.to_header_string() == header
    hit = n >= 8192
    assert (s.stores, s.misses, s.hits) == ((1, 1, 2) if hit else (0, 0, 0))
    assert sum(calls.values()) == s.hits
    if hit:
        label = "wcs.all_world2pix" if inverse else "wcs.all_pix2world"
        assert calls == {(label, "rust", "repeated grid"): 2}
    assert s.restored and s.retained_bytes == 0
    assert state(method(x, origin)) == expected


@native
@pytest.mark.parametrize("origin", [0, 1])
@pytest.mark.parametrize("value", [-0.0, 0.1, 1e-30, np.finfo(float).smallest_subnormal])
def test_reference_mutates_input_on_nonreversible_origin_offset(origin, value):
    w = model()
    x = grid()
    x[-1, 1] = value
    changed = x.copy()
    expected = state(w.all_pix2world(changed, origin))
    assert (state(x) != state(changed)) == (origin == 0)
    with r.reuse_wcs_transforms() as s:
        for _ in range(2):
            inputs = x.copy()
            assert state(w.all_pix2world(inputs, origin)) == expected
            assert state(inputs) == state(changed)
    assert s.stores == s.hits == origin


@native
@pytest.mark.parametrize("inverse", [False, True])
@pytest.mark.parametrize(
    "field", ["crval", "crpix", "cdelt", "pc", "cd", "crota", "projection", "coordinate"]
)
def test_in_place_changes_between_calls(field, inverse):
    matrix = field if field in ("cd", "crota") else "pc"
    ref, candidate = (model(matrix=matrix) for _ in range(2))
    x = grid()
    if inverse:
        x = ref.all_pix2world(x, 0)
    name = "all_world2pix" if inverse else "all_pix2world"
    first = state(getattr(ref, name)(x, 1))
    with r.reuse_wcs_transforms() as s:
        fn = getattr(candidate, name)
        assert state(fn(x, 1)) == state(fn(x, 1)) == first
        assert s.hits == 1
        if field == "coordinate":
            x[-1, -1] = np.nextafter(x[-1, -1], np.inf)
        for w in (ref, candidate):
            if field == "projection":
                w.wcs.ctype = ["RA---SIN", "DEC--SIN"]
            elif field == "crpix":
                # Decimal FITS serialization can conceal this edit.
                w.wcs.crpix[0] = np.nextafter(w.wcs.crpix[0], 0)
            elif field != "coordinate":
                getattr(w.wcs, field).flat[-1] += 0.0003
        actual = state(fn(x, 1))
        assert s.hits == 1 and s.stores == 2
        assert state(fn(x, 1)) == actual and s.hits == 2
    assert state(getattr(ref, name)(x, 1)) == actual
    assert candidate.to_header_string() == ref.to_header_string()


@native
@pytest.mark.parametrize("ordered", [False, True])
def test_broadcast_shape_units_and_strides(ordered):
    w = model("SIN")
    x = np.arange(144, dtype=float)[None, :]
    y = np.arange(128, dtype=float)[:, None]

    def compute():
        world = w.all_pix2world(x, y, 0, ra_dec_order=ordered)
        back = w.all_world2pix(*world, 0, ra_dec_order=ordered)
        sky = w.pixel_to_world(x, y)
        return state([world, back, sky.ra.value, sky.dec.value, w.world_to_pixel(sky)])

    expected = compute()
    with r.reuse_wcs_transforms() as s:
        assert compute() == expected
        count = s.hits
        assert compute() == expected
        assert s.hits >= count + 2


@native
def test_nonfinite_result_never_reused():
    w = model("SIN")
    x = grid()
    x[0] = 1e5
    expected = w.all_pix2world(x, 1)
    assert np.isnan(expected[0]).all()
    with r.reuse_wcs_transforms() as s:
        for _ in range(2):
            assert state(w.all_pix2world(x, 1)) == state(expected)
    assert s.misses == 2 and not s.stores and not s.hits


@native
@pytest.mark.parametrize("project", ["TAN", "SIN"])
def test_different_central_positions_and_directions(project):
    # Four separate models share one cache. Each output is compared to a
    # pre-scope calculation without numerical tolerance.
    cases = []
    for ra, dec in ((0.0, 0.0), (180.0, -80.0), (120.0, 89.0), (359.99, 72.5)):
        w = model(project, center=(ra, dec))
        x = grid()
        y = w.all_pix2world(x, 0)
        cases += [
            (w.all_pix2world, x, state(y)),
            (w.all_world2pix, y, state(w.all_world2pix(y, 0))),
        ]
    with r.reuse_wcs_transforms() as s:
        for fn, x, expected in cases + cases[::-1]:
            assert state(fn(x, 0)) == expected
    assert s.stores == s.hits == len(cases)


@native
@pytest.mark.parametrize(
    "kind",
    [
        "DSS",
        "pv",
        "sip",
        "preserve",
        "bounds",
        "car",
        "subclass",
        "shadow",
        "metadata",
        "nonfinite",
        "f32",
        "strided",
        "swapped",
        "origin",
        "shape",
        "invalid",
        "inverse_options",
    ],
)
def test_delegation_state_warnings_and_errors(kind):
    w, x = model(preserve=kind == "preserve"), grid()
    origin = 0
    kw = {}
    method = "all_pix2world"
    if kind == "DSS":
        cards = (Path(__file__).parent / "data/dss-plate-wcs.cards").read_text()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FITSFixedWarning)
            w = WCS(fits.Header.fromstring(cards, sep=""))
        assert not w.has_distortion
    elif kind == "pv":
        w = model("SIN")
        w.wcs.set_pv([(2, 1, 0.1)])
    elif kind == "sip":
        a = np.zeros((3, 3))
        a[2, 0] = 1e-5
        w.sip = Sip(a, a, None, None, w.wcs.crpix)
    elif kind == "bounds":
        w.wcs.bounds_check(False, False)
    elif kind == "car":
        w = model("CAR")
    elif kind == "subclass":

        class Child(WCS):
            pass

        w = Child(w.to_header())
    elif kind == "shadow":
        method = "all_world2pix"
        w.wcs_world2pix = lambda x, origin: x * 2
    elif kind == "metadata":
        x = x.view(np.dtype(float, metadata={"unit": "pixel"}))
    elif kind == "nonfinite":
        x[112, 0] = np.nan
    elif kind == "f32":
        x = x.astype("f4")
    elif kind == "strided":
        x = x[::-1]
    elif kind == "swapped":
        x = x.astype(">f8")
    elif kind == "origin":
        origin = 2
    elif kind == "shape":
        x = x.reshape(-1, 4)
    elif kind == "invalid":
        w.wcs.cdelt = [0.0, 0.0]
    elif kind == "inverse_options":
        method = "all_world2pix"
        x = w.all_pix2world(x, 0)
        kw = dict(maxiter=3, quiet=True)
    fn = getattr(w, method)
    expected = observed(fn, x, origin, **kw)
    with r.reuse_wcs_transforms() as s:
        assert observed(fn, x, origin, **kw) == expected
        assert observed(fn, x, origin, **kw) == expected
    assert s.hits == s.stores == 0 and s.restored


@native
def test_limits_context_ownership_and_binding_drift(monkeypatch):
    w, x = model(), grid()
    method = w.all_pix2world
    original = WCS._all_world2pix
    assert "_all_pix2world" not in vars(WCS)
    expected = state(method(x, 1))
    with r.reuse_wcs_transforms(max_bytes=x.nbytes * 2) as s:
        assert state(method(x, 1)) == expected
        assert not s.retained_bytes and not s.stores
    with pytest.raises(ValueError, match="abort"), r.reuse_wcs_transforms(max_entries=1) as s:
        assert state(method(x, 1)) == expected
        with pytest.raises(RuntimeError), r.reuse_wcs_transforms():
            pass
        with r.use_backend("astropy"):
            assert state(method(x, 1)) == expected
        with np.errstate(invalid="raise"):
            assert state(method(x, 1)) == expected
        assert state(Context().run(method, x, 1)) == expected
        with ThreadPoolExecutor(1) as pool:
            assert state(pool.submit(copy_context().run, method, x, 1).result()) == expected
            with pytest.raises(RuntimeError):
                pool.submit(r.reuse_wcs_transforms().__enter__).result()
        with monkeypatch.context() as mp:
            mp.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            assert state(method(x, 1)) == expected
        assert s.hits == 0 and s.stores == 1
        assert state(method(x, 1)) == expected and s.hits == 1
        method(x, 0)
        assert state(method(x, 1)) == expected
        assert s.evictions == 2 and s.stores == 3
        raise ValueError("abort")
    assert s.restored and s.retained_bytes == 0 and not s.active
    assert "_all_pix2world" not in vars(WCS)
    assert vars(WCS)["_all_world2pix"] is original
    with pytest.raises(RuntimeError), s:
        pass
    with monkeypatch.context() as mp:
        mp.setattr(WCS, "_all_world2pix", original)

        def foreign(*a, **kw):
            return original(*a, **kw)

        with pytest.raises(RuntimeError, match="replaced"), r.reuse_wcs_transforms() as s:
            WCS._all_world2pix = foreign
            assert state(method(x, 1)) == expected
        assert not s.restored and vars(WCS)["_all_world2pix"] is foreign
    assert "_all_pix2world" not in vars(WCS)


@pytest.mark.parametrize("b,n", [(-1, 1), (2**30 + 1, 1), (True, 1), (0, 0), (1024, 257)])
def test_limits(b, n):
    with pytest.raises(ValueError):
        r.reuse_wcs_transforms(max_bytes=b, max_entries=n)


def test_rust_storage_validation_and_signed_zeros():
    c = _native.WcsGridCache(4096, 4)
    x = np.zeros((32, 2))
    v = np.ones_like(x)
    assert c.store(b"k", False, x, v)
    assert not c.store(b"k", False, x, v)
    assert not c.store(b"k", False, x, v[:2])
    x[0, 0] = -0.0
    assert c.lookup(b"k", False, x) == (True, None)
    assert c.lookup(b"k", True, x) == (False, None)
    x[0, 0] = 0
    v[0, 0] = np.nan
    assert not c.store(b"other", False, x, v)
    assert np.all(c.lookup(b"k", False, x)[1] == 1)
    for bad in [x[::-1], np.ones((32, 3)), x[:0]]:
        with pytest.raises(ValueError):
            c.lookup(b"k", False, bad)
    c.clear()
    assert c.stats() == (0, 0, 0)
