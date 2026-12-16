"""Parity with the installed Astropy time implementation, including its rounding."""

import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import astropy
import erfa
import numpy as np
import pytest
from astropy.time import Time, TimeDelta, core, formats, utils

import rastropy as rt
from rastropy import _native

SPLIT = utils.day_frac
MODULES = (utils, core, formats)
ON = (
    sys.version_info[:2] == (3, 12)
    and astropy.__version__ == "7.2.4"
    and erfa.__version__ == "2.0.1.5"
    and erfa.version.erfa_version == "2.0.1"
    and np.__version__ == "2.5.5"
    and _native.short_stack_fp_supported()
)


def array(a):
    if not isinstance(a, np.ndarray | np.generic):
        return type(a), repr(a)
    return type(a), a.dtype.str, a.shape, a.strides, a.flags.num, type(a.base), a.tobytes()


def observe(fn):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            result = fn()
        except Exception as exc:
            result = type(exc), str(exc), type(exc.__cause__)
    return result, [(w.category, str(w.message)) for w in seen]


def compare(a, b, factor=None, divisor=None, *, route=None, enabled=True):
    args = a, b, factor, divisor

    def run():
        first, second = utils.day_frac(*args)
        parts = [first, second]
        return (
            tuple(map(array, parts)),
            np.shares_memory(first, second),
            [np.shares_memory(x, y) for x in parts for y in args if type(y) is np.ndarray],
        )

    before = tuple(map(array, args))
    ref = observe(run)
    assert before == tuple(map(array, args))
    with rt.capture_dispatch() as log, rt.accelerate_time_scales():
        got = observe(run)
    assert before == tuple(map(array, args))
    assert got == ref
    assert all(m.day_frac is SPLIT for m in MODULES)
    if route is None or not ON or not enabled:
        assert not log
    else:
        op = "multiply" if factor is not None else "divide" if divisor is not None else "add"
        assert log == {("time.day_" + route, "rust", op): 1}
        assert not got[0][1] and not any(got[0][2])


@pytest.mark.parametrize("cast", [float, np.float64, np.asarray])
@pytest.mark.parametrize("other", [float, np.float64, np.asarray])
@pytest.mark.parametrize("op", ["add", "multiply", "divide"])
def test_zero_dimension_and_signed_zeros(cast, other, op):
    for x, y in [
        (-0.0, -0.0),
        (0.0, -0.0),
        (1.0, 2.0**-54),
        (2454833.0, -0.5),
        (-1.0, -(2.0**-53)),
    ]:
        for scale in (1.1, -2.75, 86400.0):
            compare(
                cast(x),
                other(y),
                other(scale) if op == "multiply" else None,
                cast(scale) if op == "divide" else None,
                route="scalar",
            )


@pytest.mark.parametrize("n", [1, 2, 17, 257, 4095, 4096, 64001])
@pytest.mark.parametrize("divide", [True, False])
def test_scaling_vectors(n, divide):
    rng = np.random.default_rng(923 + n)
    a = rng.uniform(-2e7, 2e7, n)
    b = rng.uniform(-0.51, 0.51, n)
    scales = rng.uniform(0.125, 86400.0, n)
    scales[::2] *= -1
    a.setflags(write=False)
    for x, y, s in [
        (a, b, scales),
        (a, b, np.float64(-1.123)),
        (a, 0.0, scales),
        (0.5, np.float64(0.0), scales),
    ]:
        compare(x, y, None if divide else s, s if divide else None, route="array")


@pytest.mark.parametrize("op", ["add", "multiply", "divide"])
def test_broadcast(op):
    rng = np.random.default_rng(1123)
    for shape in [
        ((7, 1), (11,), (7, 11)),
        ((1, 3, 1), (5, 1, 1), (7,)),
        ((2, 1, 1, 1, 1, 1), (2, 3), (1, 1, 3)),
    ]:
        a, b, z = [rng.uniform(-4.0, 4.0, s) for s in shape]
        compare(a, b, z if op == "multiply" else None, z if op == "divide" else None, route="array")


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_ties_limits_and_split_factor(sign):
    x = np.arange(-128.0, 129.0) + 0.5
    for a in [x, np.nextafter(x, -np.inf), np.nextafter(x, np.inf)]:
        for y in (0.0, 2.0**-54, 2.0**-53, 2.0**-48):
            compare(a, sign * y, route="array")
            compare(2 * a, sign * y, divisor=sign * 2.0, route="array")
    for f in [0.0, 2.0**-40, np.nextafter(2.0**40, 0.0), 1.0 / 86400, 365.25]:
        compare(np.array([-0.0, 1.0, -0.5]), 0.0, factor=sign * f, route="array")
        if f:
            compare(np.array([-0.0, 1.0, -0.5]), 0.0, divisor=sign * f, route="array")


@pytest.mark.parametrize("bad", [np.nan, -np.inf, np.inf, 2.0**43, 2.0**-201, 5e-324])
def test_decline_entire_broadcast(bad):
    a = np.array([1.0, 2.0, bad])
    compare(a, 0.0, factor=1.2)
    compare(1.0, a, divisor=-0.3)
    compare(1.0, 0.0, factor=a)
    compare(0.0, 1.0, divisor=a)


def test_delegations_and_failures():
    a = np.arange(7.0, dtype="f8")
    for x in (
        a[::-1],
        a.astype("f4"),
        a.astype(">f8"),
        np.ma.array(a, mask=a < 1),
        a[:0],
        np.zeros((1,) * 7),
        a.view(np.dtype("f8", metadata={"tag": 1})),
    ):
        compare(x, 0.0, divisor=2.5)
    for z in [
        0.0,
        -0.0,
        np.nextafter(2.0**-40, 0.0),
        2.0**40,
        np.array([1.0, 0.0, 2.0, 1.0, 1.0, 1.0, 1.0]),
    ]:
        compare(a, 0.0, divisor=z)
    compare(np.array([2.0**30]), 0.0, factor=2.0**14)
    compare(a, a[:-1])
    compare(a, a, divisor=a[:-1])
    compare(a, 0.0, factor=1.0, divisor=5.0)
    with np.errstate(all="raise"):
        compare(a, 0.0, divisor=0.0)
        compare(a, a, divisor=2.0)
    with rt.use_backend("astropy"):
        compare(a, a, factor=2.5, enabled=False)
    # Oversize broadcast rejected before any expanded result allocation.
    assert _native.day_scaled(np.zeros((8193, 1)), np.zeros(8192), np.asarray(1.0), 1) is None


def test_live_helpers_and_numpy_policy(monkeypatch):
    old = utils.two_product
    seen = []

    def observed(a, b):
        seen.append(True)
        return old(a, b)

    with rt.accelerate_time_scales(), rt.capture_dispatch() as calls:
        monkeypatch.setattr(utils, "two_product", observed)
        utils.day_frac(1.0, 0.0, factor=0.5)
        assert seen == [True] and not calls
    monkeypatch.undo()
    monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "true")
    compare(1.0, 0.0, factor=0.5)


def test_context_ownership():
    def run():
        with rt.capture_dispatch() as calls:
            result = utils.day_frac(1.0, 2.0**-54, divisor=2.0)
            assert result == (0.0, 0.5)
        return calls

    with pytest.raises(RuntimeError, match="stop"), rt.accelerate_time_scales():
        old = utils.day_frac
        context = copy_context()
        with rt.accelerate_time_scales():
            assert bool(run()) == ON
            assert not Context().run(run)
            with ThreadPoolExecutor(1) as pool:
                assert not pool.submit(context.run, run).result()
        raise RuntimeError("stop")
    with rt.capture_dispatch() as log:
        assert context.run(old, 3.0, 0.0) == (3.0, 0.0)
    assert not log and all(m.day_frac is SPLIT for m in MODULES)


@pytest.mark.parametrize("scale", [None, "tai", "tt", "tdb", "tcg", "tcb"])
def test_public_delta_lifetime_and_replicas(scale):
    def execute(use_scope):
        with (
            rt.capture_dispatch() as calls,
            rt.accelerate_time_scales() if use_scope else nullcontext(),
        ):
            x = TimeDelta(np.linspace(-1e6, 1e6, 17), format="sec", scale=scale, precision=7)
            y = x * np.array([1.0, -0.5, 0.1])[:, None]
            z = y / 365.25
            anchor = Time(2454833.0, format="jd", scale=scale or "tt")
            dates = anchor + z
            answer = []
            for t in (x, y, z, dates):
                first = t.to_value(t.format)
                second = t.to_value(t.format)
                answer.append(
                    (
                        type(t),
                        type(t._time),
                        t.scale,
                        t.format,
                        t.precision,
                        t.writeable,
                        t.in_subfmt,
                        t.out_subfmt,
                        array(t.jd1),
                        array(t.jd2),
                        array(first),
                        first is second,
                        list(t.cache["format"]),
                    )
                )
            z[0, 0] = z[-1, -1]
            answer.extend([array(z.jd2), array(z.sec), array(y.jd2), array(dates.jd2)])
        return answer, calls

    expected, base = execute(False)
    actual, calls = execute(True)
    assert actual == expected and not base
    if ON:
        assert calls["time.day_array", "rust", "multiply"] == 1
        assert calls["time.day_array", "rust", "divide"] >= 1
