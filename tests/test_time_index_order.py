"""Order certification must be equivalent to sorting both split-date keys."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.time import Time, TimeDelta
from astropy.timeseries import BinnedTimeSeries, TimeSeries

import rastropy as r
from rastropy import _native
from rastropy.time import Time as LocalTime

FP = _native.short_stack_fp_supported()
HIT = ("time.argsort", "rust", "already ordered")


def dates(cls, n, invert=False):
    # Each even pair is separated only by residuals in a single JD ulp.
    f = np.repeat(np.arange((n + 3) // 4) * 1.0e-6, 4)[:n]
    f[2::4] += 1.0e-13
    f[3::4] += 2.0e-13
    if invert:
        f[-2:] = f[-2:][::-1]
    return cls(2454833.0, f, format="jd", scale="tdb")


def check(result, ref):
    assert type(result) is type(ref) is np.ndarray
    assert result.flags.num == ref.flags.num
    assert result.base is ref.base is None
    assert (result.dtype, result.shape, result.strides, result.tobytes()) == (
        ref.dtype,
        ref.shape,
        ref.strides,
        ref.tobytes(),
    )


@pytest.mark.parametrize("cls", [Time, LocalTime])
@pytest.mark.parametrize("n", [0, 1, 4095, 4096, 8193])
@pytest.mark.parametrize("axis", [None, -1, 0, np.int64(0)])
def test_permutation_and_inputs(cls, n, axis):
    t = dates(cls, n)
    ref = dates(Time, n).argsort(axis=axis, kind="arbitrary")
    before = (t.jd1.tobytes(), t.jd2.tobytes(), set(vars(t)))
    with r.capture_dispatch() as calls, r.accelerate_time_order() if cls is Time else nullcontext():
        out = t.argsort(axis=axis, kind="arbitrary")
    check(out, ref)
    assert before == (t.jd1.tobytes(), t.jd2.tobytes(), set(vars(t)))
    assert calls[HIT] == int(FP and n >= 4096 and type(axis) is not np.int64)
    if n:
        out[0] = -1
        assert t.argsort()[0] == 0


@pytest.mark.parametrize("cls", [TimeSeries, BinnedTimeSeries])
@pytest.mark.parametrize("clock", [Time, LocalTime])
def test_construction_and_point_lookup(cls, clock):
    def build(time):
        if cls is TimeSeries:
            return cls(time=time)
        return cls(time_bin_start=time, time_bin_size=np.ones(len(time)) * u.s)

    base = dates(Time, 8192)
    ref = build(base)
    values = dates(clock, 8192)
    with (
        r.accelerate_index_lookup(),
        r.capture_dispatch() as calls,
        r.accelerate_time_order() if clock is Time else nullcontext(),
    ):
        t = build(values)
        assert t.primary_key == ref.primary_key
        key = t.primary_key[0]
        assert t.loc_indices[[values[2], values[0]]] == ref.loc_indices[[base[2], base[0]]]
        assert t[key].info.name == key
    assert calls[HIT] == FP
    assert calls["table.time_lookup", "rust", "points"] == 2 * FP
    for c in (t, ref):
        assert type(c) is cls
        np.testing.assert_array_equal(c.indices[0].sorted_data(), np.arange(len(c)))
    assert t[key].jd1.tobytes() == ref[key].jd1.tobytes()
    assert t[key].jd2.tobytes() == ref[key].jd2.tobytes()


@pytest.mark.parametrize(
    "kind", ["invert", "masked", "subclass", "strided", "2d", "reverse", "delta", "overridden"]
)
def test_unsorted_masked_and_unsupported(kind, monkeypatch):
    class Derived(Time):
        pass

    t = dates(Derived if kind == "subclass" else Time, 8192, kind == "invert")
    if kind == "masked":
        t[37] = np.ma.masked
    elif kind == "strided":
        t = t[::2]
    elif kind == "2d":
        t = t.reshape(2, -1)
    elif kind == "reverse":
        t = t[::-1]
    elif kind == "delta":
        t = TimeDelta(t.jd2, format="jd")
    elif kind == "overridden":
        original = np.lexsort
        monkeypatch.setattr(np, "lexsort", lambda *a, **kw: original(*a, **kw))
    ref = t.argsort()
    with r.accelerate_time_order(), r.capture_dispatch() as calls:
        out = t.argsort()
    check(out, ref)
    assert not calls
    if kind == "invert":
        assert out[-1] == len(t) - 2


def test_disable_invalid_axes_and_restoration():
    original = Time.argsort
    t = dates(Time, 8192)
    with r.accelerate_time_order(), r.capture_dispatch() as calls:
        ctx = copy_context()
        retained = Time.argsort
        with r.use_backend("astropy"):
            t.argsort()
        with pytest.raises(np.exceptions.AxisError):
            t.argsort(axis=1)
        with ThreadPoolExecutor(1) as pool:
            pool.submit(ctx.run, t.argsort).result()
        Context().run(t.argsort)
        assert not calls
        with r.accelerate_time_order():
            t.argsort()
    assert calls[HIT] == FP
    assert Time.argsort is original and "argsort" not in vars(Time)
    ctx.run(retained, t)
    assert calls[HIT] == FP


def test_side_index_and_mixed_queries():
    from astropy.table import Table

    t = Table({"year": Time([2012, 2011, 2012, 2014], format="jyear"), "x": [2, 1, 3, 4]})
    t.add_index("year")
    t.add_index("x")
    with r.accelerate_index_lookup(), r.capture_dispatch() as calls:
        assert t.loc_indices[Time(2012, format="jyear")] == [0, 2]
        assert t.loc_indices.with_index("x")[4] == 3
    assert calls["table.time_lookup", "rust", "points"] == FP
