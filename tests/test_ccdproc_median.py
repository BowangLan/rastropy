"""Differential tests at the optional CCDProc public boundaries."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import numpy as np
import pytest
import scipy
from astropy.nddata import CCDData, StdDevUncertainty

import rastropy as r

cp = pytest.importorskip("ccdproc")
pytestmark = pytest.mark.skipif(
    (cp.__version__, np.__version__, scipy.__version__) != ("2.5.1", "2.5.5", "1.18.1"),
    reason="requires the CCDProc median profile",
)


def state(x):
    if isinstance(x, CCDData):
        unc = x.uncertainty
        return (
            type(x),
            x.unit,
            repr(x.meta),
            state(x.data),
            state(x.mask),
            None
            if unc is None
            else (type(unc), unc.unit, unc.parent_nddata is x, state(unc.array)),
        )
    if type(x) is tuple:
        return tuple(map(state, x))
    if x is None:
        return None
    return (
        type(x),
        x.dtype.str,
        x.shape,
        x.strides,
        x.flags.owndata,
        x.flags.writeable,
        x.tobytes(),
    )


def observe(fn):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            value = fn()
        except Exception as e:
            result = ("failure", type(e), e.args)
        else:
            result = state(value)
    return result, [(w.category, str(w.message)) for w in seen]


def pixels(dtype=float, shape=(39, 47)):
    rng = np.random.default_rng(287)
    a = rng.uniform(31.0, 52.0, shape).astype(dtype)
    a.flat[::701] = 123
    return a


def frame(a, mask=True):
    return CCDData(
        a,
        unit="adu",
        mask=(a < 32) if mask else None,
        uncertainty=StdDevUncertainty(np.full(a.shape, 3.5)),
        meta={"frame": 14, "nested": ["band"]},
    )


@pytest.mark.parametrize("dtype", ["u1", "i1", "u2", "i2", "u4", "i4", "f4", "f8"])
@pytest.mark.parametrize("kind", ["raw", "ccd", "no_mask"])
@pytest.mark.parametrize(
    "side,replace,grow", [(3, True, 0), (5, False, 2), (11, True, 5), (15, True, 8)]
)
def test_cleaner(dtype, kind, side, replace, grow):
    a = pixels(dtype)
    data = a if kind == "raw" else frame(a, kind == "ccd")
    a.flags.writeable = False

    def call():
        return cp.cosmicray_median(
            data, mbox=side, rbox=side if replace else 0, gbox=grow, thresh=4
        )

    before = state(data)
    expected = observe(call)
    assert expected[0][0] != "failure"
    with r.capture_dispatch() as trace, r.accelerate_ccdproc() as ctx:
        assert observe(call) == expected
        x, y = call(), call()
        assert state(x) == state(y)
        for attr in ("data", "mask"):
            lhs, rhs = (
                (x[0], y[0])
                if kind == "raw" and attr == "data"
                else ((x[1], y[1]) if kind == "raw" else (getattr(x, attr), getattr(y, attr)))
            )
            assert not np.shares_memory(lhs, rhs) and not np.shares_memory(lhs, a)
        assert state(data) == before
    assert trace["ccdproc.cosmicray_median", "rust", "reflected spatial median"] == 3
    assert ctx.restored and ctx.spatial_medians == 3


@pytest.mark.parametrize("n", [255, 256, 257, 8192])
@pytest.mark.parametrize("ccd", [True, False])
def test_filter_threshold_alias_and_new_pixels(n, ccd):
    a = pixels("f8", (1, n))
    data = frame(a) if ccd else a
    saved = cp.median_filter
    reference = state(saved(data, size=(11, 11)))
    with r.accelerate_ccdproc() as ctx:
        assert state(cp.median_filter(data, 11)) == reference
        a[...] = 3.5
        actual = state(cp.core.median_filter(data=data, size=(11, 11)))
        assert actual == state(saved(data, 11)) and actual != reference
    assert ctx.spatial_medians == (2 if n >= 256 else 0)


@pytest.mark.parametrize("sigma", [0.0, 1.0, None, "array"])
def test_threshold_equality_errors_and_masked_replacement(sigma):
    a = np.ones((17, 17))
    a[0, 0], a[-1, -1] = 6.0, np.nextafter(6.0, np.inf)
    a[6:11, 5:12] = 10000
    error = np.ones_like(a) if sigma == "array" else sigma

    def call():
        return cp.cosmicray_median(a, error, 5, 11, 1, 11)

    expected = observe(call)
    with r.accelerate_ccdproc() as ctx:
        assert observe(call) == expected
        if sigma == 1.0:
            fixed, mask = call()
            assert not mask[0, 0] and mask[-1, -1] and fixed[-1, -1] == 1
    assert ctx.spatial_medians >= 1


@pytest.mark.parametrize(
    "kind",
    [
        "negative_zero",
        "nan",
        "inf",
        "subnormal",
        "subnormal32",
        "transposed",
        "byteorder",
        "masked",
        "missing_error",
        "wrong_shape",
        "foreign_error",
        "other_rbox",
        "bad_size",
        "bad_grow",
        "error_str",
        "bad_keyword",
        "bad_data",
        "one_dimension",
        "empty",
        "origin",
        "footprint",
        "output",
        "even",
        "invalid_axis",
        "mode",
        "misaligned",
    ],
)
def test_fallback_and_failures(kind):
    data = pixels()
    kw = dict(mbox=11, rbox=11)
    name = "cosmicray_median"
    if kind in ("negative_zero", "nan", "inf", "subnormal"):
        data[0, 0] = dict(negative_zero=-0.0, nan=np.nan, inf=np.inf, subnormal=1e-320)[kind]
    elif kind == "subnormal32":
        data = data.astype("f4")
        data[0, 0] = np.finfo("f4").smallest_subnormal
    elif kind == "transposed":
        data = data.T
    elif kind == "byteorder":
        data = data.astype(">f8")
    elif kind == "misaligned":
        data = np.ndarray(data.shape, dtype=float, buffer=bytearray(data.nbytes + 1), offset=1)
        data.fill(1)
    elif kind == "masked":
        data = np.ma.masked_less(data, 40)
    elif kind == "missing_error":
        data = CCDData(data, unit="adu")
    elif kind == "wrong_shape":
        data = frame(data)
        kw["error_image"] = np.ones((2, 3))
    elif kind == "foreign_error":
        kw["error_image"] = 3
    elif kind == "other_rbox":
        kw["rbox"] = 3
    elif kind == "bad_size":
        kw["mbox"] = 1.2
    elif kind == "bad_grow":
        kw["gbox"] = "b"
    elif kind == "error_str":
        kw["error_image"] = "1"
    elif kind == "bad_keyword":
        kw["sigma"] = 5
    elif kind == "bad_data":
        data = 4.5
    elif kind == "one_dimension":
        data = data.ravel()
    elif kind == "empty":
        data = data[:0]
    else:
        name = "median_filter"
        kw = {
            "origin": dict(origin=1, size=3),
            "footprint": dict(footprint=np.ones((3, 3))),
            "output": dict(output=np.empty_like(data), size=5),
            "even": dict(size=6),
            "invalid_axis": dict(size=5, axes=(3,)),
            "mode": dict(mode="nearest", size=3),
        }[kind]

    def call():
        return getattr(cp, name)(data, **kw)

    expected = observe(call)
    with r.accelerate_ccdproc() as ctx:
        assert observe(call) == expected
        if kind == "output":
            assert call() is kw["output"]
    assert ctx.spatial_medians == 0 and ctx.restored


@pytest.mark.parametrize("dtype", ["u1", "i1", "u2", "i2", "u4", "i4", "f4", "f8"])
@pytest.mark.parametrize("box", [3, 7, 9, 13, 15])
def test_dtype_limits_and_ties_survive_filter_and_replacement(dtype, box):
    # Repeated extremes force the rank to use both endpoints and force
    # subtraction to wrap for integers or overflow for floating-point data.
    if dtype[0] == "f":
        limit = np.finfo(dtype)
        values = [limit.min, -limit.tiny, 0, limit.tiny, limit.max]
    else:
        limit = np.iinfo(dtype)
        values = [limit.min, limit.min + 1, 1, limit.max - 1, limit.max]
    a = np.broadcast_to(np.array(values, dtype=dtype)[:, None, None], (5, 11, 24))
    data = a.reshape(55, 24).copy()
    data[5, 4], data[-6, -4] = limit.max, limit.min
    before = state(data)

    def filtered():
        return cp.median_filter(data, (box, box))

    def cleaned():
        return cp.cosmicray_median(data, error_image=1.0, mbox=box, rbox=box)

    median = filtered()
    assert median.min() == limit.min and median.max() == limit.max
    expected = observe(cleaned)
    assert expected[0][0] != "failure"
    with r.accelerate_ccdproc() as ctx:
        assert state(filtered()) == state(median)
        assert observe(cleaned) == expected
    assert ctx.spatial_medians == 2 and ctx.restored
    assert state(data) == before


@pytest.mark.parametrize("bits", [0x7F800001, 0xFFA00001, 0x7FC00002, 0xFF800000])
@pytest.mark.parametrize("clean", [False, True])
@pytest.mark.parametrize("strict", [False, True])
def test_nonfinite_float32_delegates_before_any_cast(bits, clean, strict):
    data = pixels("f4")
    data.view("u4")[2, 9] = bits
    before = state(data)

    def call():
        if strict:
            warnings.simplefilter("error", RuntimeWarning)
        if clean:
            return cp.cosmicray_median(data, error_image=1.0, rbox=11)
        return cp.median_filter(data, 3)

    expected = observe(call)
    with r.accelerate_ccdproc() as ctx:
        assert observe(call) == expected
    assert state(data) == before
    assert ctx.spatial_medians == 0 and ctx.restored


def test_scope_restoration_context_and_patches(monkeypatch):
    original = cp.cosmicray_median
    old_filter = cp.median_filter
    data = frame(pixels())
    expected = state(original(data, rbox=11))

    def call():
        return state(cp.cosmicray_median(data, rbox=11))

    with pytest.raises(ValueError, match="sentinel"), r.accelerate_ccdproc() as ctx:
        assert cp.core.cosmicray_median is cp.cosmicray_median is not original
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(copy_context().run, call).result() == expected
        assert Context().run(call) == expected
        with r.use_backend("astropy"):
            assert call() == expected
        with np.errstate(under="raise"):
            assert call() == expected
        with monkeypatch.context() as m:
            m.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            assert call() == expected
        with monkeypatch.context() as m:
            m.setattr(scipy, "__version__", "other")
            assert call() == expected
        with monkeypatch.context() as m:
            ref = scipy.ndimage.median_filter
            m.setattr(scipy.ndimage, "median_filter", lambda *a, **k: ref(*a, **k))
            assert call() == expected
        assert ctx.spatial_medians == 0
        assert state(original(data, rbox=11)) == expected
        assert ctx.spatial_medians == 1
        raise ValueError("sentinel")
    assert ctx.restored
    assert original is cp.cosmicray_median is cp.core.cosmicray_median
    assert old_filter is cp.median_filter is cp.core.median_filter


@pytest.mark.parametrize("kind", ["uint16", "float32", "float64"])
def test_palette_cleaning_preserves_ccd_instances_and_repeated_results(kind):
    data = np.random.default_rng(28709).integers(4140, 4290, size=(256, 519)).astype(kind)
    data[::17, ::17] = 60000
    frame = CCDData(
        data,
        unit="adu",
        uncertainty=StdDevUncertainty(np.full(data.shape, 5.0)),
        mask=data == 4201,
        meta={"OBJECT": "science", "EXPTIME": 42.0},
    )
    frame.data.flags.writeable = False
    before = state(frame)

    def clean():
        return cp.cosmicray_median(frame, mbox=11, gbox=5, rbox=11)

    expected = observe(clean)
    filtered = observe(lambda: cp.median_filter(frame, size=7))
    assert expected[0][0] is CCDData and filtered[0][0] is CCDData
    original = cp.cosmicray_median
    with r.accelerate_ccdproc() as ctx:
        assert observe(clean) == expected
        assert observe(lambda: cp.median_filter(frame, size=7)) == filtered
        owned = clean()
        owned.data.fill(0)
        owned.uncertainty.array.fill(-1)
        owned.mask.fill(False)
        assert observe(clean) == expected
        assert ctx.spatial_medians == 4
        assert ctx.palette_medians == (
            4 if np._core._multiarray_umath.__cpu_features__.get("AVX2", False) else 0
        )
        with r.use_backend("astropy"):
            assert observe(clean) == expected
        assert ctx.spatial_medians == 4
        assert ctx.resolved_windows == 0
    assert ctx.restored and cp.cosmicray_median is original
    assert state(frame) == before


def test_warning_as_error_after_filter_does_not_count_an_incomplete_call():
    data = np.random.default_rng(456).integers(0, 120, size=(256, 512)).astype("f8")
    data[:14, :14] = 70.0
    data[0, 0] = np.nextafter(70.0, np.inf)
    saved = state(data)
    original = cp.cosmicray_median

    def failure():
        with warnings.catch_warnings(), pytest.raises(RuntimeWarning) as err:
            warnings.simplefilter("error")
            cp.cosmicray_median(data, error_image=0.0, mbox=11, rbox=11)
        return type(err.value), err.value.args

    def counts():
        return ctx.spatial_medians, ctx.palette_medians, ctx.resolved_windows

    expected = failure()
    with r.accelerate_ccdproc() as ctx:
        assert failure() == expected
        assert counts() == (0, 0, 0)
        cp.median_filter(data, size=11)
        previous = counts()
        assert previous[0] == 1
        assert failure() == expected
        assert counts() == previous
    assert ctx.restored and cp.cosmicray_median is original and state(data) == saved
