"""Display limits, transformed pixels, state and failure behavior against Astropy."""

import inspect
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context
from itertools import product

import numpy as np
import pytest
from astropy import units as u
from astropy.visualization import (
    AsymmetricPercentileInterval as Asymmetric,
)
from astropy.visualization import (
    PercentileInterval as Percentile,
)

import rastropy as rt
from rastropy import _image_limits as limits
from rastropy import _native

pytestmark = pytest.mark.skipif(
    not (limits._standard() and _native.short_stack_fp_supported()),
    reason="requires a qualified Astropy/NumPy pair on Linux x86-64",
)
FAST = (limits._OP, "rust", "")
SLOW = (limits._OP, "astropy", "reference")
CODES = ("u1", "<i2", ">i2", "<u2", ">u2", "<f4", ">f4", "<f8", ">f8")


@pytest.fixture(autouse=True)
def restore(monkeypatch):
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    original = Asymmetric.get_limits
    initial = np.random.get_state()
    try:
        yield
    finally:
        np.random.set_state(initial)
        assert Asymmetric.get_limits is original


def bits(value):
    x = np.asarray(value)
    return type(value), x.dtype.str, x.shape, x.tobytes()


def observe(call):
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        try:
            result = call()
            result = tuple(map(bits, result)) if type(result) is tuple else bits(result)
        except Exception as exc:
            result = type(exc), str(exc)
    return result, [(w.category, str(w.message)) for w in log]


def compare(interval, data, fast=True):
    before = np.asarray(data).tobytes()
    state = np.random.get_state()
    expected = observe(lambda: interval.get_limits(data))
    after = np.random.bytes(4096)
    np.random.set_state(state)
    with rt.capture_dispatch() as calls, rt.accelerate_image_limits():
        actual = observe(lambda: interval.get_limits(values=data))
    assert actual == expected
    assert np.random.bytes(4096) == after
    assert calls[FAST] == int(fast) and calls[SLOW] == int(not fast), calls
    assert np.asarray(data).tobytes() == before
    return actual


@pytest.mark.parametrize("code", CODES)
@pytest.mark.parametrize("q", [(0, 100), (99.9, 0.01), (50.0, 50.0), (13.8, 94.7623), (0.5, 99.5)])
def test_dtype_byte_order_and_interpolated_endpoints(code, q):
    rng = np.random.default_rng(511296)
    dtype = np.dtype(code)
    if dtype.kind == "f":
        data = rng.normal(-0.25, 2.5, (197, 401)).astype(dtype)
        data.flat[1:4] = [np.inf, -np.inf, np.nan]
    else:
        info = np.iinfo(dtype)
        data = rng.integers(info.min, info.max + 1, (197, 401)).astype(dtype)
    data.flags.writeable = False
    compare(Asymmetric(*q), data)
    assert not data.flags.writeable


@pytest.mark.parametrize("code", CODES)
def test_linear_interpolation_keeps_input_subtraction_dtype(code):
    info = np.iinfo(code) if np.dtype(code).kind != "f" else np.finfo(code)
    a = np.repeat(np.array([info.min, info.max], dtype=code), 32768)
    compare(Asymmetric(50.0, np.nextafter(50.0, 100.0)), a)
    compare(Percentile(99), a[:65535], False)


@pytest.mark.parametrize("code", ["<f4", ">f8"])
def test_nonfinite_signed_zero_and_sparse_validity(code):
    a = np.full((256, 256), np.nan, dtype=code)
    compare(Percentile(99), a, False)
    a[2, 3] = 0.0
    compare(Percentile(100), a)
    a[4, 5] = 1
    a[5, 0] = -np.inf
    compare(Percentile(99), a)
    a[0, 0] = -0.0
    compare(Percentile(100), a, False)


@pytest.mark.parametrize(
    "mode",
    [
        "sample",
        "mask",
        "unit",
        "transpose",
        "slice",
        "subclass",
        "bad",
        "err",
        "other",
        "nan",
        "tiny",
        "qtype",
    ],
)
def test_reference_boundaries_and_state(mode):
    class Derived(Percentile):
        pass

    a = np.arange(131072, dtype=np.float64).reshape(256, 512)
    interval = Percentile(95)
    with np.errstate():
        if mode == "sample":
            interval.n_samples = 100
        elif mode == "mask":
            a = np.ma.array(a, mask=a < 3000)
        elif mode == "unit":
            a = a * u.adu
        elif mode == "transpose":
            a = a.T
        elif mode == "slice":
            a = a[:, ::2]
        elif mode == "subclass":
            interval = Derived(95)
        elif mode == "bad":
            interval = Asymmetric(-1, 80)
        elif mode == "err":
            np.seterr(invalid="raise")
        elif mode == "other":
            a = a.astype(np.int32)
        elif mode == "nan":
            interval = Asymmetric(np.nan, 30.0)
        elif mode == "tiny":
            a = a[:0]
        else:
            interval = Asymmetric(np.float32(5), np.float32(95))
        compare(interval, a, False)


def test_live_input_and_output_aliasing():
    a = np.linspace(-9.0, 9.0, 65536)
    interval = Percentile(83)
    before = compare(interval, a)
    a[:] = a * 2
    assert before != compare(interval, a)
    for clip in (True, False):
        expected = a.copy()
        result = interval(expected, clip=clip, out=expected)
        actual = a.copy()
        with rt.accelerate_image_limits(), rt.capture_dispatch() as hits:
            calculated = interval(actual, clip=clip, out=actual)
        assert hits[FAST] == 1
        assert (calculated is actual) == (result is expected)
        assert bits(actual) == bits(expected)
        assert bits(calculated) == bits(result)


@pytest.mark.parametrize("failure", ["integer", "readonly", "shape"])
def test_output_buffer_failure_and_recovery(failure):
    data = np.arange(65536, dtype=">u2").reshape(256, 256)
    original = bits(data)
    interval = Percentile(95)

    def exercise():
        shape = (255, 256) if failure == "shape" else data.shape
        out = np.full(shape, 17, dtype="i4" if failure == "integer" else "f4")
        out.flags.writeable = failure != "readonly"
        before = bits(out)
        error = observe(lambda: interval(data, out=out))
        assert error[0][0] is (TypeError if failure == "integer" else ValueError)
        assert bits(out) == before
        valid = np.zeros_like(data, dtype="f4")
        assert interval(data, out=valid) is valid
        assert bits(data) == original
        return error, bits(valid)

    expected = exercise()
    with rt.capture_dispatch() as calls, rt.accelerate_image_limits():
        assert exercise() == expected
    assert calls[FAST] == 2


@pytest.mark.parametrize("code", ["<f4", ">f4", "<f8", ">f8"])
def test_unaligned_subnormal_limits_and_reversed_percentiles(code):
    # A contiguous view can start on an odd byte. The ordering must work
    # down to the smallest positive and negative subnormal for each width.
    tiny = np.finfo(code).smallest_subnormal
    frame = bytearray(1 + 65536 * np.dtype(code).itemsize)
    data = np.ndarray((256, 256), buffer=frame, dtype=code, offset=1)
    data[::2] = tiny
    data[1::2] = -tiny
    data[0, :2] = [np.nan, np.inf]
    assert not data.flags.aligned
    interval = Asymmetric(100, 0)
    result, messages = compare(interval, data)
    assert not messages
    assert tuple(x[-1] for x in result) == (np.float64(tiny).tobytes(), np.float64(-tiny).tobytes())
    interval.lower_percentile = 0
    interval.upper_percentile = 100
    assert compare(interval, data)[0] == result[::-1]


def test_nesting_threads_overrides_and_exception_restoration(monkeypatch):
    a = np.arange(65536, dtype=np.uint16)
    interval = Percentile(90)
    original = interval.get_limits
    expected = original(a)
    with pytest.raises(RuntimeError), rt.capture_dispatch() as hits, rt.accelerate_image_limits():
        with rt.accelerate_image_limits():
            assert inspect.signature(interval.get_limits) == inspect.signature(original)
            assert interval.get_limits(a) == expected
            assert original(a) == expected
            with rt.use_backend("astropy"):
                assert interval.get_limits(a) == expected
            with monkeypatch.context() as m:
                m.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
                assert interval.get_limits(a) == expected
            with ThreadPoolExecutor(max_workers=1) as pool:
                assert pool.submit(copy_context().run, interval.get_limits, a).result() == expected
            assert Context().run(interval.get_limits, a) == expected
            monkeypatch.setattr(interval, "_process_values", lambda v: np.array([1.0, 1.0]))
            assert interval.get_limits(a) == (1.0, 1.0)
            raise RuntimeError
    assert hits[FAST] == hits[SLOW] == 1


def test_malformed_native_requests():
    b = np.zeros(65536, dtype=np.uint8)
    for code, q in [("f2", [0.0, 1.0]), ("u1", [-0.1, 1.0]), ("i2", [np.nan, 1.0])]:
        assert _native.image_limit_ranks(b, code, True, q) is None
    assert _native.image_limit_ranks(b[:-1], "u2", True, [0.0, 1.0]) is None
    assert _native.image_limit_ranks(b[:0], "u1", True, [0.0, 1.0]) is None
    with pytest.raises(TypeError):
        _native.image_limit_ranks(b.view(np.uint16), "u2", True, [0.0, 1.0])
    with pytest.raises(TypeError):
        _native.image_limit_ranks(b[::2], "u1", True, [0.0, 1.0])


def test_exhaustive_small_unsigned_rank_pairs():
    # The native kernel accepts short buffers even though the public scope
    # delegates those images. Include both endpoints and a repeated rank.
    checked = 0
    for n in range(1, 7):
        for pixels in product((0, 1, 255), repeat=n):
            data = np.array(pixels, dtype="u1")
            ordered = sorted(pixels)
            for q in ((0.0, 1.0), (0.5, 0.5), (0.75, 0.25), (0.99, 0.01)):
                expected = []
                for p in q:
                    pos = int((n - 1) * p)
                    expected.extend((ordered[pos], ordered[min(pos + 1, n - 1)]))
                count, brackets = _native.image_limit_ranks(data, "u1", True, q)
                assert count == n
                assert list(brackets) == expected
                checked += 1
            assert data.tobytes() == bytes(pixels)
    assert checked == 4368


@pytest.mark.parametrize("code", ["<f4", ">f8"])
def test_sparse_finite_sample_and_interpolation_boundaries(code):
    rng = np.random.default_rng(20261217)
    data = np.full(65536, np.nan, dtype=code)
    for n in [*range(1, 17), 31, 32, 33, 255, 256, 257]:
        data[:n] = rng.choice([-2.0, -0.25, 0.0, 1.0, 123.0], size=n)
        rank = 100.0 * (n // 2) / max(1, n - 1)
        compare(Asymmetric(np.nextafter(rank, 100.0), np.nextafter(rank, 0.0)), data)
        compare(Asymmetric(99.5, 0.5), data)


@pytest.mark.parametrize("n", [262143, 262144, 262145, 1048576])
@pytest.mark.parametrize("code", ["<f8", ">f8"])
def test_concentrated_float_keys(n, code):
    # One occupied high word straddles the 2 MiB compact-selection threshold.
    a = 1.0 + np.arange(n, dtype="f8") * 2.0**-48
    np.random.default_rng(17).shuffle(a)
    compare(Asymmetric(99.6, 0.9), a.astype(code))
    compare(Percentile(99), np.full(n, 42, dtype=code))


def test_random_finite_keys_and_sentinels():
    rng = np.random.default_rng(260117)
    for code in ("f4", "f8"):
        width = np.dtype(code).itemsize
        a = np.frombuffer(rng.bytes(65536 * width), dtype=code).copy()
        a[:4] = [np.nextafter(0.0, 1.0), -np.inf, np.nan, 0]
        for low, high in ((0.0, 100.0), (5.25, 95), (90.75, 20.25)):
            compare(Asymmetric(low, high), a)


@pytest.mark.parametrize("clip", [True, False])
@pytest.mark.parametrize("initial", [None, -2.0])
def test_image_normalize_callbacks_and_limit_reuse(clip, initial):
    pytest.importorskip("matplotlib")
    from astropy.visualization import ImageNormalize, SqrtStretch

    data = np.linspace(-5, 9, 65536).reshape(256, 256)

    def exercise():
        changes = []
        norm = ImageNormalize(
            interval=Percentile(95), stretch=SqrtStretch(), vmin=initial, clip=clip
        )
        norm.callbacks.connect("changed", lambda: changes.append((norm.vmin, norm.vmax)))
        norm.autoscale_None(data)
        first = norm(data)
        norm.autoscale_None(data * 10)
        second = norm(data * 10)
        norm.vmax = None
        norm.autoscale_None(data + 5)
        return changes, bits(first.data), bits(first.mask), bits(second.data), bits(second.mask)

    expected = exercise()
    with rt.capture_dispatch() as calls, rt.accelerate_image_limits():
        assert exercise() == expected
    assert len(expected[0]) == (4 if initial is None else 3)
    assert calls[FAST] == 2


def test_replacement_owner_survives_scope_exit():
    original = Asymmetric.get_limits
    data = np.arange(65536)
    interval = Percentile(90)

    def replacement(self, values):
        return (10, 20)

    try:
        with rt.accelerate_image_limits():
            retained = interval.get_limits
            Asymmetric.get_limits = replacement
            with rt.capture_dispatch() as calls:
                assert retained(data) == original(interval, data)
            assert not calls
        assert interval.get_limits(data) == (10, 20)
    finally:
        Asymmetric.get_limits = original
