"""Run with the locked CCDProc consumer, independently of the core installation."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context

import numpy as np
import pytest
from astropy.nddata import CCDData, StdDevUncertainty
from astropy.stats import SigmaClip, SigmaClippedStats

import rastropy as r

cp = pytest.importorskip("ccdproc")
pytestmark = pytest.mark.skipif(
    cp.__version__ != "2.5.1" or cp.combiner.HAS_BOTTLENECK,
    reason="requires the CCDProc NumPy profile",
)


def frames(n, mask, shape=(41, 39)):
    rng = np.random.default_rng(220 + n)
    values = rng.normal(8, 3, (n, *shape))
    values[0, 4, 1] = 3300.0
    values[:, :, 0] = -0.0
    flags = np.zeros_like(values, dtype=bool)
    if mask in ("some", "all", "nan", "noncanonical"):
        flags[1:] = rng.uniform(size=values[1:].shape) < 0.35
    if mask == "all":
        flags[:, 0, 0] = True
    if mask == "nan":
        values[-1, 0, 1] = np.nan
    if mask == "noncanonical":
        flags.view("u1")[1, 1, 1] = 255
    return [
        CCDData(
            a,
            unit="electron / s",
            mask=m if mask != "none" else None,
            uncertainty=StdDevUncertainty(np.ones_like(a)),
            meta={"exposure": i},
        )
        for i, (a, m) in enumerate(zip(values, flags, strict=True))
    ]


def array(a):
    if a is None:
        return None
    return (type(a), a.shape, a.dtype, a.strides, a.flags.num, type(a.base), a.tobytes())


def image(a):
    err = a.uncertainty
    return (
        type(a),
        a.unit,
        type(a.meta),
        dict(a.meta),
        array(a.data),
        array(a.mask),
        type(err),
        err.unit if err is not None else None,
        array(err.array) if err is not None else None,
        err.parent_nddata is a if err is not None else None,
        None if a.wcs is None else (type(a.wcs), a.wcs.to_header().tostring()),
    )


def state(obj):
    x = obj.data_arr
    return (
        array(x),
        array(x._mask),
        x._sharedmask,
        x._hardmask,
        x._fill_value,
        tuple(image(a) for a in obj.ccd_list),
        obj.dtype,
        obj.unit,
    )


def invoke(fn, promote=False):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("error" if promote else "always")
        try:
            result = fn()
        except Exception as exc:
            outcome = (type(exc), str(exc))
        else:
            outcome = image(result)
        return outcome, [(e.category, str(e.message)) for e in seen]


@pytest.mark.parametrize("mode", ["average", "sum"])
@pytest.mark.parametrize("n", [3, 4, 6, 7, 16, 32, 64])
@pytest.mark.parametrize("mask", ["none", "some", "nan", "noncanonical"])
def test_unweighted_original(mode, n, mask):
    source = frames(n, mask)
    a = cp.Combiner(source)
    b = cp.Combiner(source)
    name = mode + "_combine"
    stock = getattr(a, name)()
    with r.capture_dispatch() as calls, r.accelerate_ccdproc() as scope:
        actual = getattr(b, name)()
        assert scope.combinations == 1
        assert image(actual) == image(stock)
        assert state(a) == state(b)
        assert not np.shares_memory(actual.data, b.data_arr.data)
        assert not np.shares_memory(actual.mask, b.data_arr.mask)
        assert actual.meta["NCOMBINE"] == n
        actual.mask[0, 0] = True
        actual.uncertainty.array[:] = np.nan
        actual.data[0, 0] = 9000
        assert state(a) == state(b)
        a.data_arr.mask[0, 2, 1] = b.data_arr.mask[0, 2, 1] = False
        a.data_arr.data[0, 2, 1] = b.data_arr.data[0, 2, 1] = 99.0
        new = getattr(b, name)()
    assert image(new) == image(getattr(a, name)())
    assert not np.shares_memory(actual.data, new.data)
    assert scope.combinations == 2 and scope.restored
    assert calls == {("ccdproc.Combiner." + name, "rust", "exposure reduction"): 2}


@pytest.mark.parametrize("mode", ["average", "sum"])
@pytest.mark.parametrize(
    "case",
    [
        "weights",
        "scale",
        "scale_to",
        "callback",
        "float32",
        "all",
        "tiny",
        "inf",
        "bad_kw",
        "readonly",
        "shape",
        "units",
        "outside",
        "dtype",
        "disabled",
    ],
)
@pytest.mark.parametrize("promote", [False, True])
def test_declines_or_preserves_failures(mode, case, promote, monkeypatch):
    source = frames(6, "all" if case == "all" else "some")
    if case == "units":
        source[0].unit = "adu"
    if case == "shape":
        source[0] = source[0][:3]
    if case == "disabled":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")

    def fn():
        obj = cp.Combiner(source, dtype={"float32": np.float32, "dtype": ">f8"}.get(case))
        options = {}
        if case == "weights":
            obj.weights = np.arange(6.0) + 1
        if case == "scale":
            obj.scaling = np.arange(6.0) + 1
        if case == "scale_to":
            options["scale_to"] = 2.0
        if case == "callback":
            options["uncertainty_func"] = np.nanvar
        if case == "bad_kw":
            options["unknown"] = 1
        if case == "inf":
            obj.data_arr.data[0, 0, 3] = np.inf
        if case == "tiny":
            obj.data_arr = obj.data_arr[:, :1, :1]
        if case == "outside":
            obj.data_arr.data[0, 1, 1] = 1e-199
        if case == "readonly":
            obj.data_arr.flags.writeable = False
        return getattr(obj, mode + "_combine")(**options)

    expected = invoke(fn, promote)
    with r.accelerate_ccdproc() as run:
        assert invoke(fn, promote) == expected
        assert run.combinations == int(case == "readonly")


@pytest.mark.parametrize("method", ["average", "sum"])
@pytest.mark.parametrize("clipping", ["named", "callbacks", "off"])
@pytest.mark.parametrize("memory", [1_000_000, 2_000_000_000])
def test_combination_tiles(method, clipping, memory):
    source = frames(6, "none", (145, 160))
    before = tuple(map(image, source))
    options = dict(
        method=method,
        mem_limit=memory,
        sigma_clip=clipping != "off",
        sigma_clip_low_thresh=2.0,
        sigma_clip_high_thresh=2.0,
    )
    if clipping == "named":
        options.update(sigma_clip_func="mean", sigma_clip_dev_func="std")
    expected = cp.combine(source, **options)
    with r.accelerate_ccdproc() as run:
        actual = cp.combine(source, **options)
        assert run.combinations > 0
        assert run.stacks == (run.combinations if clipping != "off" else 0)
    assert image(expected) == image(actual)
    assert tuple(map(image, source)) == before


def test_isolation_and_external_replacement():
    obj = cp.Combiner(frames(6, "none"))
    expected = image(obj.average_combine())
    original = cp.Combiner.average_combine
    old = (cp.Combiner.sum_combine, SigmaClip._sigmaclip_fast, SigmaClippedStats.mean)
    with r.accelerate_ccdproc() as run:
        saved = obj.average_combine
        with ThreadPoolExecutor(1) as pool:
            assert image(pool.submit(saved).result()) == expected
        assert image(Context().run(saved)) == expected
        with r.use_backend("astropy"):
            assert image(saved()) == expected
        with pytest.raises(RuntimeError, match="nested"):
            with r.accelerate_sigma_clip():
                pass
        assert run.combinations == 0
    assert image(saved()) == expected
    assert cp.Combiner.average_combine is original

    def other(self):
        return "external"

    try:
        with pytest.raises(RuntimeError, match="replacement"):
            with r.accelerate_ccdproc():
                cp.Combiner.average_combine = other
        assert obj.average_combine() == "external"
        assert old == (cp.Combiner.sum_combine, SigmaClip._sigmaclip_fast, SigmaClippedStats.mean)
    finally:
        cp.Combiner.average_combine = original


def test_custom_callback_exception_exactly_once():
    seen = []

    def custom(data, axis):
        seen.append((data.shape, axis))
        raise ArithmeticError("callback")

    obj = cp.Combiner(frames(6, "some"))
    with r.accelerate_ccdproc() as run:
        with pytest.raises(ArithmeticError, match="callback"):
            obj.average_combine(uncertainty_func=custom)
        assert run.combinations == 0
    assert seen == [((6, 41, 39), 0)]
