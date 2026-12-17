"""Check CCDProc detector noise, exact mask growth, metadata and dispatch."""

import logging
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.io import fits
from astropy.nddata import CCDData, StdDevUncertainty
from scipy.ndimage import maximum_filter

import rastropy as r
from rastropy import _native

cp = pytest.importorskip("ccdproc")
scipy = pytest.importorskip("scipy")
pytestmark = pytest.mark.skipif(
    sys.version_info[:2] != (3, 12)
    or (cp.__version__, np.__version__, scipy.__version__) != ("2.5.1", "2.5.5", "1.18.1")
    or not _native.short_stack_fp_supported(),
    reason="CCDProc release profile",
)


def plane(a):
    if a is None:
        return None
    return (type(a), a.shape, a.strides, a.flags.num, a.dtype, type(a.base), a.tobytes())


def frame(obj):
    s = obj.uncertainty
    meta = obj.meta
    return (
        type(obj),
        obj.unit,
        plane(obj.data),
        plane(obj.mask),
        None if s is None else (type(s), s.unit, s.parent_nddata is obj, plane(s.array)),
        type(meta),
        meta.tostring() if isinstance(meta, fits.Header) else repr(meta),
    )


def outcome(fn, caplog):
    caplog.clear()
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        try:
            obj = fn()
        except Exception as e:
            result = (type(e), e.args)
        else:
            result = frame(obj)
        notices = [(w.category, str(w.message), w.filename, w.lineno) for w in captured]
    logs = [
        (v.name, v.levelno, v.getMessage(), v.pathname, v.funcName, v.lineno)
        for v in caplog.records
    ]
    return result, notices, logs


def detector(shape=(64, 64)):
    a = np.random.default_rng(306).uniform(-5, 5000, size=shape)
    a.flat[:8] = [
        -0.0,
        0.0,
        -2.0,
        2**-128,
        2**127,
        1.0,
        np.nextafter(1.0, 0.0),
        np.nextafter(1.0, 2.0),
    ]
    return a


@pytest.mark.parametrize("header", [False, True])
@pytest.mark.parametrize("discard", [False, True])
@pytest.mark.parametrize(
    ("gain", "rn"), [(1.1, 5.0), (2**-30, 0.0), (2**30, 2**-24), (1.5782, -2.73), (None, 4.01)]
)
def test_deviation_state_logging_and_independence(header, discard, gain, rn, caplog):
    a = detector()
    a.flags.writeable = False
    meta = fits.Header({"BAND": "g"}) if header else {"BAND": "g", "nested": [1, 2, 3]}
    src = CCDData(
        a, unit=u.adu, mask=a == 1, meta=meta, uncertainty=StdDevUncertainty(np.ones_like(a))
    )
    before = frame(src)
    gain_q = gain * u.electron / u.adu if gain is not None else None
    noise = rn * (u.electron if gain is not None else u.adu)

    def run():
        result = cp.create_deviation(src, gain_q, readnoise=noise, disregard_nan=discard)
        assert result is not src and not np.shares_memory(result.data, a)
        assert result.uncertainty.parent_nddata is result
        assert not np.shares_memory(result.uncertainty.array, src.uncertainty.array)
        assert not np.shares_memory(result.mask, src.mask)
        return result

    original = cp.create_deviation
    expected = outcome(run, caplog)
    assert expected[0][0] is CCDData
    assert len(expected[2]) == int(not discard)
    with r.capture_dispatch() as seen, r.accelerate_ccdproc() as scope:
        assert cp.create_deviation is cp.core.create_deviation is not original
        assert outcome(run, caplog) == expected
        first, second = run(), run()
        first.mask.flat[0] = True
        first.data.flat[1] = 111.0
        first.uncertainty.array.flat[4] = 999.0
        if not header:
            first.meta["nested"].append(4)
        assert frame(second) == expected[0] and frame(src) == before
    assert original is cp.core.create_deviation is cp.create_deviation
    assert scope.restored and scope.deviations == 3
    assert seen["ccdproc.create_deviation", "rust", "detector noise"] == 3


@pytest.mark.parametrize("key", [False, None, True, "NOISE", {"EXPID": "first"}])
@pytest.mark.parametrize("auto", [False, True])
def test_metadata_policy_and_order(key, auto, caplog):
    src = CCDData(np.ones((65, 67)), unit=u.electron)

    def run():
        return cp.core.create_deviation(
            readnoise=5 * u.electron, ccd_data=src, disregard_nan=False, add_keyword=key
        )

    with cp.conf.set_temp("auto_logging", auto):
        expected = outcome(run, caplog)
        with r.accelerate_ccdproc() as ctx:
            assert outcome(run, caplog) == expected
    assert ctx.deviations == 1 and len(expected[2]) == 1


@pytest.mark.parametrize(
    "case",
    [
        "small",
        "strides",
        "float32",
        "int",
        "gain",
        "wrong_unit",
        "missing",
        "invalid",
        "zero",
        "noise",
        "unusual",
        "strict",
        "backend",
        "disable",
        "nan",
        "inf",
        "subnormal",
        "extreme",
        "misaligned",
        "callback",
        "custom",
        "changed",
        "keyword",
    ],
)
def test_fallback_failures_and_restoration(case, caplog, monkeypatch):
    class Custom(CCDData):
        pass

    a = detector()
    if case == "small":
        a = a[:63]
    if case == "strides":
        a = a[::-1]
    if case == "float32":
        a = a.astype("f4")
    if case == "int":
        a = np.arange(4096, dtype="i4").reshape(64, 64)
    if case == "misaligned":
        raw = bytearray(a.nbytes + 1)
        a = np.ndarray(a.shape, dtype="f8", buffer=raw, offset=1)
    if case in ("nan", "inf", "subnormal", "extreme"):
        a.flat[-1] = {
            "nan": np.nan,
            "inf": np.inf,
            "subnormal": np.nextafter(0.0, 1.0),
            "extreme": 1e88,
        }[case]
    src = (Custom if case == "custom" else CCDData)(a, unit=u.adu)
    kw = {"gain": 1.2 * u.electron / u.adu, "readnoise": 5 * u.electron}
    if case == "gain":
        kw["gain"] = 3.0
    if case == "wrong_unit":
        kw["readnoise"] = u.Quantity(1, u.m)
    if case == "missing":
        del kw["readnoise"]
    if case == "zero":
        kw["gain"] = 0 * u.electron / u.adu
    if case == "noise":
        kw["readnoise"] = np.nan * u.electron
    if case == "invalid":
        kw["readnoise"] = 2.0
    if case == "unusual":
        kw["disregard_nan"] = 1
    if case == "keyword":
        kw["bad"] = 1
    if case == "disable":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    if case == "changed":
        monkeypatch.setattr(_native, "ccd_deviation", lambda *a: pytest.fail("foreign kernel"))
    fn = cp.create_deviation
    before = frame(src)

    def run():
        if case == "strict":
            with np.errstate(all="raise"):
                return cp.create_deviation(src, **kw)
        if case == "backend":
            with r.use_backend("astropy"):
                return cp.create_deviation(src, **kw)
        if case == "callback":
            with ThreadPoolExecutor(1) as pool:
                return pool.submit(copy_context().run, cp.create_deviation, src, **kw).result()
        return cp.create_deviation(src, **kw)

    expected = outcome(run, caplog)
    with r.accelerate_ccdproc() as ctx:
        assert outcome(run, caplog) == expected
    assert ctx.restored and ctx.deviations == 0
    assert cp.create_deviation is cp.core.create_deviation is fn and frame(src) == before


def test_warning_handler_observes_the_same_source_and_copy_point():
    class Mutate(logging.Handler):
        def emit(self, record):
            if record.getMessage().startswith("Negative values"):
                src.data[:] = 37.0

    src = CCDData(np.ones((64, 64)), unit=u.electron)
    handler = Mutate()
    root = logging.getLogger()
    root.addHandler(handler)
    try:
        expected = cp.create_deviation(src, readnoise=2 * u.electron)
        src.data[:] = 1.0
        with r.accelerate_ccdproc() as ctx:
            actual = cp.create_deviation(src, readnoise=2 * u.electron)
        assert frame(actual) == frame(expected)
        assert actual.data[0, 0] == 37 and actual.uncertainty.array[0, 0] == np.sqrt(5.0)
        assert ctx.deviations == 1
    finally:
        root.removeHandler(handler)


@pytest.mark.parametrize("shape", [(1, 256), (256, 1), (2, 129), (47, 53), (128, 128)])
@pytest.mark.parametrize("size", [0, 1, 2, 3, 4, 5, 8, 11, 16, 32, 62, 63, 64, 65, 126, 127])
@pytest.mark.parametrize("replace", [True, False])
def test_native_mask_reflection(shape, size, replace):
    rng = np.random.default_rng(6543 + size)
    a = rng.uniform(0.0, 1.0, shape)
    m = a.copy()
    err = rng.uniform(1.0, 2.0, shape)
    a.flat[::191] += 12
    a.flat[1:4] = [5.0, np.nextafter(5.0, 6.0), np.nextafter(5.0, 4.0)]
    m.flat[1:4] = 0
    err.flat[1:4] = 1
    for v in (a, m, err):
        v.flags.writeable = False
    expected = (a - m) / err > 5
    if size:
        expected = maximum_filter(expected, size)
    data, mask = _native.ccd_clean(a, m, err, 5.0, size, replace)
    assert plane(mask) == plane(expected)
    assert plane(data) == plane(np.where(expected, m, a) if replace else a.copy())


@pytest.mark.parametrize("size", [0, 1, 2, 7, 11, 12, 127])
def test_public_cleaning_dispatch_and_mutation(size):
    a = detector()
    a.flat[::57] = 1e8
    src = CCDData(a, unit=u.electron, mask=a < 0, uncertainty=StdDevUncertainty(np.ones_like(a)))
    before = frame(src)

    def call():
        return cp.cosmicray_median(src, mbox=5, gbox=size, rbox=5)

    expected = frame(call())
    with r.accelerate_ccdproc() as scope, r.capture_dispatch() as events:
        assert frame(call()) == expected
        src.uncertainty.array.flat[-1] = 0.0
        with np.errstate(all="ignore"):
            call()
        src.uncertainty.array.flat[-1] = 1.0
    assert scope.spatial_medians == 1
    assert events["ccdproc.cosmicray_median", "rust", "residual and mask"] == 1
    assert frame(src) == before


def test_native_rejects_layout_and_domain():
    a = np.ones((16, 32))
    for invalid in (a[:, ::-1], a.T, a[:1, :0]):
        with pytest.raises(ValueError):
            _native.ccd_deviation(invalid, 1.0, 25.0, False)
    for bad in (a[:5], a[::-1]):
        with pytest.raises(ValueError):
            _native.ccd_clean(a, a, bad, 1.0, 2, True)
    with pytest.raises(ValueError):
        _native.ccd_clean(a, a, a, 1.0, 128, True)
    for bad in (np.nan, np.inf, 0.0, np.nextafter(0.0, 1.0), 1e100):
        err = a.copy()
        err.flat[-1] = bad
        assert _native.ccd_clean(a, a, err, 1.0, 2, True) is None
        if bad != 0.0:
            assert _native.ccd_deviation(err, 1.0, 25.0, False) is None


def test_every_supported_binary_exponent_and_rounding_neighbors():
    # Exercise both edges of each binade and vary the trailing significand
    # bits without spending most draws outside the native range.
    exponents = np.arange(-128, 128)
    rng = np.random.default_rng(30611)
    values = rng.uniform(1.0, 2.0, (len(exponents), 128))
    values[:, :3] = [1.0, np.nextafter(1.0, 2.0), np.nextafter(2.0, 1.0)]
    pixels = np.ldexp(values, exponents[:, None])
    pixels[:, 3::4] *= -1
    src = CCDData(pixels, unit=u.adu)
    for factor, noise in (
        (2**-32, 0.0),
        (float(np.nextafter(2.0**32, 0.0)), 2**-32),
        (1.7, float(np.nextafter(2.0**32, 0.0))),
        (1.003, -13.5),
    ):
        for discard in (False, True):
            args = (src, factor * u.electron / u.adu, noise * u.electron, discard)
            expected = frame(cp.create_deviation(*args))
            with r.accelerate_ccdproc() as ctx:
                assert frame(cp.create_deviation(*args)) == expected
            assert ctx.deviations == 1
    err = pixels[::-1].copy()
    median = np.nextafter(pixels, 0.0)
    median[:, 0] = -pixels[:, 0]
    for limit in (0.0, -1.0, 2**-128, 1.0, 1e20):
        clean, mask = _native.ccd_clean(pixels, median, err, limit, 0, True)
        expected = (pixels - median) / err > limit
        assert plane(mask) == plane(expected)
        assert plane(clean) == plane(np.where(expected, median, pixels))


@pytest.mark.parametrize("case", ["version", "alias", "foreign_binding", "restoration"])
def test_deviation_guard_changes_inside_scope(case, monkeypatch):
    src = CCDData(np.ones((64, 64)), unit=u.adu)
    original = cp.create_deviation
    expected = frame(original(src, readnoise=2 * u.adu))

    class Stop(Exception):
        pass

    with pytest.raises(Stop), r.accelerate_ccdproc() as scope:
        with monkeypatch.context() as patch:
            if case == "version":
                patch.setattr(cp, "__version__", "unsupported")
            if case == "foreign_binding":
                patch.setattr(cp.core, "create_deviation", original)
            func = original if case == "alias" else cp.create_deviation
            assert frame(func(src, readnoise=2 * u.adu)) == expected
            raise Stop
    assert scope.restored and scope.deviations == int(case == "restoration")
    assert cp.create_deviation is cp.core.create_deviation is original
