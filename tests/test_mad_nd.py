"""Prospective ND183 differential gates; no actual pass is claimed by this source."""

import subprocess
import sys
import weakref

import numpy as np
import pytest
from astropy import stats as reference
from test_mad_output_state import assert_output_state
from test_mad_status174 import (
    MAX_BITS,
    MIN_BITS,
    PACKAGE_PARENT,
    ArraySubclass,
    encode,
    input_state,
    observe,
    seeded,
    snapshot,
    values,
)
from test_mad_status174 import (
    baseline as baseline,
)

from rastropy import capture_dispatch, use_backend
from rastropy import stats as public
from rastropy.stats import _mad_status174 as candidate

SHAPES = (
    (16, 16),
    (17, 17),
    (4, 4, 16),
    (3, 3, 29),
    (2, 2, 4, 16),
    (1, 256),
    (256, 1),
    (1, 1, 257, 1),
)
NAMES = ("median_absolute_deviation", "mad_std")


def shaped(kind, shape):
    # Fixture preparation is outside every measured FP observation.
    return np.resize(values(kind), int(np.prod(shape))).reshape(shape)


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("kind", ["zero", "fractions", "signed_zero", "dynamic"])
@pytest.mark.parametrize("seed", [0, 32, 63])
@pytest.mark.parametrize("name", NAMES)
def test_nd_first_repeat_values_status_and_inputs(shape, kind, seed, name, baseline):
    a, b = shaped(kind, shape), shaped(kind, shape)
    before_a, before_b = input_state(a), input_state(b)
    for _ in range(2):
        assert observe(getattr(public, name), b, baseline, seed) == observe(
            getattr(reference, name), a, baseline, seed
        )
    assert input_state(a) == before_a and input_state(b) == before_b


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("layout", ["owned", "readonly", "offset_C_view"])
@pytest.mark.parametrize("name", NAMES)
def test_nd_native_view_and_scalar_storage_separate_from_status(
    shape, layout, name, baseline, monkeypatch
):
    data = shaped("fractions", shape).copy()
    owner = data
    if layout == "offset_C_view":
        owner = np.zeros(data.size + 2)
        owner[1:-1] = data.reshape(-1)
        data = owner[1:-1].reshape(shape)
    if layout == "readonly":
        data.flags.writeable = False
    before, owner_before = input_state(data), input_state(owner)
    calls, views = [], []
    original = candidate._native_mad

    def tracked(flat):
        assert type(flat) is np.ndarray and flat is not data and flat.ndim == 1
        assert flat.shape == (data.size,) and flat.strides == (8,)
        assert flat.dtype is data.dtype and not flat.flags.owndata
        assert flat.flags.writeable == data.flags.writeable
        assert np.shares_memory(flat, data)
        assert flat.__array_interface__["data"][0] == data.__array_interface__["data"][0]
        assert flat.tobytes() == data.tobytes(order="C")
        views.append(weakref.ref(flat))
        calls.append(True)
        return original(flat)

    monkeypatch.setattr(candidate, "_native_mad", tracked)
    with capture_dispatch() as dispatch:
        actual = getattr(public, name)(data)
    expected = getattr(reference, name)(data)
    assert len(calls) == 1 and views[0]() is None
    assert dispatch == {("stats." + name, "rust", ""): 1}
    assert_output_state(actual, expected, data)
    assert input_state(data) == before and input_state(owner) == owner_before


@pytest.mark.parametrize("kind", ["inexact_subtraction", "inexact_center", "inexact_final"])
@pytest.mark.parametrize("seed", [0, 1, 2, 4, 8, 16, 32, 63])
@pytest.mark.parametrize("name", NAMES)
def test_exact_original_witness_sequence_is_preserved_in_nd(kind, seed, name, baseline):
    a = values(kind).reshape(1, -1)
    b = values(kind).reshape(1, -1)
    assert observe(getattr(public, name), b, baseline, seed) == observe(
        getattr(reference, name), a, baseline, seed
    )


@pytest.mark.parametrize("shape", [(16, 16), (1, 1, 257, 1)])
@pytest.mark.parametrize(
    "bits,admitted",
    [
        (0, True),
        (1 << 63, True),
        (MIN_BITS - 1, False),
        (MIN_BITS, True),
        (MIN_BITS + 1, True),
        (MAX_BITS - 1, True),
        (MAX_BITS, True),
        (MAX_BITS + 1, False),
        (1, False),
        (0x7FF0000000000000, False),
        (0x7FF8000000000001, False),
        (0x7FF0000000000001, False),
    ],
)
def test_nd_range_neighbors_and_nonfinite_whole_decline(
    shape, bits, admitted, baseline, monkeypatch
):
    count = int(np.prod(shape))
    data = np.full(count, bits, dtype=np.uint64).view(np.float64).reshape(shape)
    before = input_state(data)
    prepared = candidate._prepare_native_values(data, None, None, False)
    assert (prepared is not None) is admitted
    calls = []
    original = candidate._native_mad

    def tracked(flat):
        assert admitted, "declined representation reached native"
        calls.append(True)
        return original(flat)

    monkeypatch.setattr(candidate, "_native_mad", tracked)
    with capture_dispatch() as dispatch:
        actual = public.median_absolute_deviation(data)
    expected = reference.median_absolute_deviation(data)
    assert encode(actual) == encode(expected)
    assert len(calls) == int(admitted)
    route = ("rust", "") if admitted else ("astropy", "unsupported domain or disabled")
    assert dispatch == {("stats.median_absolute_deviation", *route): 1}
    # No route observer surrounds these separate exact status/warning checks.
    monkeypatch.setattr(candidate, "_native_mad", original)
    for seed in (0, 63):
        assert observe(public.median_absolute_deviation, data, baseline, seed) == observe(
            reference.median_absolute_deviation, data, baseline, seed
        )
    assert input_state(data) == before


@pytest.mark.parametrize(
    "kind",
    [
        "F_only",
        "column_stride",
        "negative_stride",
        "metadata",
        "masked",
        "subclass",
        "float32",
        "byteorder",
        "unaligned",
        "small",
        "empty",
        "five_dimensions",
        "axis",
        "nan_mode",
        "custom_func",
        "invalid_func",
    ],
)
@pytest.mark.parametrize("name", NAMES)
def test_nd_unsupported_storage_options_errors_and_state(kind, name, baseline, monkeypatch):
    kwargs = {}
    data = np.arange(512.0).reshape(16, 32)
    if kind == "F_only":
        data = np.asfortranarray(data)
        assert not data.flags.c_contiguous
    elif kind == "column_stride":
        data = data[:, ::2]
    elif kind == "negative_stride":
        data = data[::-1]
    elif kind == "metadata":
        data = np.zeros((16, 32), dtype=np.dtype("f8", metadata={"tag": 183}))
    elif kind == "masked":
        data = np.ma.array(data, mask=np.zeros_like(data, dtype=bool))
        data.mask[0, 0] = True
    elif kind == "subclass":
        data = data.view(ArraySubclass)
    elif kind == "float32":
        data = data.astype(np.float32)
    elif kind == "byteorder":
        data = data.astype(">f8" if np.little_endian else "<f8")
    elif kind == "unaligned":
        data = np.ndarray((16, 32), dtype="f8", buffer=bytearray(512 * 8 + 1), offset=1)
        data.fill(0.0)
    elif kind == "small":
        data = np.zeros((15, 17))
    elif kind == "empty":
        data = np.empty((0, 32))
    elif kind == "five_dimensions":
        data = data.reshape(2, 2, 2, 2, 32)
    elif kind == "axis":
        # Explicit non-global routes remain existing product behavior. This
        # test isolates the new helper: public axis routes can still use Rust.
        kwargs = {"axis": 0}
    elif kind == "nan_mode":
        kwargs = {"ignore_nan": True}
    elif kind == "custom_func":
        kwargs = {"func": np.mean}
    elif kind == "invalid_func":
        kwargs = {"func": object()}
    before = input_state(data)
    monkeypatch.setattr(candidate, "_native_mad", lambda *a: pytest.fail("ND native decline"))
    assert candidate.try_native_mad(data, **kwargs) is None
    actual = observe(getattr(public, name), data, baseline, 63, kwargs)
    expected = observe(getattr(reference, name), data, baseline, 63, kwargs)
    if kind == "axis":
        # Existing non-global arithmetic/status is not widened by ND183.
        # Preserve value/error/warning checks without inventing a new FP claim.
        assert (actual[0], actual[3]) == (expected[0], expected[3])
    else:
        assert actual == expected
    assert input_state(data) == before


@pytest.mark.parametrize("control", ["downward", "towardzero", "FTZ", "DAZ", "x87_precision"])
@pytest.mark.parametrize("name", NAMES)
def test_nd_nondefault_hardware_controls_preserved(control, name, baseline, monkeypatch):
    raw = bytearray(seeded(baseline, 0))
    cw, mx = int.from_bytes(raw[:2], "little"), int.from_bytes(raw[28:32], "little")
    if control in ["downward", "towardzero"]:
        mode = 0x0400 if control == "downward" else 0x0C00
        cw, mx = (cw & ~0x0C00) | mode, (mx & ~0x6000) | (mode << 3)
    if control == "FTZ":
        mx |= 0x8000
    if control == "DAZ":
        mx |= 0x0040
    if control == "x87_precision":
        cw &= ~0x0300
    raw[:2], raw[28:32] = cw.to_bytes(2, "little"), mx.to_bytes(4, "little")
    changed = bytes(raw)
    monkeypatch.setattr(candidate, "_native_mad", lambda *a: pytest.fail("ND controls"))
    a, b = np.zeros((16, 32)), np.zeros((16, 32))
    assert observe(getattr(public, name), b, changed) == observe(
        getattr(reference, name), a, changed
    )


@pytest.mark.parametrize("control", ["policy", "callback", "buffer", "backend", "disable"])
@pytest.mark.parametrize("name", NAMES)
def test_nd_numpy_backend_policy_whole_fallback(control, name, baseline, monkeypatch):
    old_errors, old_callback, old_buffer = np.geterr(), np.geterrcall(), np.getbufsize()
    data = np.zeros((16, 32))
    before = input_state(data)
    monkeypatch.setattr(candidate, "_native_mad", lambda *a: pytest.fail("ND policy"))
    try:
        if control == "policy":
            np.seterr(over="raise")
        elif control == "callback":
            np.seterrcall(lambda *args: None)
        elif control == "buffer":
            np.setbufsize(16384)
        elif control == "disable":
            monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        with use_backend("astropy" if control == "backend" else "auto"):
            with capture_dispatch() as dispatch:
                actual = getattr(public, name)(data)
        assert encode(actual) == encode(getattr(reference, name)(data))
        assert dispatch == {("stats." + name, "astropy", "unsupported domain or disabled"): 1}
    finally:
        np.seterr(**old_errors)
        np.seterrcall(old_callback)
        np.setbufsize(old_buffer)
    assert input_state(data) == before


@pytest.mark.parametrize("drift", ["reshape", "source", "mean", "native"])
def test_nd_live_binding_or_source_drift_declines(drift, baseline, monkeypatch):
    if drift == "reshape":
        monkeypatch.setattr(candidate, "_RESHAPE", lambda *a, **k: pytest.fail("foreign reshape"))
    elif drift == "source":
        monkeypatch.setattr(candidate, "_SOURCE_READY", False)
    elif drift == "mean":
        monkeypatch.setattr(np, "mean", lambda *a, **k: 7.0)
    elif drift == "native":
        monkeypatch.setattr(candidate._native, "median_absolute_deviation", lambda *a: 7.0)
    monkeypatch.setattr(candidate, "_native_mad", lambda *a: pytest.fail("ND binding drift"))
    data = np.zeros((16, 32))
    assert candidate.try_native_mad(data) is None
    assert encode(public.median_absolute_deviation(data)) == encode(
        reference.median_absolute_deviation(data)
    )


def test_old_1d_object_identity_does_not_depend_on_new_reshape_role(baseline, monkeypatch):
    data = values("fractions")
    original = candidate._native_mad
    seen = []

    def tracked(array):
        assert array is data
        seen.append(True)
        return original(array)

    monkeypatch.setattr(candidate, "_RESHAPE", lambda *a, **k: pytest.fail("1D reshape"))
    monkeypatch.setattr(candidate, "_native_mad", tracked)
    result = public.median_absolute_deviation(data)
    assert seen == [True] and encode(result) == encode(reference.median_absolute_deviation(data))


@pytest.mark.parametrize("seed", [0, 63])
def test_nonmath_flat_view_preparation_restores_prior_environment(seed, baseline):
    data = np.arange(512.0).reshape(16, 32)
    candidate._FP.restore(seeded(baseline, seed))
    before = snapshot()
    flat = candidate._prepare_native_values(data, None, None, False)
    after = snapshot()
    assert after == before
    assert type(flat) is np.ndarray and np.shares_memory(flat, data)
    assert flat.flags.writeable == data.flags.writeable


@pytest.mark.parametrize("name", NAMES)
def test_bounded_large_nd_values_and_actual_native_route(name, baseline, monkeypatch):
    data = shaped("fractions", (256, 256))
    original = candidate._native_mad
    calls = []

    def tracked(flat):
        calls.append(flat.shape)
        return original(flat)

    monkeypatch.setattr(candidate, "_native_mad", tracked)
    actual = getattr(public, name)(data)
    expected = getattr(reference, name)(data)
    assert calls == [(65536,)] and encode(actual) == encode(expected)


@pytest.mark.parametrize("seed", [0, 63])
@pytest.mark.parametrize("name", NAMES)
def test_fresh_process_first_nd_borrow_and_repeat(seed, name, baseline):
    code = r"""
import gc,sys,struct
sys.path.insert(0,sys.argv[1])
import numpy as np
from numpy._core import multiarray
from astropy import stats as reference
from rastropy.stats import _mad_status174 as c
from rastropy import stats as public
assert c._SOURCE_READY and c._FP is not None
assert vars(multiarray).get('_RUST_NUMPY_BORROW_CHECKING_API') is None
x=np.zeros((16,32))
raw=bytearray(c._FP.capture());seed=int(sys.argv[2])
raw[4:6]=((int.from_bytes(raw[4:6],'little') & ~63)|seed).to_bytes(2,'little')
raw[28:32]=((int.from_bytes(raw[28:32],'little') & ~63)|seed).to_bytes(4,'little')
base=bytes(raw)
def sample(fn):
    c._FP.restore(base)
    value=fn(x)
    after=c._FP.capture()
    words=(int.from_bytes(after[:2],'little'),int.from_bytes(after[4:6],'little'),
           int.from_bytes(after[28:32],'little'))
    return type(value),struct.pack('=d',float(value)),words
name=sys.argv[3]
was_enabled=gc.isenabled();gc.disable()
try:
    r1=sample(getattr(reference,name))
    a1=sample(getattr(public,name))
    assert vars(multiarray).get('_RUST_NUMPY_BORROW_CHECKING_API') is not None
    r2=sample(getattr(reference,name));a2=sample(getattr(public,name))
    assert a1==r1 and a2==r2
finally:
    c._FP.restore(base)
    (gc.enable if was_enabled else gc.disable)()
"""
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", code, str(PACKAGE_PARENT), str(seed), name],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
