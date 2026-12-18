"""Differential checks against the CCDProc consumer's actual Cython filters."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.nddata import CCDData, StdDevUncertainty

import rastropy as rt
from rastropy import _native

cp = pytest.importorskip("ccdproc")
ac = pytest.importorskip("astroscrappy")
det = ac.astroscrappy
pytestmark = pytest.mark.skipif(
    (cp.__version__, ac.__version__, np.__version__) != ("2.5.1", "1.3.0", "2.5.5"),
    reason="run in the locked CCDProc consumer",
)
FILTERS = ("sepmedfilt5", "sepmedfilt7", "sepmedfilt9")
CLEAN = cp.cosmicray_lacosmic


def state(y):
    if type(y) is CCDData:
        sigma = y.uncertainty
        return (
            type(y),
            y.unit,
            tuple(y.meta.items()),
            state(y.data),
            state(y.mask),
            None
            if sigma is None
            else (type(sigma), sigma.unit, sigma.parent_nddata is y, state(sigma.array)),
        )
    if type(y) is tuple:
        return tuple(map(state, y))
    if y is None:
        return None
    return type(y), y.dtype.str, y.shape, y.strides, y.flags.num, y.tobytes()


def observe(func, *args, **kw):
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        try:
            result = state(func(*args, **kw))
        except Exception as error:
            result = (type(error), str(error), type(error.__cause__), str(error.__cause__))
        return result, [(x.category, str(x.message)) for x in log]


@pytest.mark.parametrize("side", [3, 5, 7, 9])
@pytest.mark.parametrize(
    "shape", [(9, 9), (11, 130), (31, 32), (32, 33), (33, 65), (100, 232), (61, 71)]
)
def test_full_borders_and_all_tails(side, shape):
    rng = np.random.default_rng(side)
    for data in (rng.normal(size=shape).astype("f4"), rng.integers(-3, 4, shape).astype("f4")):
        data[0, :2] = np.finfo("f4").min, np.finfo("f4").max
        data[-1, :2] = np.finfo("f4").tiny, -np.finfo("f4").tiny
        data.flags.writeable = False
        old = state(data)
        expected = getattr(ac, f"sepmedfilt{side}")(data)
        actual = _native.separable_median(data, side)
        assert state(actual) == state(expected)
        assert not np.shares_memory(data, actual) and actual.base is None
        assert old == state(data)
        border = side // 2
        rows, cols = shape
        for y, x in ((0, cols // 2), (rows // 2, 0), (rows - 1, cols // 2), (rows // 2, cols - 1)):
            assert actual[y, x] == data[y, x]
        windows = np.lib.stride_tricks.sliding_window_view(data, (side, side))
        independent = np.median(np.median(windows, axis=-1), axis=-1)
        assert actual[border:-border, border:-border].tobytes() == independent.tobytes()


@pytest.mark.parametrize(
    "bits", [0x80000000, 0x7F800000, 0xFF800000, 0x7FC00ABC, 0x7F800001, 1, 0x807FFFFF]
)
def test_exceptional_pixels_delegate_without_warnings(bits):
    data = np.zeros((23, 27), dtype="f4")
    data.view("u4")[-1, -1] = bits
    before = state(data)
    assert _native.separable_median(data, 7) is None
    truth = observe(ac.sepmedfilt7, data)
    with rt.accelerate_ccdproc() as scope:
        assert observe(det.sepmedfilt7, data) == truth
    assert scope.separable_medians == 0 and state(data) == before


def test_layout_and_invalid_private_arguments():
    x = np.ones((32, 32), dtype="f4")
    for data, side in ((x.T, 7), (x[:6], 7), (x, 4), (x, 11), (np.ones((9, 65537), "f4"), 9)):
        assert _native.separable_median(data, side) is None
    for value in (1, None, np.bool_(True)):
        with pytest.raises(TypeError, match="lacosmic must be a bool"):
            rt.accelerate_ccdproc(lacosmic=value)
    with rt.accelerate_ccdproc() as scope:
        for args, kw in [
            ((x.T,), {}),
            ((x.astype(float),), {}),
            ((x[0],), {}),
            ((), {}),
            ((x,), {"extra": 1}),
            ((), {"dsep5": x}),
            ((x[:12, :], x), {}),
        ]:
            assert observe(det.sepmedfilt5, *args, **kw) == observe(ac.sepmedfilt5, *args, **kw)
    assert scope.separable_medians == 0


def scene():
    rng = np.random.default_rng(325)
    x = rng.normal(800, 13, (65, 93))
    x[15:17, 20:24] = 72000.0
    x[31, 42], x[53, 67] = 22111.0, 14031.0
    return x


@pytest.mark.parametrize("ccd", [True, False])
@pytest.mark.parametrize(
    "options",
    [
        {},
        {"niter": 0},
        {"niter": 1, "sigclip": 5.0},
        {"sepmed": False},
        {"cleantype": "medmask"},
        {"fsmode": "convolve"},
        {"gain": 1.1, "gain_apply": False},
        {"fsmode": "unknown"},
        {"cleantype": "unknown"},
        {"pssl": 2.0, "inbkg": np.zeros((65, 93), "f4")},
    ],
)
def test_detector_matches_original_observations(ccd, options):
    x = scene()
    if ccd:
        mask = np.zeros_like(x, dtype=bool)
        mask[10, 10] = True
        x = CCDData(
            x, unit=u.adu, mask=mask, uncertainty=StdDevUncertainty(np.sqrt(x)), meta={"A": 1}
        )
    before = state(x)
    truth = observe(CLEAN, x, **options)
    with rt.accelerate_ccdproc() as scope, rt.capture_dispatch() as events:
        actual = observe(CLEAN, x, **options)
        assert cp.cosmicray_lacosmic is CLEAN
    assert before == state(x) and actual == truth and scope.restored
    if not options:
        assert truth[0][0] is not ValueError
        assert scope.separable_medians >= 5
        assert events["astroscrappy.sepmedfilt7", "rust", "separable median"] >= 3
    if options.get("sepmed") is False:
        assert scope.separable_medians == 0


def test_public_aliases_and_context_boundary():
    orig = det.sepmedfilt7
    x = scene().astype("f4")
    truth = state(orig(x))
    with rt.accelerate_ccdproc(lacosmic=False) as disabled:
        assert det.sepmedfilt7 is orig and state(det.sepmedfilt7(x)) == truth
    assert disabled.separable_medians == 0
    with rt.accelerate_ccdproc() as scope:
        saved = det.sepmedfilt7
        assert ac.sepmedfilt7 is ac.utils.median_utils.sepmedfilt7 is orig
        with rt.use_backend("astropy"):
            assert state(saved(x)) == truth
        assert state(Context().run(saved, x)) == truth
        with ThreadPoolExecutor(1) as pool:
            assert state(pool.submit(copy_context().run, saved, x).result()) == truth
        assert scope.separable_medians == 0
        assert state(saved(x)) == truth and scope.separable_medians == 1
    assert state(saved(x)) == truth and scope.separable_medians == 1 and det.sepmedfilt7 is orig


def test_foreign_replacement_is_retained(monkeypatch):
    old = tuple(getattr(det, k) for k in FILTERS)
    with monkeypatch.context() as change:
        change.setattr(det, "sepmedfilt7", lambda a: a)
        with rt.accelerate_ccdproc() as scope:
            assert det.sepmedfilt7(123) == 123
        assert scope.restored
    try:
        with pytest.raises(RuntimeError, match="replacement"), rt.accelerate_ccdproc():
            det.sepmedfilt7 = object()
        assert det.sepmedfilt7 is not old[1]
    finally:
        det.sepmedfilt7 = old[1]
    assert tuple(getattr(det, k) for k in FILTERS) == old
