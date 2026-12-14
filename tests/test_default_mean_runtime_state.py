"""Selected complete opaque FENV/real-errno observations, not a universal proof."""

import ctypes
import gc

import numpy as np
import pytest
from astropy.timeseries import downsample
from astropy.utils.masked import Masked

from rastropy import _native, accelerate_binning_pipeline


class Runtime:
    def __init__(self):
        self.libm = ctypes.CDLL("libm.so.6", use_errno=False)
        libc = ctypes.CDLL(None, use_errno=False)
        for name in ("fesetround", "feclearexcept", "feraiseexcept"):
            function = getattr(self.libm, name)
            function.argtypes = [ctypes.c_int]
            function.restype = ctypes.c_int
        location = getattr(libc, "__errno_location")
        location.argtypes = []
        location.restype = ctypes.POINTER(ctypes.c_int)
        self.errno = location()

    def arm(self, flags, errno):
        assert self.libm.fesetround(0) == 0
        assert self.libm.feclearexcept(0x3D) == 0
        if flags:
            assert self.libm.feraiseexcept(flags) == 0
        self.errno.contents.value = errno
        return _native._pnm_capture_state()


@pytest.fixture
def runtime():
    if not _native._pnm_state_supported():
        pytest.skip("these state observations require the qualified ABI")
    initial = _native._pnm_capture_state()
    enabled = gc.isenabled()
    gc.disable()
    try:
        yield Runtime()
    finally:
        if enabled:
            gc.enable()
        _native._pnm_restore_state(initial)


@pytest.mark.parametrize("dtype", ["<f4", ">f4", "<f8", ">f8"])
@pytest.mark.parametrize("flags,errno", [(0, 0), (0x20, 33), (0x05, -123456)])
@pytest.mark.parametrize("masked", [False, True])
def test_default_mean_matches_recorded_full_after_state(runtime, dtype, flags, errno, masked):
    values = np.array([1.0, -1.0, 1.0 / 3.0, 7.0, -0.0, np.nan, 4.0], dtype=dtype)
    mask = [False, True, False, False, False, False, False]
    data = Masked(values, mask=mask) if masked else values
    starts = np.array([0, 3, 4, 6], dtype=np.intp)
    original, function = downsample.reduceat, downsample.nanmean_reduceat
    capture, state_key = _native._pnm_capture_state, _native._pnm_state_key
    with accelerate_binning_pipeline() as owner:
        candidate = downsample.reduceat
        # Warm both paths before arming the matched entry state. No time claim.
        original(data, starts, function)
        candidate(data, starts, function)
        accepted = owner.snapshot()["reduction_counts_delta"]["default_mean_accepted"]
        assert accepted == 1, "a reference fallback cannot establish native state parity"
        before_a = runtime.arm(flags, errno)
        expected = original(data, starts, function)
        after_a = capture()
        before_r = runtime.arm(flags, errno)
        actual = candidate(data, starts, function)
        after_r = capture()
        # Compare the entire stored ABI image and actual errno, without masking
        # fields or reducing to a preferred flag subset.
        assert state_key(before_a) == state_key(before_r)
        assert state_key(after_a) == state_key(after_r)
        assert owner.snapshot()["reduction_counts_delta"]["default_mean_accepted"] == accepted + 1
        assert actual.dtype == expected.dtype
        assert actual.tobytes() == expected.tobytes()
        if masked:
            assert actual.mask.tobytes() == expected.mask.tobytes()
    assert owner.snapshot()["restored"]
