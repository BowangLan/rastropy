"""Behavior and dispatch of complete NDData block operations."""

import inspect
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import astropy.nddata as ref
import numpy as np
import pytest
from astropy import units as u

import rastropy
from rastropy import _native
from rastropy import nddata as fast

TYPES = (
    "?",
    "i1",
    "u1",
    "<i2",
    ">i2",
    "<u2",
    ">u2",
    ">i4",
    "<u4",
    "<i8",
    ">u8",
    "<f4",
    ">f4",
    "<f8",
    ">f8",
)
SHAPES = [
    ((41,), 5),
    ((59, 35), 2),
    ((14, 19), (3, 4)),
    ((7, 13, 17), [2, 3, 4]),
    ((6, 8, 3), (2, 2, 3)),
    ((128,), 8),
]
OPS = (np.sum, np.mean, np.nansum, np.nanmean, np.any, np.all)


def image(dtype, shape):
    rng = np.random.default_rng(227)
    t = np.dtype(dtype)
    if t.kind in "iu":
        return np.frombuffer(rng.bytes(np.prod(shape) * t.itemsize), dtype=t).reshape(shape).copy()
    if t.kind == "b":
        return rng.integers(0, 6, size=shape) > 2
    a = (rng.normal(size=shape) * rng.choice([1.0, 2**-5, 2**5], size=shape)).astype(dtype)
    a.flat[:4] = [0.0, -0.0, np.nextafter(t.type(0), t.type(1)), 1]
    return a


def state(a):
    return (
        type(a),
        a.shape,
        a.dtype.str,
        a.strides,
        a.flags.num,
        type(a.base),
        np.asarray(a).tobytes(),
    )


def evaluate(f, *args, **kwargs):
    with warnings.catch_warnings(record=True) as w, rastropy.capture_dispatch() as counts:
        warnings.simplefilter("always")
        try:
            result = f(*args, **kwargs)
        except (
            ValueError,
            TypeError,
            IndexError,
            KeyError,
            ZeroDivisionError,
            FloatingPointError,
            RuntimeError,
        ) as exc:
            outcome = (type(exc), str(exc))
        else:
            outcome = state(result)
            if isinstance(result, np.ma.MaskedArray):
                outcome += (np.ma.getmaskarray(result).tobytes(),)
            if isinstance(result, u.Quantity):
                outcome += (result.unit,)
            src = args[0] if args else kwargs["data"]
            if isinstance(src, np.ndarray):
                assert not np.shares_memory(result, src)
    return (outcome, [(x.category, str(x.message)) for x in w]), counts


def check(name, *args, native=None, **kwargs):
    a, off = evaluate(getattr(ref, name), *args, **kwargs)
    b, on = evaluate(getattr(fast, name), *args, **kwargs)
    assert not off and a == b
    if native is not None:
        assert any(k[1] == "rust" for k in on) is native
    return on


@pytest.mark.parametrize("dtype", TYPES)
@pytest.mark.parametrize("shape,size", SHAPES)
@pytest.mark.parametrize("func", OPS)
def test_reduce(dtype, shape, size, func):
    a = image(dtype, shape)
    a.flags.writeable = False
    before = state(a)
    actual = check("block_reduce", a, size, func=func, native=True)
    assert actual == {("nddata.block_reduce", "rust", func.__name__): 1}
    assert before == state(a)


@pytest.mark.parametrize("dtype", (*TYPES, ">f2", "<c8", ">c16"))
@pytest.mark.parametrize(
    "shape,size", [((3,), 5), ((3, 7), np.array([2, 3])), ((3, 4, 6), [2, 3, 1])]
)
@pytest.mark.parametrize("conserve", [True, False])
def test_replicate(dtype, shape, size, conserve):
    a = (
        image(dtype, shape)
        if np.dtype(dtype).kind != "c"
        else np.arange(np.prod(shape)).reshape(shape).astype(dtype)
    )
    before = state(a)
    native = not conserve or a.dtype.kind != "c" and a.dtype != np.dtype(">f2")
    check("block_replicate", a, size, conserve, native=native)
    assert state(a) == before


@pytest.mark.parametrize(
    "w",
    [1, 2, 3, 4, 7, 8, 9, 15, 16, 17, 63, 64, 127, 128, 129, 130, 255, 256, 1024, 8191, 8192, 8193],
)
@pytest.mark.parametrize("dtype", ["f4", ">f8"])
def test_pairwise_and_last_run(w, dtype):
    a = image(dtype, (3, w * 3 + 1))
    check("block_reduce", a, (2, w), np.sum, native=w <= 8192)
    check("block_reduce", a[:, :w].copy(), (2, w), np.mean, native=(2 * w <= 8192))
    if w > 1:
        check("block_reduce", a[:, : w + 1].copy(), (2, w), np.sum, native=False)


@pytest.mark.parametrize("op", OPS)
@pytest.mark.parametrize("dtype", ["f4", ">f4", "f8", ">f8"])
@pytest.mark.parametrize(
    "case", ["mixed", "all_missing", "infinity", "overflow", "trimmed", "negative_zero"]
)
def test_extremes(op, dtype, case):
    a = image(dtype, (37, 41))
    if case == "all_missing":
        a[0:3, :4] = np.nan
    if case == "mixed":
        a[::2, ::2] = np.nan
    if case == "infinity":
        a[0, :2] = [np.inf, -np.inf]
    if case == "overflow":
        a[:2, :2] = np.finfo(a.dtype).max
    if case == "trimmed":
        a[-1, :] = np.nan
    if case == "negative_zero":
        a[:] = -0.0
    before = state(a)
    check("block_reduce", a, (3, 4), op)
    if op is np.sum:
        for conserve in (False, True):
            check("block_replicate", a, 2, conserve)
    assert state(a) == before


@pytest.mark.parametrize("name", ["block_reduce", "block_replicate"])
@pytest.mark.parametrize(
    "size",
    [
        0,
        -1,
        (),
        [],
        [1, 2, 3],
        (2, -1),
        1.5,
        2.0,
        [0.25, 1],
        np.array([1, 2]),
        np.array([[2], [2]]),
        "bad",
        None,
    ],
)
def test_sizes(name, size):
    check(name, data=np.arange(24).reshape(4, 6), block_size=size)


@pytest.mark.parametrize("name", ["block_reduce", "block_replicate"])
def test_invalid_calls_and_unusual_inputs(name):
    f = getattr(fast, name)
    assert inspect.signature(f) == inspect.signature(getattr(ref, name))
    a = image("f8", (8, 9))
    for args, kwargs in [
        ((), {}),
        ((a,), {}),
        ((a, 2, True, False), {}),
        ((a, 2), {"x": 1}),
        ((a, 2), {"data": a}),
    ]:
        check(name, *args, **kwargs)
    for value in [
        a.T,
        a[::-1],
        a[:, ::2],
        a[:0],
        a.reshape(1, 1, 8, 9),
        np.array(2),
        a.astype("q"),
        a.astype(np.dtype("f8", metadata={"scale": 1})),
        a * u.adu,
        np.ma.masked_greater(a, 1),
    ]:
        check(name, value, 2)
    with rastropy.use_backend("astropy"):
        check(name, a, 2, native=False)
    with np.errstate(all="raise"):
        check(name, a, 2, native=False)
    with np.errstate():
        np.setbufsize(1024)
        check(name, a, 2, native=False)


@pytest.mark.parametrize("name", ["block_reduce", "block_replicate"])
@pytest.mark.parametrize("cls", [ref.NDData, ref.CCDData])
def test_nddata_state_and_warnings(name, cls):
    array = image("u2", (41, 43))
    obj = cls(
        array,
        mask=array < 40,
        meta={"origin": "detector"},
        unit=u.adu,
        uncertainty=ref.StdDevUncertainty(np.ones_like(array)),
    )
    before = state(array), state(obj.mask), state(obj.uncertainty.array), obj.meta.copy(), obj.unit
    check(name, obj, 2, native=True)
    assert before == (
        state(obj.data),
        state(obj.mask),
        state(obj.uncertainty.array),
        obj.meta,
        obj.unit,
    )


def test_callable_and_callback_failures():
    calls = []

    def custom(data, axis):
        calls.append((state(data), axis))
        raise RuntimeError("callback refused input")

    check("block_reduce", image("i2", (8, 6)), 2, custom, native=False)
    assert len(calls) == 2 and calls[0] == calls[1]

    class Block:
        def __array__(self, dtype=None, copy=None):
            calls.append(42)
            return np.array([2])

    check("block_reduce", image("i2", (8, 6)), Block(), native=False)
    assert calls[2:] == [42, 42]


def test_ownership_and_delegation(monkeypatch):
    original = (
        ref.block_reduce,
        ref.blocks.block_reduce,
        ref.block_replicate,
        ref.blocks.block_replicate,
    )
    x = image("f8", (17, 18))
    expected = ref.block_reduce(x, 2)
    with pytest.raises(RuntimeError, match="stop"):
        with rastropy.accelerate_blocks():
            call = ref.block_reduce
            assert call is ref.blocks.block_reduce and call is not original[0]

            def run():
                with rastropy.capture_dispatch() as routes:
                    assert state(call(x, 2)) == state(expected)
                return routes

            with rastropy.accelerate_blocks():
                assert run() and ref.block_reduce is call
                assert not Context().run(run)
                with ThreadPoolExecutor(1) as pool:
                    assert not pool.submit(copy_context().run, run).result()
            with rastropy.use_backend("astropy"):
                assert not run()
            raise RuntimeError("stop")
    assert not run()
    assert original == (
        ref.block_reduce,
        ref.blocks.block_reduce,
        ref.block_replicate,
        ref.blocks.block_replicate,
    )
    with monkeypatch.context() as patch:
        patch.setattr(ref, "block_reduce", original[0])
        with rastropy.accelerate_blocks():
            ref.block_reduce = np.mean
        assert ref.block_reduce is np.mean
    monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    with rastropy.accelerate_blocks():
        assert ref.block_reduce is original[0]


@pytest.mark.parametrize("copy", [False, True])
def test_native_buffer_contract(copy):
    shape = (1, 4, 4)
    block = (1, 1, 1)
    data = np.arange(16, dtype="u1" if copy else "u8")
    args = (1,) if copy else ()
    call = _native.block_expand if copy else _native.block_sum
    target = np.zeros_like(data)
    assert call(data, target, shape, block, *args)
    assert np.array_equal(target, data)
    for source, dest, s, b in [
        (data, data, shape, block),
        (data[:1], target, shape, block),
        (data, target[:-1], shape, block),
        (data, target, (1, 4, 0), block),
        (data, target, (1, 4, 4), (1, 0, 1)),
        (np.arange(32, dtype=data.dtype)[::2], target, shape, block),
        (data, target, shape, (2**63, 2, 2)),
        (data, target, (2**20, 2**20, 1), block),
    ]:
        before = state(dest)
        with pytest.raises((ValueError, TypeError, OverflowError)):
            call(source, dest, s, b, *args)
        assert state(dest) == before
    target.flags.writeable = False
    with pytest.raises((ValueError, TypeError, RuntimeError)):
        call(data, target, shape, block, *args)
