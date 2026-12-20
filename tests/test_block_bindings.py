"""Check that sparse-call dispatch revalidates every live dependency and input."""

import importlib
import math
import warnings
from contextvars import copy_context

import numpy as np
import pytest
from astropy import stats
from astropy.stats import bayesian_blocks as stock

import rastropy as rt
from rastropy import _native
from rastropy.stats import _events as blocks

bb = importlib.import_module("astropy.stats.bayesian_blocks")
OP = "stats.bayesian_blocks"
RUST = (OP, "rust", "measures")
SHARED = "Astropy or NumPy bindings changed"
MEASURES = "measurement model or NumPy bindings changed"
MODEL = "validate_input fitness __init__ _fitness_args p0_prior compute_ncp_prior fit"
DEPENDENCIES = (
    (bb, "Events RegularEvents FitnessFunc bayesian_blocks np signature", SHARED),
    (stats, "Events FitnessFunc bayesian_blocks", SHARED),
    (
        bb.FitnessFunc,
        "fit validate_input _fitness_args __init__ p0_prior compute_ncp_prior",
        SHARED,
    ),
    (bb.Events, MODEL, SHARED),
    (
        np,
        "geterr array asarray unique bincount ones_like log divide multiply argmax cumsum "
        "concatenate any all max floor sum zeros_like zeros require isfinite abs",
        SHARED,
    ),
    (bb, "PointMeasures", MEASURES),
    (stats, "PointMeasures", MEASURES),
    (bb.PointMeasures, MODEL, MEASURES),
    (np, "may_share_memory", MEASURES),
    (_native, "bayesian_events", "event kernel unavailable or replaced"),
    (_native, "bayesian_measures bayesian_visits", "measurement kernel unavailable or replaced"),
)


def bindings(*, delete=False):
    for owner, fields, reason in DEPENDENCIES:
        for name in fields.split():
            if delete and name not in vars(owner):
                continue
            yield pytest.param(owner, name, reason, id=f"{owner.__name__}.{name}")


class Opaque:
    def __eq__(self, other):
        raise AssertionError("binding comparisons must use identity")

    def __call__(self, *args, **kwargs):
        raise AssertionError("a replacement must never be called by a guard")


@pytest.mark.parametrize("owner,name,reason", list(bindings()))
def test_changed_after_success_and_restored(owner, name, reason, monkeypatch):
    assert blocks._point_runtime_issue() is None
    with monkeypatch.context() as change:
        change.setattr(owner, name, Opaque())
        outcome = blocks._point_runtime_issue()
    assert outcome == reason
    assert blocks._point_runtime_issue() is None


@pytest.mark.parametrize("owner,name,reason", list(bindings(delete=True)))
def test_missing_binding(owner, name, reason, monkeypatch):
    with monkeypatch.context() as change:
        change.delattr(owner, name)
        outcome = blocks._point_runtime_issue()
    assert outcome == reason
    assert blocks._point_runtime_issue() is None


def curve():
    return np.arange(16.0), np.array([-0.0, 1.0, 0.5, -0.25] * 4), np.ones(16)


def invoke(function, **kwargs):
    t, x, s = curve()
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        try:
            output = function(t, x, s, fitness="measures", **kwargs)
        except (TypeError, ValueError, IndexError, FloatingPointError) as exc:
            result = type(exc), str(exc)
        else:
            result = (
                type(output),
                output.dtype,
                output.shape,
                output.strides,
                output.flags.num,
                type(output.base),
                output.tobytes(),
            )
    return (
        result,
        (t.tobytes(), x.tobytes(), s.tobytes()),
        [(w.category, str(w.message)) for w in log],
    )


def test_replacements_observed_once_then_restored(monkeypatch):
    expected = invoke(stock, ncp_prior=2.0)
    original = bb.PointMeasures.__init__
    calls = []

    def changed(model, *args, **kwargs):
        calls.append(dict(kwargs))
        original(model, *args, **kwargs)

    with rt.capture_dispatch(details=True) as trace, rt.accelerate_bayesian_blocks():
        assert invoke(blocks.bayesian_blocks, ncp_prior=2.0) == expected
        with monkeypatch.context() as change:
            change.setattr(bb.PointMeasures, "__init__", changed)
            assert invoke(blocks.bayesian_blocks, ncp_prior=2.0) == expected
            assert invoke(stock, ncp_prior=2.0) == expected
        assert invoke(stock, ncp_prior=2.0) == expected
    assert calls == [{"ncp_prior": 2.0}] * 2
    assert trace == {RUST: 2, (OP, "astropy", MEASURES): 2}


def test_no_cached_result_across_contexts(monkeypatch):
    expected = invoke(stock)
    with rt.capture_dispatch(details=True) as trace, rt.accelerate_bayesian_blocks():
        copied = copy_context()
        assert invoke(stock) == expected
        with rt.use_backend("astropy"):
            assert invoke(blocks.bayesian_blocks) == expected
            assert copied.run(invoke, stock) == expected
        with monkeypatch.context() as change:
            change.setenv("RASTROPY_DISABLE_ACCELERATION", "Yes")
            assert copied.run(invoke, stock) == expected
        with np.errstate(over="raise"):
            assert invoke(blocks.bayesian_blocks) == expected
        assert invoke(blocks.bayesian_blocks) == expected
    assert trace == {
        RUST: 3,
        (
            OP,
            "astropy",
            "acceleration disabled by the selected backend or RASTROPY_DISABLE_ACCELERATION",
        ): 2,
        (OP, "astropy", "requires the default NumPy floating-point error settings"): 1,
    }
    assert bb.PointMeasures.fit is bb.FitnessFunc.fit


@pytest.mark.parametrize("name", ["ncp_prior", "p0", "gamma"])
@pytest.mark.parametrize(
    "value",
    [
        -math.inf,
        math.nan,
        math.inf,
        -0.0,
        0.0,
        math.ulp(0.0),
        math.nextafter(1e-25, 0.0),
        1e-25,
        math.nextafter(1e-25, math.inf),
        math.nextafter(1.0, 0.0),
        1.0,
        math.nextafter(1.0, math.inf),
        math.nextafter(1000.0, 0.0),
        1000.0,
        math.nextafter(1000.0, math.inf),
    ],
)
def test_binary64_prior_limits(name, value):
    kw = {name: value}
    admitted = math.isfinite(value) and (
        0 < value <= 1000 if name == "ncp_prior" else 1e-25 <= value <= 1
    )
    expected = invoke(stock, **kw)
    with rt.capture_dispatch(details=True) as trace:
        assert invoke(blocks.bayesian_blocks, **kw) == expected
        with rt.accelerate_bayesian_blocks():
            assert invoke(stock, **kw) == expected
    assert trace[RUST] == 2 * int(admitted)
    assert sum(trace.values()) == 2


class Keyword(str):
    pass


@pytest.mark.parametrize(
    "kwargs",
    [
        {"bogus": 2},
        {Keyword("p0"): 0.1},
        {"gamma": None, "p0": None},
        {"p0": 1.0, "gamma": 0.5, "ncp_prior": 2.0, "bad": 0},
    ],
)
def test_unadmitted_keywords_delegate(kwargs):
    expected = invoke(stock, **kwargs)
    with rt.capture_dispatch(details=True) as trace:
        assert invoke(blocks.bayesian_blocks, **kwargs) == expected
    assert trace[RUST] == 0 and sum(trace.values()) == 1


@pytest.mark.parametrize("stride", [0, -1, 1, -4, 4, -7, 7])
@pytest.mark.parametrize("kwargs", [{"p0": 0.05}, {"ncp_prior": 2.125}])
def test_overlapping_elements_decline_before_mutation(stride, kwargs):
    def run(function):
        t, _, s = curve()
        span = abs(stride) * (len(t) - 1)
        raw = np.zeros(span + 8, dtype=np.uint8)
        x = np.ndarray(t.shape, np.float64, raw, span if stride < 0 else 0, (stride,))
        x[-1] = -0.0
        assert x.flags.writeable and not x.flags.c_contiguous
        before = raw.tobytes()
        assert _native.bayesian_visits(t, x, s, 2.125) is None
        assert raw.tobytes() == before
        with warnings.catch_warnings(record=True) as warnings_seen:
            warnings.simplefilter("always")
            answer = function(t, x, s, fitness="measures", **kwargs)
        return (
            answer.tobytes(),
            raw.tobytes(),
            [(w.category, str(w.message)) for w in warnings_seen],
        )

    expected = run(stock)
    with rt.capture_dispatch(details=True) as trace:
        assert run(blocks.bayesian_blocks) == expected
        with rt.accelerate_bayesian_blocks():
            assert run(stock) == expected
    reason = "measurement storage must be writable with nonoverlapping elements"
    assert trace == {(OP, "astropy", reason): 2}


def test_event_numpy_replacement_reaches_reference(monkeypatch):
    t = np.linspace(0.0, 10.0, 64)
    counts = np.zeros_like(t)
    counts[2:28] = 1
    calls = []

    class Stop(Exception):
        pass

    def replacement(*args, **kwargs):
        calls.append(1)
        raise Stop

    with rt.capture_dispatch(details=True) as trace, rt.accelerate_bayesian_blocks():
        with monkeypatch.context() as change:
            change.setattr(np, "any", replacement)
            with pytest.raises(Stop):
                blocks.bayesian_blocks(t, counts)
            with pytest.raises(Stop):
                stock(t, counts)
    assert calls == [1, 1]
    assert trace == {(OP, "astropy", SHARED): 2}
