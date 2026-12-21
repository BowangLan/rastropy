"""Explain time-series dispatch without changing what the caller observes."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context

import astropy
import numpy as np
import pytest
from astropy.stats import bayesian_blocks
from astropy.stats.bayesian_blocks import Events, PointMeasures
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import methods

import rastropy as r
from rastropy import _bls_scope, _native, _timeseries_checks
from rastropy.stats import bayesian_blocks as fast

OP = "stats.bayesian_blocks"
BLS = "BoxLeastSquares.power"


def one(calls, operation, route, prefix, n=1):
    ((observed, backend, reason),) = calls
    assert (observed, backend) == (operation, route)
    assert reason.startswith(prefix)
    assert sum(calls.values()) == n
    return reason


def observed(fn, *args, **kwargs):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            a = fn(*args, **kwargs)
        except Exception as exc:
            result = type(exc), str(exc)
        else:
            result = type(a), a.dtype, a.shape, a.strides, a.flags.num, a.tobytes()
    return result, [(item.category, str(item.message)) for item in caught]


def arguments(case):
    t = np.arange(64.0)
    x = np.full_like(t, -0.0)
    s = np.ones_like(t)
    options = {"fitness": "measures"}
    if case == "readonly":
        x.flags.writeable = False
    elif case == "prior":
        options["ncp_prior"] = -5
    elif case == "sigma":
        s[2] = np.nan
    elif case == "mismatch":
        s = s[2:]
    elif case == "shared":
        x = s
    elif case == "duplicate":
        t[1] = 0
    elif case == "list":
        t = list(t)
    elif case == "counts":
        options = {}
        x[1] = 1.5
        s = None
    elif case == "event sigma":
        options = {}
    elif case == "few":
        options = {}
        t, x, s = t[:30], None, None
    elif case == "distinct":
        options = {}
        t, x, s = np.repeat(t[:16], 4), None, None
    elif case == "gamma":
        options = {"gamma": 1.0}
        x = s = None
    elif case == "range":
        options = {}
        x = s = None
        t = np.linspace(-9e99, 9e99, len(t))
    elif case == "values":
        x[40] = 1e20
    elif case == "short":
        t, x, s = t[:1], x[:1], s[:1]
    else:
        raise AssertionError(case)
    return t, x, s, options


def run_case(case, fn):
    t, x, s, options = arguments(case)
    outcome = observed(fn, t, x, s, **options)
    after = [a.tobytes() if isinstance(a, np.ndarray) else a for a in (t, x, s)]
    return outcome, after


@pytest.mark.parametrize(
    "case,prefix",
    [
        ("readonly", "measurement storage"),
        ("prior", "prior outside"),
        ("sigma", "sigma must be finite"),
        ("mismatch", "sigma must be a real scalar"),
        ("shared", "measurement and uncertainty"),
        ("duplicate", "Astropy input validation raised"),
        ("list", "times must be a plain"),
        ("counts", "event counts need"),
        ("event sigma", "event fitness requires sigma"),
        ("few", "event fitness requires 32"),
        ("distinct", "fewer than 32 distinct"),
        ("gamma", "computed event prior"),
        ("range", "event time span"),
        ("values", "measurements must be finite"),
        ("short", "measurement fitness requires"),
    ],
)
def test_rejected_calls_report_once_and_match_state(case, prefix):
    expected = run_case(case, bayesian_blocks)
    with r.capture_dispatch(details=True) as calls:
        assert run_case(case, fast) == expected
        with r.accelerate_bayesian_blocks():
            assert run_case(case, bayesian_blocks) == expected
            assert run_case(case, fast) == expected
    one(calls, OP, "astropy", prefix, 3)


def test_direct_method_has_no_matching_hook():
    t = np.arange(12.0)
    for options, prefix in [
        (dict(fitness="invalid"), "direct acceleration requires"),
        (dict(fitness="measures", unknown=1), "unrecognized fitness"),
    ]:
        expected = observed(bayesian_blocks, t, **options)
        assert issubclass(expected[0][0], Exception)
        with r.capture_dispatch(details=True) as calls, r.accelerate_bayesian_blocks():
            assert observed(fast, t, **options) == expected
        one(calls, OP, "astropy", prefix)


def test_model_handoff_counts_final_route_and_subclass():
    t = np.arange(22.0)
    x = np.sin(t)

    class Custom(PointMeasures):
        def __repr__(self):
            raise AssertionError("the audit should never render user objects")

    custom = Custom()
    expected = observed(bayesian_blocks, t, x, fitness=custom)
    with r.capture_dispatch(details=True) as outer, r.accelerate_bayesian_blocks():
        assert observed(fast, t, x, fitness=PointMeasures()) == expected
        with r.capture_dispatch(details=True) as inner:
            assert observed(fast, t, x, fitness=custom) == expected
        one(inner, OP, "astropy", "custom measurement")
        with r.capture_dispatch() as old:
            fast([1, 2], [0, 1], fitness="measures")
        one(old, OP, "astropy", "unsupported events domain or fitness")
    one(outer, OP, "rust", "measures")


@pytest.mark.parametrize("what", ["astropy", "numpy", "backend", "environment", "fp", "bounds"])
def test_inactive_reports_a_scope_not_an_untouched_astropy_call(what, monkeypatch):
    t = np.arange(33.0)
    ref = observed(bayesian_blocks, t)
    if what == "astropy":
        monkeypatch.setattr(astropy, "__version__", "0.0")
        reason = "requires Astropy"
    elif what == "numpy":
        monkeypatch.setattr(np, "__version__", "0.0")
        reason = "requires NumPy"
    elif what == "fp":
        if _timeseries_checks.ARM64:
            monkeypatch.setattr(_native, "arm_timeseries_fp_supported", lambda: False)
            reason = "requires default ARM64"
        else:
            monkeypatch.setattr(_native, "short_stack_fp_supported", lambda: False)
            reason = "requires a compatible Linux"
    elif what == "bounds":
        # Use a forwarding replacement so the reference implementation still runs.
        original = np.argmax
        monkeypatch.setattr(np, "argmax", lambda *a, **k: original(*a, **k))
        reason = "Astropy or NumPy bindings"
    else:
        if what == "environment":
            monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        reason = "acceleration disabled"
    with r.use_backend("astropy" if what == "backend" else "auto"):
        with r.capture_dispatch(details=True) as calls, r.accelerate_bayesian_blocks():
            assert "fit" not in vars(Events)
            assert observed(bayesian_blocks, t) == ref
            with r.capture_dispatch(details=True) as direct:
                assert observed(fast, t) == ref
            assert one(direct, OP, "astropy", reason) == one(
                calls, "accelerate_bayesian_blocks", "inactive", reason
            )


def test_inactive_measures_and_stale_context(monkeypatch):
    monkeypatch.setattr(_native, "bayesian_visits", None)
    t = np.arange(68.0)
    ref = observed(bayesian_blocks, t)
    with r.capture_dispatch(details=True) as calls, r.accelerate_bayesian_blocks():
        assert "fit" in vars(Events) and "fit" not in vars(PointMeasures)
        saved = Events().fit
        ctx = copy_context()
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(ctx.run, observed, saved, t).result() == ref
    assert ctx.run(observed, saved, t) == ref
    one(calls, "accelerate_bayesian_blocks.measures", "inactive", "measurement kernel")


def test_exception_restores_outer_capture_and_error_mode():
    t = np.arange(4.0)
    with r.capture_dispatch(details=True) as outer, r.accelerate_bayesian_blocks():
        with pytest.raises(TypeError, match="bool"), r.capture_dispatch(details=1):
            pytest.fail()
        with pytest.raises(ValueError), r.capture_dispatch() as legacy:
            fast(t, np.ones(6))
        one(legacy, OP, "astropy", "unsupported events domain")
        with np.errstate(over="raise"):
            fast(t, t.copy(), fitness="measures")
    one(outer, OP, "astropy", "requires the default NumPy")


def transit(n=64):
    t = np.linspace(0.0, 10, n)
    return BoxLeastSquares(t, np.cos(t))


@pytest.mark.parametrize(
    "n,p,d,oversample,prefix",
    [
        (31, 8, 1, 4, "BLS requires 32"),
        (32, 7, 1, 4, "BLS requires at least 8"),
        (33, 9, 33, 4, "BLS requires 1 to 32"),
        (32, 8, 32, 65, "oversample must"),
    ],
)
def test_transit_decision(n, p, d, oversample, prefix):
    obj = transit(n)
    args = np.linspace(1, 2, p), np.linspace(0.08, 0.25, d)
    expected = obj.power(*args, oversample=oversample)
    with r.accelerate_transit_search() as scope:
        with r.capture_dispatch(details=True) as calls:
            actual = obj.power(*args, oversample=oversample)
        one(calls, BLS, "astropy", prefix)
        with r.capture_dispatch() as old:
            obj.power(*args, oversample=oversample)
        one(old, BLS, "astropy", "reference BLS")
    assert scope.restored and (scope.accepted, scope.declined) == (0, 2)
    assert actual.keys() == expected.keys()
    for field in expected:
        if type(expected[field]) is str:
            assert actual[field] == expected[field]
        else:
            assert actual[field].tobytes() == expected[field].tobytes()


def test_native_decline_is_reported_once_for_the_whole_search(monkeypatch):
    monkeypatch.setattr(_bls_scope, "_CHUNK", 8)
    obj = transit()
    periods = np.r_[np.linspace(1, 2, 16), 12501.0]
    ref = obj.power(periods, 0.125)
    with r.capture_dispatch(details=True) as calls, r.accelerate_transit_search() as scope:
        result = obj.power(periods, 0.125)
    assert result.power.tobytes() == ref.power.tobytes()
    one(calls, BLS, "astropy", "BLS numeric")
    assert (scope.accepted, scope.declined, scope.last_workers) == (0, 1, 0)


def test_transit_replacement_slow_method_and_disabled(monkeypatch):
    obj = transit()
    args = np.linspace(1, 2, 10), 0.2
    expected = obj.power(*args).power.tobytes()
    original = methods.bls_impl
    with r.accelerate_transit_search(workers=1) as scope:
        with r.capture_dispatch(details=True) as calls:
            obj.power(*args, method="slow")
        assert not calls
        with r.capture_dispatch(details=True) as calls, r.use_backend("astropy"):
            assert obj.power(*args).power.tobytes() == expected
        one(calls, BLS, "astropy", "acceleration disabled")
        with r.capture_dispatch(details=True) as calls, monkeypatch.context() as change:
            change.setattr(_native, "bls_likelihood", None)
            assert obj.power(*args).power.tobytes() == expected
        one(calls, BLS, "astropy", "BLS kernel or Astropy bindings")
        with r.capture_dispatch(details=True) as calls:
            assert obj.power(*args).power.tobytes() == expected
        one(calls, BLS, "rust", "fast likelihood")
    assert (scope.accepted, scope.declined) == (1, 2) and methods.bls_impl is original


def test_prepared_bls_argument_guards():
    t = np.arange(32.0)
    args = [t, t, t, t, t, 4, True]
    assert _bls_scope._input_issue(args) is None
    for index, replacement, reason in [
        (2, t.astype(np.float32), "prepared inverse variances must be a plain"),
        (3, t[::2], "prepared periods must be contiguous"),
        (0, t.reshape(2, 16), "prepared times must be a plain"),
        (4, t.view(np.dtype(float, metadata={"x": True})), "prepared durations must be a plain"),
        (2, t[:15], "observations and inverse"),
        (6, 1, "unsupported call"),
    ]:
        changed = args.copy()
        changed[index] = replacement
        assert _bls_scope._input_issue(changed).startswith(reason)
