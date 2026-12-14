"""Check original Astropy periodograms, state, units and singular cases."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.time import Time
from astropy.timeseries import LombScargle
from astropy.timeseries.periodograms.lombscargle.implementations import main, utils

import rastropy as ra
from rastropy import _native


def observations(n=401):
    rng = np.random.default_rng(237)
    t = np.sort(rng.random(n) * 30)
    y = (
        0.7 * np.cos(2 * np.pi * t / 1.7)
        + 0.2 * np.sin(4 * np.pi * t / 1.7)
        + rng.normal(scale=0.14, size=n)
    )
    return t, y, 0.1 + 0.3 * rng.random(n)


def array(a):
    if a is None:
        return None
    if isinstance(a, Time):
        return (type(a), a.format, a.scale, array(a.jd1), array(a.jd2))
    if isinstance(a, tuple):
        return tuple(map(array, a))
    return (
        type(a),
        a.dtype.str,
        a.shape,
        a.strides,
        a.flags.num,
        str(getattr(a, "unit", None)),
        type(a.base),
        np.asarray(a).tobytes(),
    )


def snapshot(ls):
    return (
        tuple(vars(ls)),
        ls.center_data,
        ls.fit_mean,
        ls.nterms,
        ls.normalization,
        array(ls.t),
        array(ls._trel),
        array(ls.y),
        array(ls.dy),
    )


def compare(ls, fn):
    original = snapshot(ls)

    def run(scope):
        with warnings.catch_warnings(record=True) as notes, scope, ra.capture_dispatch() as calls:
            warnings.simplefilter("always")
            try:
                result = fn()
            except Exception as exc:
                result = (type(exc), str(exc))
            else:
                result = array(result)
        assert snapshot(ls) == original
        return (result, [(w.category, str(w.message), w.filename, w.lineno) for w in notes]), calls

    expected, old = run(nullcontext())
    actual, dispatch = run(ra.accelerate_lomb_scargle())
    assert not old
    assert actual == expected
    return actual, {
        k.rsplit(".", 1)[-1]: n for (k, backend, _), n in dispatch.items() if backend == "rust"
    }


@pytest.mark.parametrize("terms", [1, 2, 3, 4, 8])
@pytest.mark.parametrize("norm", ["psd", "log", "model", "standard"])
@pytest.mark.parametrize(
    "bias,center", [(True, True), (False, False), (True, False), (False, True)]
)
@pytest.mark.parametrize("weighted", [True, False])
def test_auto_power(terms, norm, bias, center, weighted):
    t, y, e = observations()
    ls = LombScargle(t, y, e if weighted else None, fit_mean=bias, center_data=center, nterms=terms)
    f = np.linspace(0.04, 4, 264).reshape(12, 22)
    state = array(f)
    (answer, notes), calls = compare(ls, lambda: ls.power(f, normalization=norm))
    assert array(f) == state and answer[0] is np.ndarray and not notes
    assert calls == ({"grid": 2 + int(bias)} if terms == 1 else {"grid": terms * 3, "fastchi2": 1})


@pytest.mark.parametrize("count", [255, 256, 257, 8192, 8193])
def test_explicit_fastchi2_boundaries(count):
    t, y, dy = observations()
    ls = LombScargle(t, y, dy, nterms=1)
    f = np.linspace(0.05, 3.7, count)
    _, calls = compare(ls, lambda: ls.power(f, method="fastchi2"))
    assert calls == ({"grid": 3, "fastchi2": 1} if count >= 256 else {"grid": 3})


@pytest.mark.parametrize("dtype", ["f4", "f8", ">f4", ">f8"])
@pytest.mark.parametrize("time_kind", ["jd", "day", "delta"])
def test_quantity_autopower_and_model(dtype, time_kind):
    t, y, e = observations()
    times = Time(2458000 + t, format="jd", scale="tdb") if time_kind == "jd" else t * u.day
    if time_kind == "delta":
        times = Time(2458000 + t, format="jd", scale="tdb") - Time(
            2458000, format="jd", scale="tdb"
        )
    ls = LombScargle(
        times, y.astype(dtype) * u.mJy, e.astype(dtype) * u.mJy, nterms=2, normalization="psd"
    )

    def run():
        f, p = ls.autopower(minimum_frequency=0.1 / u.day, maximum_frequency=2.9 / u.day)
        index = p.argmax()
        assert p.unit == u.one
        return f, p, ls.model(times[:31], f[index]), ls.model_parameters(f[index])

    (answer, _), calls = compare(ls, run)
    assert len(answer) == 4 and calls.get("fastchi2") == 1


@pytest.mark.parametrize(
    "kind",
    [
        "constant",
        "singular",
        "zero_error",
        "negative_error",
        "nonfinite",
        "nonregular",
        "zero_freq",
        "descending",
        "units",
        "norm",
        "method",
        "wrong_kw",
        "bad_fft",
        "multiterm_fast",
        "terms",
        "bad_step",
        "empty",
    ],
)
def test_declines_warnings_and_failures(kind):
    t, y, e = observations(63)
    freq = np.linspace(0.1, 2, 257)
    options = {}
    if kind == "constant":
        y[:] = 0
    elif kind == "singular":
        t[:] = 0
    elif kind == "zero_error":
        e[2] = 0
    elif kind == "negative_error":
        e[3] *= -1
    elif kind == "nonfinite":
        y[23] = np.nan
    elif kind == "nonregular":
        freq[100] += 0.03
    elif kind == "zero_freq":
        freq = np.linspace(0, 0.2, 257)
    elif kind == "descending":
        freq = freq[::-1]
    elif kind == "units":
        freq = freq * u.m
    elif kind == "norm":
        options["normalization"] = "bad"
    elif kind == "method":
        options["method"] = "invalid"
    elif kind == "wrong_kw":
        options["method_kwds"] = {"wrong": 1}
    elif kind == "bad_fft":
        options["method_kwds"] = {"trig_sum_kwds": {"Mfft": 0}}
    elif kind == "multiterm_fast":
        options["method"] = "fast"
    elif kind == "bad_step":
        freq = np.ones_like(freq)
    elif kind == "empty":
        freq = np.array([])
    ls = LombScargle(t, y, e, nterms=0 if kind == "terms" else 2, fit_mean=kind != "terms")
    (answer, notes), calls = compare(ls, lambda: ls.power(freq, **options))
    assert not calls
    if kind in (
        "singular",
        "units",
        "norm",
        "method",
        "wrong_kw",
        "bad_fft",
        "multiterm_fast",
        "terms",
        "bad_step",
    ):
        assert issubclass(answer[0], Exception)
    if kind == "constant":
        assert notes and any(w[0] is RuntimeWarning for w in notes)


@pytest.mark.parametrize("kind", ["fast", "cython", "scipy", "slow", "chi2", "fastchi2"])
def test_explicit_methods(kind):
    t, y, _ = observations(280)
    ls = LombScargle(t, y, fit_mean=False)
    f = np.linspace(0.1, 1.3, 268)
    (answer, _), calls = compare(ls, lambda: ls.power(f, method=kind))
    assert answer[0] is np.ndarray
    assert bool(calls) == kind.startswith("fast")


@pytest.mark.parametrize("terms", [1, 2])
@pytest.mark.parametrize("size", [255, 256, 257])
def test_readonly_duplicates(terms, size):
    t, y, e = observations(size)
    t[1::4] = t[::4][: len(t[1::4])]
    for a in (t, y, e):
        a.flags.writeable = False
    ls = LombScargle(t, y, e, nterms=terms)
    (_, notes), calls = compare(ls, lambda: ls.power(np.linspace(0.1, 2, 300)))
    assert not notes
    assert ("grid" in calls) == (size >= 256)
    assert ("fastchi2" in calls) == (terms == 2)


@pytest.mark.parametrize("complex_data", [False, True])
@pytest.mark.parametrize("bins", [4, 5, 64, 128, 4096])
def test_grid_edges_and_duplicate_order(complex_data, bins):
    rng = np.random.default_rng(bins)
    edges = [
        0.0,
        0.25,
        0.9,
        1.0,
        np.nextafter(1.0, 0.0),
        np.nextafter(1.0, 2.0),
        bins - 1.0,
        np.nextafter(float(bins), 0.0),
    ]
    x = np.r_[np.tile(edges, 21), rng.uniform(0, bins, 511)]
    y = rng.normal(size=len(x))
    if complex_data:
        y = y + 1j * rng.normal(size=len(x))
    y[::2] *= 1e8
    y.flags.writeable = False
    expected = utils.extirpolate(x, y, bins, 4)
    raw = _native.lomb_grid(x, y.view("f8"), bins, complex_data)
    assert raw.tobytes() == expected.tobytes()


@pytest.mark.parametrize("terms", range(1, 9))
@pytest.mark.parametrize("bias", [True, False])
def test_packed_systems(terms, bias):
    rng = np.random.default_rng(29)
    count = 17
    x = rng.normal(size=(6 * terms + 2, count))
    x[::3, 0] = -0.0
    x.flags.writeable = False
    matrix, rhs = _native.lomb_systems(x, terms, bias, 2, 15)
    width = terms * 2 + int(bias)
    np.testing.assert_array_equal(rhs.reshape(-1, width), x[-width:, 2:15].T)
    c = x[: 4 * terms + 1 : 2]
    s = np.vstack((np.zeros(count), x[1 : 4 * terms : 2]))
    keys = ([("C", 0)] if bias else []) + [
        (kind, i) for i in range(1, terms + 1) for kind in ("S", "C")
    ]

    def element(a, b):
        (ak, m), (bk, n) = a, b
        if ak == bk:
            sign = 1 if ak == "C" else -1
            return 0.5 * (c[abs(m - n)] + sign * c[m + n])
        diff = m - n if ak == "S" else n - m
        return 0.5 * (np.sign(diff) * s[abs(diff)] + s[m + n])

    expected = np.array([[element(a, b) for a in keys] for b in keys]).transpose(2, 0, 1)
    assert matrix.tobytes() == expected[2:15].tobytes()


def test_invalid_native_inputs():
    a = np.arange(32, dtype="f8")
    for x, y, n in [
        (a, a, 3),
        (a, a, 2**23 + 1),
        (a, a[::2], 64),
        (a[1:], a, 64),
        (a[:0], a[:0], 4),
    ]:
        with pytest.raises(ValueError):
            _native.lomb_grid(x, y, n, False)
    for bad in [-0.1, 32, 1e-50, np.nan, np.inf]:
        assert _native.lomb_grid(np.array([bad], float), a[:1], 32, False) is None
    for x, k, i, j in [
        (np.ones((7, 8)), 1, 0, 1),
        (np.ones((8, 8)).T, 1, 0, 8),
        (np.ones((8, 8)), 1, 0, 9),
        (np.ones((8, 8)), 1, 3, 2),
        (np.ones((8, 8)), 0, 0, 8),
    ]:
        with pytest.raises(ValueError):
            _native.lomb_systems(x, k, True, i, j)


def test_restore_and_thread_isolation(monkeypatch):
    ls = LombScargle(*observations(), nterms=2)
    f = np.linspace(0.08, 2, 263)
    original = main.METHODS["fastchi2"], utils.extirpolate
    expected = ls.power(f)

    def run():
        with ra.capture_dispatch() as calls:
            assert np.array_equal(ls.power(f), expected)
        return bool(calls)

    with pytest.raises(RuntimeError, match="exit"), ra.accelerate_lomb_scargle():
        with ra.accelerate_lomb_scargle():
            assert run()
        with ThreadPoolExecutor(1) as pool:
            assert not pool.submit(copy_context().run, run).result()
        with ra.use_backend("astropy"):
            assert not run()
        with np.errstate(invalid="ignore"):
            assert not run()
        with monkeypatch.context() as m:
            m.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            assert not run()
        with monkeypatch.context() as m:
            m.setattr(_native, "lomb_systems", None)
            assert not run()
        raise RuntimeError("exit")
    assert (main.METHODS["fastchi2"], utils.extirpolate) == original


def test_external_replacement_is_retained():
    original = main.METHODS["fastchi2"]

    def replacement(*args, **kw):
        return original(*args, **kw)

    try:
        with ra.accelerate_lomb_scargle():
            main.METHODS["fastchi2"] = replacement
        assert main.METHODS["fastchi2"] is replacement
    finally:
        main.METHODS["fastchi2"] = original
