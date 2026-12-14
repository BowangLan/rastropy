"""Late unsupported words must decline before an otherwise inexact early sum.

These finite observations retain full captured images; asynchronous metadata
variation is not filtered and remains an unresolved equivalence obligation.
"""

import ctypes
import gc

import numpy as np
import pytest

from rastropy import _native


@pytest.fixture
def environment():
    if not _native._pnm_state_supported():
        pytest.skip("full recorded state needs the qualified ABI")
    libm = ctypes.CDLL("libm.so.6", use_errno=False)
    for name in ("feclearexcept", "feraiseexcept"):
        fn = getattr(libm, name)
        fn.argtypes, fn.restype = [ctypes.c_int], ctypes.c_int
    libc = ctypes.CDLL(None, use_errno=False)
    location = getattr(libc, "__errno_location")
    location.argtypes, location.restype = [], ctypes.POINTER(ctypes.c_int)
    error = location()
    initial = _native._pnm_capture_state()
    enabled = gc.isenabled()
    gc.disable()

    def arm():
        codes = (libm.feclearexcept(0x3D), libm.feraiseexcept(0x04))
        error.contents.value = 33
        return codes, _native._pnm_capture_state()

    try:
        yield arm
    finally:
        _native._pnm_restore_state(initial)
        if enabled:
            gc.enable()


def inputs(dtype, invalid=None, masked=False):
    width = np.dtype(dtype).itemsize
    words = np.full(
        130,
        0x3F800000 if width == 4 else 0x3FF0000000000000,
        dtype=dtype[0] + ("u4" if width == 4 else "u8"),
    )
    # first + pairwise([1,0]) is inexact in both input precisions.
    words[0] = 0x4C800000 if width == 4 else 0x4360000000000000
    words[2] = 0
    if invalid is not None:
        words[-1] = invalid
    values = words.view(dtype)
    mask = np.zeros(130, dtype=bool) if masked else None
    if mask is not None:
        mask[-1] = True
    return values, np.array([0, 3, 129], dtype=np.intp), mask


def observe(arm, values, starts, mask):
    codes, before = arm()
    try:
        result = _native.default_nanmean_prepare(values, starts, mask=mask)
        after = _native._pnm_capture_state()
    finally:
        _native._pnm_restore_state(before)
    return codes, before, after, result


@pytest.mark.parametrize("dtype", ["<f4", ">f4", "<f8", ">f8"])
@pytest.mark.parametrize("masked", [False, True])
def test_early_segment_is_a_real_inexact_control(environment, dtype, masked):
    values, starts, mask = inputs(dtype, masked=masked)
    _native.default_nanmean_prepare(values, starts, mask=mask)  # Warm before arming.
    codes, _, after, result = observe(environment, values, starts, mask)
    assert codes == (0, 0) and result is not None
    image = _native._pnm_state_key(after)
    assert int.from_bytes(image[38:42], "little") & 0x20  # Actual SSE FE_INEXACT.


@pytest.mark.parametrize("dtype", ["<f4", ">f4", "<f8", ">f8"])
@pytest.mark.parametrize("masked", [False, True])
@pytest.mark.parametrize("kind", ["subnormal", "inf", "snan", "magnitude"])
@pytest.mark.parametrize("negative", [False, True])
def test_late_bad_word_declines_without_early_arithmetic(
    environment, dtype, masked, kind, negative
):
    width = np.dtype(dtype).itemsize
    if width == 4:
        word = {
            "subnormal": 1,
            "inf": 0x7F800000,
            "snan": 0x7F800001,
            "magnitude": np.float32(1e30).view(np.uint32).item() + 1,
        }[kind]
        word |= 0x80000000 if negative else 0
    else:
        word = {
            "subnormal": 1,
            "inf": 0x7FF0000000000000,
            "snan": 0x7FF0000000000001,
            "magnitude": np.float64(1e100).view(np.uint64).item() + 1,
        }[kind]
        word |= 0x8000000000000000 if negative else 0
    values, starts, mask = inputs(dtype, word, masked)
    warm, _, warm_mask = inputs(dtype, masked=masked)
    _native.default_nanmean_prepare(warm, starts, mask=warm_mask)
    codes, before, after, result = observe(environment, values, starts, mask)
    assert codes == (0, 0) and result is None
    assert _native._pnm_state_key(after) == _native._pnm_state_key(before)


@pytest.mark.parametrize("dtype", ["<f4", ">f4", "<f8", ">f8"])
@pytest.mark.parametrize("bad", [2, 128, 255])
def test_late_noncanonical_mask_declines_before_any_sum(environment, dtype, bad):
    values, starts, mask = inputs(dtype, masked=True)
    _native.default_nanmean_prepare(values, starts, mask=mask)
    mask.view(np.uint8)[-1] = bad
    codes, before, after, result = observe(environment, values, starts, mask)
    assert codes == (0, 0) and result is None
    assert _native._pnm_state_key(after) == _native._pnm_state_key(before)
