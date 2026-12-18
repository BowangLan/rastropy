"""Fresh-DLL regressions for bootstrap state, decline, errors and real math.

This finite corpus is GNU x86_64 ABI evidence, not a universal state theorem.
Each child loads the actual selected extension under a fresh package name so
no earlier test or facade can warm rust-numpy's per-DLL lazy NumPy caches.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from rastropy import _native

CHILD = r"""
import ctypes
import gc
import importlib.util
import sys
import types

import numpy as np

path, dtype, case = sys.argv[1:]
parent = types.ModuleType("cold_default_mean")
parent.__path__ = []
sys.modules[parent.__name__] = parent
name = parent.__name__ + "._native"
spec = importlib.util.spec_from_file_location(name, path)
native = importlib.util.module_from_spec(spec)
sys.modules[name] = native
spec.loader.exec_module(native)
assert native.default_nanmean_prepare.__self__ is native
assert native.default_nanmean_prepare.__module__ == name
assert native._pnm_state_supported()

libc = ctypes.CDLL(None, use_errno=False)
libc.__errno_location.argtypes = []
libc.__errno_location.restype = ctypes.POINTER(ctypes.c_int)
error = libc.__errno_location()
libm = ctypes.CDLL("libm.so.6", use_errno=False)
for key in ("feclearexcept", "feraiseexcept", "fetestexcept"):
    function = getattr(libm, key)
    function.argtypes = [ctypes.c_int]
    function.restype = ctypes.c_int

width = np.dtype(dtype).itemsize
one = 0x3F800000 if width == 4 else 0x3FF0000000000000
words = np.full(130, one, dtype=dtype[0] + ("u4" if width == 4 else "u8"))
starts = np.array([0, 3, 129], dtype=np.intp)
if case == "late_invalid":
    words[-1] = 0x7F800000 if width == 4 else 0x7FF0000000000000
elif case == "inexact":
    words[0] = 0x4C800000 if width == 4 else 0x4360000000000000
    words[2] = 0
values = words.view(dtype)
if case == "bad_layout":
    values = values.reshape(2, 65)
data_before, starts_before = values.tobytes(), starts.tobytes()
expected = None if case in ("late_invalid", "bad_layout") else np.add.reduceat(values, starts)
expected_counts = np.array([3, 126, 1], dtype=np.intp)
original = native._pnm_capture_state()
gc.collect()
enabled = gc.isenabled()
gc.disable()
try:
    assert libm.feclearexcept(0x3D) == 0
    assert libm.feraiseexcept(4) == 0
    error[0] = 33
    before = native._pnm_capture_state()
    assert libm.fetestexcept(0x3D) == 4
    assert error[0] == 33
    caught = None
    result = None
    try:
        result = native.default_nanmean_prepare(values, starts)
    except ValueError as exception:
        caught = exception
    errno_after = error[0]
    flags_after = libm.fetestexcept(0x3D)
    after = native._pnm_capture_state()
finally:
    native._pnm_restore_state(original)
    if enabled:
        gc.enable()

assert errno_after == 33, (case, dtype, errno_after)
assert flags_after == (36 if case == "inexact" else 4), (case, dtype, flags_after)
if case != "inexact":
    prior, current = native._pnm_state_key(before), native._pnm_state_key(after)
    assert prior == current, (case, dtype, prior.hex(), current.hex())
assert values.tobytes() == data_before and starts.tobytes() == starts_before
if case == "bad_layout":
    assert type(caught) is ValueError and "needs rank1 C layout" in str(caught)
    assert result is None
elif case == "late_invalid":
    assert caught is None and result is None
else:
    assert caught is None and type(result) is tuple and len(result) == 3
    assert type(result[0]) is type(result[1]) is np.ndarray and result[2] is False
    assert result[0].dtype == expected.dtype and result[0].shape == expected.shape
    assert result[0].tobytes() == expected.tobytes()
    assert result[1].dtype == expected_counts.dtype and result[1].shape == expected_counts.shape
    assert result[1].tobytes() == expected_counts.tobytes()
"""


@pytest.mark.parametrize("dtype", ["<f4", ">f4", "<f8", ">f8"])
@pytest.mark.parametrize("case", ["exact", "late_invalid", "bad_layout", "inexact"])
def test_fresh_native_bootstrap_preserves_ambient_but_not_math(dtype, case):
    if not _native._pnm_state_supported():
        pytest.skip("full recorded state needs the qualified GNU x86_64 ABI")
    env = os.environ.copy()
    env["PYTHONPATH"] = ""
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            CHILD,
            str(Path(_native.__file__).resolve()),
            dtype,
            case,
        ],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")
