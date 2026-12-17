"""Compare Photutils 3.1.1 outcomes, mutation, dispatch, warnings and exceptional exits."""

import inspect
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext

import numpy as np
import pytest

import rastropy as rt

phot = pytest.importorskip("photutils")
from astropy import nddata as nd  # noqa: E402
from photutils import centroids as pc  # noqa: E402
from photutils.centroids import core  # noqa: E402
from photutils.utils import CutoutImage, _overlap  # noqa: E402

from rastropy.nddata import _centroid, utils  # noqa: E402

pytestmark = pytest.mark.skipif(
    not (utils._SUPPORTED and _centroid._SUPPORTED and rt._native.short_stack_fp_supported()),
    reason="pinned runtime",
)
original = pc.centroid_sources
geom = nd.overlap_slices


def bindings():
    return (
        nd.overlap_slices,
        nd.utils.overlap_slices,
        _overlap._astropy_overlap_slices,
        pc.centroid_sources,
        core.centroid_sources,
    )


def snap(v):
    return (
        type(v),
        v.shape,
        v.dtype.str,
        v.flags.num,
        v.strides,
        np.asarray(v).tobytes(),
        getattr(v, "unit", None),
        np.ma.getmaskarray(v).tobytes(),
    )


def invoke(active, *args, **kw):
    before = bindings()
    arrays = [a for a in (*args, *kw.values()) if isinstance(a, np.ndarray)]
    prior = list(map(snap, arrays))
    with (
        warnings.catch_warnings(record=True) as seen,
        rt.capture_dispatch() as calls,
        rt.accelerate_cutouts(photutils=True) if active else nullcontext(),
    ):
        warnings.simplefilter("always")
        try:
            x, y = pc.centroid_sources(*args, **kw)
        except Exception as exc:
            result = (type(exc), exc.args, type(exc.__cause__))
        else:
            assert x.base is y.base and x.base.flags.owndata
            assert not np.shares_memory(x, y)
            assert not any(np.shares_memory(x.base, a) for a in arrays)
            result = (snap(x), snap(y), snap(x.base))
            if x.size:
                x[0] = 9.4
                assert x.base[0, 0] == 9.4
    assert before == bindings() and prior == list(map(snap, arrays))
    return (result, [(w.category, str(w.message)) for w in seen]), calls


def compare(*args, proposed=True, **kw):
    expected, none = invoke(False, *args, **kw)
    actual, trace = invoke(True, *args, **kw)
    assert not none and actual == expected
    assert trace["photutils.centroid_sources", "rust", "center of mass"] == int(proposed)
    return actual


@pytest.mark.parametrize("box", [1, 3, 5, 7, 9, 11, 13, (3, 17), (17, 9), 31, 63])
@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("masked", [True, False])
def test_flux_order_and_boundary(box, dtype, masked):
    rng = np.random.default_rng(806)
    a = rng.normal(size=(74, 79)).astype(dtype)
    a[30:32, 36:38] = -0.0
    x = np.array(
        [0, 0.5, 1.75, 4.5, 36, 36, 77.25, 78, np.nextafter(13.5, 0.0), np.nextafter(13.5, 20.0)]
    )
    y = np.array([0, 73, 3, 0, 30, 30, 16.5, 73, 13.5, 13.5])
    m = None
    if masked:
        m = rng.random(a.shape) < 0.19
        for u, v in zip(x, y):
            m[int(np.ceil(v - 0.5)), int(np.ceil(u - 0.5))] = False
        a[m] = np.nan
    for arr in (a, x, y, m):
        if arr is not None:
            arr.flags.writeable = False
    compare(a, x, y, box_size=box, mask=m, centroid_func=pc.centroid_com)


@pytest.mark.parametrize("size", [(3, 4), (4, 3), (5, 5), (8, 16), (64, 64)])
def test_nonsquare_even_footprints_and_overlapping_views(size):
    rng = np.random.default_rng(2)
    a = rng.normal(size=(72, 78))
    f = rng.random(size) > 0.25
    f[size[0] // 2, size[1] // 2] = True
    x = np.array([0, 10, 20, 25, 77], dtype=np.int64)
    y = np.array([0, 11, 15, 22, 71], dtype=np.int32)
    compare(data=a, xpos=x, ypos=y, footprint=f, box_size=None, error=None)


@pytest.mark.parametrize("v", [0.0, -0.0, 1e-40, 1e-30, np.nextafter(1e-30, 0.0), -1e-30, 1e100])
def test_mass_threshold(v):
    a = np.zeros((10, 10))
    a[4, 4] = v
    x = np.array([4.0, 6.0, 4.0])
    compare(a, x, x, box_size=7)


@pytest.mark.parametrize(
    "case",
    [
        "bad_width",
        "negative",
        "wrong_shape",
        "off_image",
        "unequal",
        "late_mask",
        "nan",
        "inf",
        "empty",
        "failure_after_warning",
        "unrecognized",
        "positional_warning",
        "unsupported",
        "zero_footprint",
        "extreme",
        "tiny",
        "strided",
        "foreign",
        "wrong_mask",
        "quantity",
        "custom",
        "readonly_masked",
    ],
)
def test_delegation(case):
    a = np.arange(100.0, dtype=float).reshape(10, 10)
    x, y = np.array([1.0, 4.0, 7.0]), np.array([1.0, 4.0, 7.0])
    opts = {"box_size": 3}
    if case == "bad_width":
        opts["box_size"] = 4
    if case == "negative":
        opts["box_size"] = -1
    if case == "wrong_shape":
        x = x.reshape(1, 3)
    if case == "off_image":
        x[-1] = np.nextafter(9.0, 10.0)
    if case == "unequal":
        y = y[:-1]
    if case in ("late_mask", "failure_after_warning"):
        opts["mask"] = a > 55.0
        if case == "failure_after_warning":
            a[1, 1] = np.nan
    if case == "nan":
        a[7, 7] = np.nan
    if case == "inf":
        a[7, 7] = -np.inf
    if case == "empty":
        x, y = x[:0], y[:0]
    if case == "unrecognized":
        opts["unknown"] = 5
    if case == "positional_warning":
        compare(a, x, y, 3, proposed=False)
        return
    if case == "unsupported":
        opts["box_size"] = 65
    if case == "zero_footprint":
        opts["footprint"] = np.zeros((3, 3), bool)
    if case == "extreme":
        a[7, 7] = 1e308
    if case == "tiny":
        a[7, 7] = np.nextafter(0.0, 1.0)
    if case == "strided":
        a = a.T
    if case == "foreign":
        a = a.astype(">f8")
    if case == "wrong_mask":
        opts["mask"] = np.ones((2, 2), bool)
    if case == "quantity":
        from astropy import units as u

        a = a * u.adu
    if case == "custom":
        opts["centroid_func"] = lambda data, mask: (1.0, 2.0)
    if case == "readonly_masked":
        a = np.ma.masked_less(a, 1.0)
        a.flags.writeable = False
    compare(a, x, y, proposed=False, **opts)


@pytest.mark.parametrize(
    "x,y",
    [
        ([25.0], [26.0]),
        (25, 23),
        (np.array(5), np.array(0.0)),
        ((3, 4.0, np.int32(2)), [7, 9.0, np.float64(0.0)]),
        (np.arange(20)[::-2], np.arange(20.0)[1::2]),
    ],
)
def test_scalar_sequence_and_strided_centers(x, y):
    data = np.random.default_rng(41).normal(size=(50, 47))
    compare(data, x, y, box_size=21, mask=np.zeros_like(data, dtype=bool))


def test_scope_and_preimported_alias(monkeypatch):
    a = np.ones((16, 16))
    q = np.array([3.0, 8.0])
    before = bindings()

    def check(f):
        with rt.capture_dispatch() as calls:
            f(a, q, q)
        return sum(
            n
            for (key, route, _), n in calls.items()
            if key == "photutils.centroid_sources" and route == "rust"
        )

    with pytest.raises(ZeroDivisionError), rt.accelerate_cutouts(photutils=True):
        alias = pc.centroid_sources
        assert inspect.signature(alias) == inspect.signature(original)
        assert alias is core.centroid_sources
        assert check(alias) == 1 and check(original) == 0
        with rt.accelerate_cutouts(photutils=True):
            assert pc.centroid_sources is alias
        with rt.use_backend("astropy"):
            assert check(alias) == 0
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(check, alias).result() == 0
        with np.errstate(invalid="raise"):
            assert check(alias) == 0
        with monkeypatch.context() as m:
            m.setattr(core, "as_pair", lambda *args, **opts: np.array([3, 3]))
            assert check(alias) == 0
        raise ZeroDivisionError
    assert before == bindings()
    assert check(alias) == 0


def test_unchecked_photutils_version(monkeypatch):
    monkeypatch.setattr(phot, "__version__", "3.0.0")
    with rt.accelerate_cutouts(photutils=True):
        assert pc.centroid_sources is original
        assert nd.utils.overlap_slices is not geom
    assert nd.utils.overlap_slices is geom


def test_cutoutimage():
    a = np.arange(100.0).reshape(10, 10)
    with rt.capture_dispatch() as calls, rt.accelerate_cutouts(photutils=True):
        obj = CutoutImage(a, (0.5, 0.5), (5, 5), mode="partial")
    ref = CutoutImage(a, (0.5, 0.5), (5, 5), mode="partial")
    assert snap(obj.data) == snap(ref.data)
    assert obj.slices_original == ref.slices_original
    assert sum(calls.values()) == 2
