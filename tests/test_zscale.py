"""Compare both the selected words and Astropy's final iterative contrast fit."""

import inspect
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context
from itertools import product

import numpy as np
import pytest
from astropy import units as u
from astropy.utils.masked import Masked
from astropy.visualization import ImageNormalize, ZScaleInterval
from astropy.visualization import interval as viz
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy as rt
from rastropy import _image_limits as limits
from rastropy import _native, _zscale

pytestmark = pytest.mark.skipif(
    not (limits._standard() and _native.short_stack_fp_supported()),
    reason="requires the checked Astropy and NumPy stack",
)

CODES = ("i1", "u1", "i2", "u2", "i4", "u4", "i8", "u8", "f4", "f8")
FORMATS = [endian + code for endian, code in product("<>", CODES)]
FAST = (_zscale._OP, "rust", "sample")
SLOW = (_zscale._OP, "astropy", "reference")


@pytest.fixture(autouse=True)
def bindings(monkeypatch):
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    original = ZScaleInterval.get_limits
    yield
    assert ZScaleInterval.get_limits is original


def snapshot(value):
    if type(value) is tuple:
        return tuple(map(snapshot, value))
    a = np.asarray(value)
    mask = getattr(value, "mask", None)
    return (
        type(value),
        getattr(value, "unit", None),
        a.dtype.str,
        a.shape,
        a.strides,
        a.tobytes(),
        None if mask is None else np.asarray(mask).tobytes(),
    )


def observe(call):
    with warnings.catch_warnings(record=True) as events:
        warnings.simplefilter("always")
        try:
            answer = ("ok", snapshot(call()))
        except Exception as exc:
            answer = ("error", type(exc), str(exc))
    return answer, [(e.category, str(e.message)) for e in events]


def sample_reference(z, data):
    valid = z._process_values(data)
    step = int(max(1.0, valid.size / z.n_samples))
    return valid[::step][: z.n_samples]


def compare(data, z=None, *, fast=True):
    if z is None:
        z = ZScaleInterval()
    state = vars(z).copy()
    before = snapshot(data)
    mask = getattr(data, "mask", None)
    if mask is not None:
        mask = snapshot(mask)
    expected = observe(lambda: z.get_limits(data))
    with rt.capture_dispatch() as calls, rt.accelerate_image_limits():
        actual = observe(lambda: z.get_limits(values=data))
    assert actual == expected
    assert calls[FAST] == int(fast) and calls[SLOW] == int(not fast), calls
    assert state == vars(z)
    assert snapshot(data) == before
    if mask is not None:
        assert snapshot(data.mask) == mask
    if fast:
        ref = sample_reference(z, data)
        sample = _zscale._sample(z, data, limits._PROCESS)
        assert type(sample) is np.ndarray and sample.dtype == ref.dtype
        assert sample.shape == ref.shape and sample.tobytes() == ref.tobytes()
        assert not np.shares_memory(sample, np.asarray(data))
    return actual


def pixels(dtype, count=65537):
    rng = np.random.default_rng(26092)
    dtype = np.dtype(dtype)
    if dtype.kind == "f":
        data = rng.standard_normal(count).astype(dtype)
        data[::101] = np.nan
        data[::431] = np.inf
        data[::811] = -np.inf
        data[::653] = -0.0
        data[::631] = 0.0
        return data
    return np.frombuffer(rng.bytes(dtype.itemsize * count), dtype).copy()


@pytest.mark.parametrize("dtype", FORMATS)
@pytest.mark.parametrize("mask", ("none", "numpy", "nomask", "astropy"))
def test_byte_order_masks_and_rejection(dtype, mask):
    a = pixels(dtype)
    bad = np.arange(a.size) % 107 < 27
    bad[512:1280] = True
    bad[1536:3072] = False
    if mask == "numpy":
        a = np.ma.array(a, mask=bad)
    if mask == "nomask":
        a = np.ma.array(a)
    if mask == "astropy":
        a = Masked(a, mask=bad)
    a.flags.writeable = False
    assert compare(a)[0][0] == "ok"
    assert not a.flags.writeable


@pytest.mark.parametrize("count", (65535, 65536, 65537, 65999, 66000, 66001, 129999, 130000))
@pytest.mark.parametrize("dtype", (">i2", "f4"))
def test_sampling_threshold_and_stride_changes(count, dtype):
    a = np.arange(count).astype(dtype)
    compare(a, fast=count >= 65536)


@pytest.mark.parametrize("count", (1, 2, 3, 4, 5, 16, 997, 1000, 1001, 65535, 65536))
@pytest.mark.parametrize("shape", ((4, 128, 128), (256, 256)))
def test_nonstandard_sample_size_and_dimensions(shape, count):
    a = pixels("i2", 65536).reshape(shape)
    compare(a, ZScaleInterval(n_samples=count))


@pytest.mark.parametrize("contrast", (0.0, 0.1, 0.2, 0.25, 0.4, -0.125))
@pytest.mark.parametrize("iters", (0, 1, 3, 5, 7))
def test_fit_parameters_and_original_errors(contrast, iters):
    z = ZScaleInterval(contrast=contrast, max_iterations=iters, krej=1.25, max_reject=0.1)
    (outcome, *_), _ = compare(pixels(">f4"), z)
    assert outcome == ("error" if iters == 0 else "ok")


@pytest.mark.parametrize("count", (0, 1, 2, 4, 5, 11, 511, 999, 1000, 1999, 2000, 2001, 65535))
@pytest.mark.parametrize("flavor", ("infinity", "numpy", "astropy"))
def test_very_sparse_tail_and_empty_input(count, flavor):
    a = np.arange(65536, dtype=">f8")[::-1].copy()
    masked = np.arange(a.size) < a.size - count
    if flavor == "numpy":
        a = np.ma.array(a, mask=masked)
    elif flavor == "astropy":
        a = Masked(a, mask=masked)
    else:
        a[masked] = np.inf
    (status, *details), _ = compare(a)
    assert status == ("error" if count == 0 else "ok")
    if count == 0:
        assert details[0] is IndexError


@pytest.mark.parametrize("dtype", ("<f4", ">f4", "<f8", ">f8"))
@pytest.mark.parametrize("kind", ("finite", "zeros", "bits", "denormal", "extremes"))
def test_bit_patterns_underflow_and_signed_zero(dtype, kind):
    a = np.linspace(-1024, 0, 131098).astype(dtype)
    size = a.itemsize
    words = a.view(dtype[0] + "u" + str(size))
    if kind == "bits":
        # Both signs of infinity and quiet and signaling NaNs.
        special = (
            [0x7F800000, 0x7F800001, 0x7FC01234]
            if size == 4
            else [0x7FF0000000000000, 0x7FF0000000000001, 0x7FF8000000012300]
        )
        for i, v in enumerate(special * 2):
            words[i::13] = v | ((i >= 3) << (8 * size - 1))
    if kind == "zeros":
        a[1::2] = -0.0
        a[::2] = 0.0
    if kind == "denormal":
        a[:] = np.finfo(dtype).smallest_subnormal
        a[::3] *= -1
    if kind == "extremes":
        a[:] = np.finfo(dtype).max
        a[::3] *= -1
    compare(a)


@pytest.mark.parametrize("kind", ("raw", "np", "astro"))
def test_derived_and_out_arrays(kind):
    data = pixels("f4", 65536).reshape(256, 256)
    a = data
    if kind != "raw":
        mask = np.arange(data.size).reshape(data.shape) % 323 == 9
        a = Masked(data, mask=mask) if kind == "astro" else np.ma.array(data, mask=mask)

    def trial():
        z = ZScaleInterval()
        out = np.full(data.shape, 256, dtype="f8")
        direct = z(a, clip=False)
        transformed = z(a, clip=True, out=out)
        return (direct, transformed, np.asarray(transformed is out), out)

    expected = observe(trial)
    with rt.capture_dispatch() as calls, rt.accelerate_image_limits():
        assert observe(trial) == expected
    assert calls[FAST] >= 1


def test_normalizer_lifecycle():
    pytest.importorskip("matplotlib")
    science = pixels(">f4", 65536).reshape(256, 256)
    second = science.copy()
    second[10:20] -= 5

    def trial():
        z = ZScaleInterval(contrast=0.4)
        norm = ImageNormalize(interval=z, clip=True)
        before = (norm.vmin, norm.vmax)
        assert before == (None, None)
        first = norm(science)
        initial = (norm.vmin, norm.vmax)
        other = norm(second)
        assert initial == (norm.vmin, norm.vmax)
        return initial, first.data, first.mask, other.data, other.mask

    expected = observe(trial)
    assert expected[0][0] == "ok"
    with rt.capture_dispatch() as calls, rt.accelerate_image_limits():
        assert observe(trial) == expected
    assert calls[FAST] == 1


@pytest.mark.parametrize(
    "kind",
    (
        "fortran",
        "strided",
        "dtype",
        "small",
        "subclass",
        "quantity",
        "object",
        "metadata",
        "custom",
        "mask",
        "override",
        "masked_quantity",
    ),
)
def test_nonstandard_inputs_and_bindings(kind):
    a = pixels("i2", 131072).reshape(256, 512)
    z = ZScaleInterval()
    if kind == "fortran":
        a = a.T
    elif kind == "strided":
        a = a[:, ::2]
    elif kind == "dtype":
        a = a.astype("f2")
    elif kind == "small":
        a = a[:5]
    elif kind == "subclass":

        class Custom(np.ndarray):
            pass

        a = a.view(Custom)
    elif kind == "quantity":
        a = a * u.electron
    elif kind == "object":
        a = a.astype(object)
    elif kind == "metadata":
        a = a.view(np.dtype(a.dtype, metadata={"origin": "simulation"}))
    elif kind == "custom":

        class Local(ZScaleInterval):
            pass

        z = Local()
    elif kind == "mask":
        a = np.ma.array(a, mask=np.zeros((512, 256), "bool").T)
        assert not a.mask.flags.c_contiguous
    elif kind == "override":
        z._process_values = lambda x: np.asarray([200.0])
    elif kind == "masked_quantity":
        a = Masked(a * u.electron, mask=False)
    compare(a, z, fast=False)


@pytest.mark.parametrize("n", (-1, 0, 65537, True, False, None, 3.5, "7", np.int32(42)))
def test_unexpected_sample_controls(n):
    compare(pixels("i2"), ZScaleInterval(n_samples=n), fast=False)


def test_aliases_nested_scope_thread_and_cleanup(monkeypatch):
    z = ZScaleInterval()
    before = ZScaleInterval.get_limits
    method = z.get_limits
    a = pixels(">i4")
    expected = method(a)
    with pytest.raises(RuntimeError, match="abort"), rt.capture_dispatch() as calls:
        with rt.accelerate_image_limits():
            active = ZScaleInterval.get_limits
            assert active is not before and active.__wrapped__ is before
            assert inspect.signature(method) == inspect.signature(z.get_limits)
            with rt.accelerate_image_limits():
                assert z.get_limits(a) == expected
                assert active is ZScaleInterval.get_limits
            assert method(a) == expected
            with rt.use_backend("astropy"):
                assert z.get_limits(a) == expected
            with monkeypatch.context() as m:
                m.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
                assert z.get_limits(a) == expected
            with ThreadPoolExecutor(max_workers=1) as pool:
                assert pool.submit(copy_context().run, z.get_limits, a).result() == expected
            assert Context().run(z.get_limits, a) == expected
            with np.errstate(over="raise"):
                assert z.get_limits(a) == expected
            raise RuntimeError("abort")
    assert calls[FAST] == calls[SLOW] == 1
    assert ZScaleInterval.get_limits is before
    assert active(z, a) == expected


def test_third_party_binding_survives_exit(monkeypatch):
    original = ZScaleInterval.get_limits
    with monkeypatch.context() as m:
        m.setattr(ZScaleInterval, "get_limits", original)

        def other(obj, values):
            return (4, 5)

        with rt.accelerate_image_limits():
            ZScaleInterval.get_limits = other
        assert ZScaleInterval.get_limits is other
        with rt.accelerate_image_limits():
            assert ZScaleInterval().get_limits(pixels("i2")) == (4, 5)


@pytest.mark.parametrize(
    "module,key", [(viz, "get_data_and_mask"), (np, "median"), (_native, "zscale_sample")]
)
def test_recheck_bound_methods_inside_scope(monkeypatch, module, key):
    data = pixels("u4")
    parent = getattr(module, key)
    expected = ZScaleInterval().get_limits(data)
    with rt.capture_dispatch() as hits, rt.accelerate_image_limits():
        monkeypatch.setattr(module, key, lambda *args, **kwargs: parent(*args, **kwargs))
        assert ZScaleInterval().get_limits(data) == expected
        assert hits[SLOW] == 1 and not hits[FAST]


@pytest.mark.parametrize("dtype", FORMATS)
def test_unaligned_readonly_words_and_byte_mask(dtype):
    values = pixels(dtype)
    store = np.empty(values.nbytes + 1, "u1")
    a = np.ndarray(values.size, dtype=dtype, buffer=store, offset=1)
    a[:] = values
    a.flags.writeable = False
    bad = np.zeros(a.size, dtype="bool")
    bad.view("u1")[12::130] = 33
    bad.view("u1")[0::177] = 128
    data = np.ma.array(a, mask=bad, copy=False)
    compare(data)


@settings(max_examples=85, deadline=None, derandomize=True)
@given(
    dtype=st.sampled_from(FORMATS),
    n=st.integers(65536, 100001),
    samples=st.integers(1, 2371),
    contrast=st.sampled_from((0.1, 0.2, 0.25, 0.4, 1.0)),
    percentage=st.sampled_from((0, 1, 15, 50, 91, 99, 100)),
    seed=st.integers(0, 2**32 - 1),
)
def test_generated_rank_and_result(dtype, n, samples, contrast, percentage, seed):
    rng = np.random.default_rng(seed)
    arr = np.frombuffer(rng.bytes(n * np.dtype(dtype).itemsize), dtype)
    if percentage:
        mask = rng.integers(100, size=n) < percentage
        arr = np.ma.array(arr, mask=mask, copy=False) if seed % 2 else Masked(arr, mask=mask)
    compare(arr, ZScaleInterval(n_samples=samples, contrast=contrast))


@pytest.mark.parametrize("count", (0, 1, 2, 255, 256, 257, 781, 65536))
def test_native_malformed_shapes_and_masks(count):
    raw = np.arange(count, dtype="u1")
    gather = _native.zscale_sample
    for bad in ("", "b1", "u3", "i0", "f2", "O", ">f4"):
        assert gather(raw, bad, True, 10) is None
    for bad in (0, 65537, 2**60):
        assert gather(raw, "u1", True, bad) is None
    assert gather(raw, "i1", True, 10, np.zeros(count + 1, dtype="u1")) is None
    assert gather(raw, "i1", True, 10, np.zeros(2 * count, dtype="u1")[::2]) is None or count == 1
    if not count or count % 8:
        assert gather(raw, "f8", True, 10) is None
    if count > 2:
        assert gather(raw[::2], "u1", True, 10) is None
    with pytest.raises(TypeError):
        gather(raw.astype("i1"), "i1", True, 10)
    with pytest.raises(TypeError):
        gather(raw, "i1", True, 10, np.zeros(count, "bool"))
    with pytest.raises(TypeError):
        gather(raw.reshape(1, -1), "i1", True, 10)
    with pytest.raises(OverflowError):
        gather(raw, "i1", True, -1)
    with pytest.raises(OverflowError):
        gather(raw, "i1", True, 2**256)
