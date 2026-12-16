"""Observable KDE parity under the locked lenstronomy consumer profile."""

import gc
import warnings
import weakref
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest

import rastropy as rt

pytest.importorskip("lenstronomy")
from lenstronomy.Cosmo.kde_likelihood import KDELikelihood  # noqa: E402

from rastropy import _lensing_kde as impl  # noqa: E402

NAME = "log_likelihood" if hasattr(KDELikelihood, "log_likelihood") else "logLikelihood"
OTHER = "logLikelihood" if NAME == "log_likelihood" else "log_likelihood"
ORIGINAL = getattr(KDELikelihood, NAME)
PREP = (impl._OPERATION, "rust", "prepare")
REUSE = (impl._OPERATION, "rust", "reuse")
REFERENCE = (impl._OPERATION, "lenstronomy", "reference")


def lens(n=1024, seed=289):
    rng = np.random.default_rng(seed)
    a, b = rng.standard_normal((2, n))
    return KDELikelihood(950 + 110 * a, 2500 + 200 * (0.65 * a + 0.8 * b))


def snapshot(v):
    return type(v), v.dtype.str, v.shape, v.strides, v.flags.num, v.base is None, v.tobytes()


def observe(f, *args, **kw):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            value = snapshot(f(*args, **kw))
        except Exception as exc:
            value = (type(exc), exc.args)
    return value, [(w.category, str(w.message)) for w in seen]


@pytest.mark.parametrize("n", [32, 127, 128, 129, 1024, 10000, 67570])
def test_exact_results_and_fresh_arrays(n):
    obj = lens(n)
    pdf = obj._PDF_kernel
    queries = np.random.default_rng(101).uniform([650, 2000], [1300, 3000], size=(48, 2))
    values = [getattr(obj, NAME)(x, y) for x, y in queries]
    fields = {k: (id(v), snapshot(v)) for k, v in vars(pdf).items() if type(v) is np.ndarray}
    with rt.capture_dispatch() as counts, rt.accelerate_lensing_kde():
        got = [getattr(obj, NAME)(x, y) for x, y in queries]
        assert [snapshot(v) for v in got] == [snapshot(v) for v in values]
        got[0][0] = 0
        assert not np.shares_memory(got[0], got[1])
        assert snapshot(getattr(obj, NAME)(*queries[0])) == snapshot(values[0])
    assert fields == {
        k: (id(v), snapshot(v)) for k, v in vars(pdf).items() if type(v) is np.ndarray
    }
    assert counts == ({PREP: 1, REUSE: 48} if n >= 128 else {REFERENCE: 49})
    assert getattr(KDELikelihood, NAME) is ORIGINAL


def test_mutations_are_live():
    def run(scope):
        obj = lens()
        pdf = obj._PDF_kernel
        out = []
        with scope:
            for edit in (
                "original",
                "hit",
                "weight",
                "sample",
                "restore",
                "factor",
                "bandwidth",
                "late",
            ):
                if edit == "weight":
                    pdf.weights[0:2] = [2.0 / pdf.n, 0.0]
                if edit == "sample":
                    saved = pdf.dataset[0, 0]
                    pdf.dataset.T[0, 0] = 955.0
                if edit == "restore":
                    pdf.dataset[0, 0] = saved
                if edit == "factor":
                    pdf.cho_cov[1, 0] *= 0.9
                if edit == "bandwidth":
                    pdf.set_bandwidth(0.45)
                if edit == "late":
                    pdf.dataset[1, -1] = 2490.0
                out.append(observe(getattr(obj, NAME), 970.0, 2500.0))
        return out

    expected = run(nullcontext())
    assert expected[1] != expected[2] and expected[2] != expected[3] and expected[4] == expected[2]
    with rt.capture_dispatch() as calls:
        assert run(rt.accelerate_lensing_kde()) == expected
    assert calls == {PREP: 6, REUSE: 2}


@pytest.mark.parametrize(
    "case",
    [
        "nan",
        "singular",
        "negative",
        "short",
        "fortran",
        "factor_layout",
        "other",
        "underflow",
        "infinity",
        "keyword",
        "quantity",
        "missing",
        "zero",
    ],
)
def test_failures_and_declines_after_a_hit(case):
    def run(scope):
        obj = lens()
        pdf = obj._PDF_kernel
        args, kwargs = (903.0, 2320.0), {}
        with scope:
            out = [observe(getattr(obj, NAME), *args) for _ in range(2)]
            if case == "nan":
                pdf.dataset[1, -1] = np.nan
            elif case == "singular":
                pdf.cho_cov[0, 0] = 0.0
            elif case == "negative":
                pdf.weights[-1] = -1.0
            elif case == "short":
                pdf.dataset = pdf.dataset[:, :1]
                pdf._weights = pdf.weights[:1]
            elif case == "fortran":
                pdf.dataset = np.asfortranarray(pdf.dataset)
            elif case == "factor_layout":
                a = pdf.cho_cov
                pdf.cho_cov = a.copy(order="C" if a.flags.f_contiguous else "F")
            elif case == "other":
                obj._kde_type = "linear"
            elif case == "underflow":
                args = (999999.0, 2520.0)
            elif case == "infinity":
                args = (np.inf, 2500.0)
            elif case == "keyword":
                args, kwargs = (), dict(D_d=903.0, D_delta_t=2320.0)
            elif case == "quantity":
                from astropy import units as u

                args = (903.0 * u.Mpc, 2320.0 * u.Mpc)
            elif case == "missing":
                args = (903.0,)
            elif case == "zero":
                pdf.weights[:] = 0
            out.append(observe(getattr(obj, NAME), *args, **kwargs))
        return out

    expected = run(nullcontext())
    with rt.capture_dispatch() as calls:
        assert run(rt.accelerate_lensing_kde()) == expected
    assert calls == {PREP: 1, REUSE: 1, REFERENCE: 1}


@pytest.mark.parametrize("name", ["cho_cov", "dataset", "_weights", "covariance"])
def test_readonly_state_after_warmup(name):
    obj = lens()
    args = (938.0, 2330.0)
    with rt.capture_dispatch() as calls, rt.accelerate_lensing_kde():
        getattr(obj, NAME)(*args)
        getattr(obj._PDF_kernel, name).flags.writeable = False
        assert observe(getattr(obj, NAME), *args) == observe(ORIGINAL, obj, *args)
    assert calls == {PREP: 1, REFERENCE: 1}


def test_eviction_release_and_binding_restoration():
    objects = [lens(500, i) for i in range(5)]
    with rt.capture_dispatch() as calls, pytest.raises(RuntimeError, match="sentinel"):
        with rt.accelerate_lensing_kde():
            wrapped = getattr(KDELikelihood, NAME)
            with rt.accelerate_lensing_kde():
                assert wrapped is getattr(KDELikelihood, NAME)
                for i in [0, 1, 2, 3, 0, 4, 0]:
                    obj = objects[i]
                    assert snapshot(getattr(obj, NAME)(932.0, 2489.0)) == snapshot(
                        ORIGINAL(obj, 932.0, 2489.0)
                    )
            ref = weakref.ref(obj._PDF_kernel.dataset)
            del obj, objects
            gc.collect()
            assert ref() is None
            raise RuntimeError("sentinel")
    assert calls == {PREP: 6, REUSE: 1}
    assert getattr(KDELikelihood, NAME) is ORIGINAL
    try:
        with rt.accelerate_lensing_kde():
            setattr(KDELikelihood, NAME, None)
        assert getattr(KDELikelihood, NAME) is None
    finally:
        setattr(KDELikelihood, NAME, ORIGINAL)


def test_context_and_thread_guards(monkeypatch):
    obj = lens()
    args = (951.0, 2520.0)
    expected = snapshot(getattr(obj, NAME)(*args))

    def read():
        return snapshot(getattr(obj, NAME)(*args))

    with rt.capture_dispatch() as calls, rt.accelerate_lensing_kde():
        assert read() == expected
        with rt.use_backend("astropy"):
            assert read() == expected
        with monkeypatch.context() as m:
            m.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            assert read() == expected
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(copy_context().run, read).result() == expected
        assert Context().run(read) == expected
        with np.errstate(all="raise"):
            assert read() == expected
        with monkeypatch.context() as m:
            m.setattr(impl._native, "lensing_kde", None)
            assert read() == expected
        assert read() == expected
    assert calls == {PREP: 1, REUSE: 1, REFERENCE: 2}


def test_preserve_version_specific_method_and_missing_name(monkeypatch):
    obj = lens()
    assert not hasattr(obj, OTHER)

    def missing():
        with pytest.raises(AttributeError) as caught:
            getattr(obj, OTHER)
        return caught.value.args

    before = missing()
    with rt.capture_dispatch() as calls, rt.accelerate_lensing_kde():
        assert missing() == before
        assert getattr(obj, NAME).__name__ == NAME
        getattr(obj, NAME)(950.0, 2500.0)
    assert not hasattr(obj, OTHER)
    assert calls == {("lenstronomy.KDELikelihood." + NAME, "rust", "prepare"): 1}
    monkeypatch.setattr(impl, "_PROFILES", {})
    with rt.capture_dispatch() as calls, rt.accelerate_lensing_kde():
        assert getattr(KDELikelihood, NAME) is ORIGINAL
        getattr(obj, NAME)(950.0, 2500.0)
    assert not calls


@pytest.mark.parametrize("n", [128, 129, 255, 256, 257, 4097])
def test_density_bits_before_log(n):
    """Log rounding can hide differences in the weighted density reduction."""
    rng = np.random.default_rng(289 + n)
    normal = rng.standard_normal((2, n))
    for sign, noise, scale in [
        (1, 1.0, [1.0, 1.0]),
        (-1, 0.00001, [1.0, 1.0]),
        (1, 0.25, [1e-8, 1e8]),
    ]:
        a, b = normal
        data = np.array([a, sign * a + noise * b]) * np.array(scale)[:, None]
        weights = rng.lognormal(sigma=2, size=n)
        weights[::7] = 0
        obj = KDELikelihood(*data)
        pdf = obj._PDF_kernel = impl._KDE(data, weights=weights)
        factor = pdf.cho_cov
        samples = impl._SOLVE(factor, data, lower=True).T
        with rt.capture_dispatch() as calls, rt.accelerate_lensing_kde():
            for i in rng.choice(n, size=32, replace=False):
                point = np.nextafter(data[:, i], np.inf)
                q = impl._SOLVE(factor, point[:, None], lower=True)
                answer = impl._DENSITY(
                    samples, pdf.weights, q[0, 0], q[1, 0], factor[0, 0], factor[1, 1]
                )
                expected = pdf(point)
                assert answer is not None
                assert np.float64(answer).tobytes() == expected.tobytes()
                assert snapshot(getattr(obj, NAME)(*point)) == snapshot(np.log(expected))
        assert calls == {PREP: 1, REUSE: 31}


def test_transition_from_normal_to_subnormal_and_zero():
    obj = lens(128)
    pdf = obj._PDF_kernel
    pdf.dataset.fill(0.0)
    pdf.cho_cov[:] = np.eye(2)
    # The deliberately edited state keeps only one contributing weight.
    pdf.weights[:] = 0.0
    pdf.weights[-1] = 1.0
    x = [37.5, 38.0, 39.0, -0.0]
    values = [pdf([v, 0.0])[0] for v in x]
    assert values[0] >= np.finfo(float).tiny > values[1] > values[2] == 0.0
    expected = [observe(ORIGINAL, obj, v, 0.0) for v in x]
    assert expected[2][1] == [(RuntimeWarning, "divide by zero encountered in log")]
    with rt.capture_dispatch() as calls, rt.accelerate_lensing_kde():
        assert [observe(getattr(obj, NAME), v, 0.0) for v in x] == expected
    assert calls == {PREP: 1, REUSE: 1, REFERENCE: 2}
