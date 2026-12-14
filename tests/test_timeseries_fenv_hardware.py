"""Root-run genuine MXCSR downsample admission regression; no reduction or build.

The GNU x86_64 fenv_t size/alignment/offsets were independently qualified in
investigation 198. This test uses real glibc capture/restore to change only
valid MXCSR rounding/DAZ/FTZ control bits, retains all trap masks, and restores
the genuine incoming opaque state before assertions. It never arms traps.
"""

import ctypes
import gc

import pytest

import rastropy._timeseries_scope as p


class Environment(ctypes.Structure):
    _fields_ = [("words", ctypes.c_uint32 * 8)]


@pytest.mark.parametrize("selected", [0x2000, 0x4000, 0x6000, 0x0040, 0x8000])
def test_real_mxcsr_nondefault_control_enters_passively_while_x87_remains_nearest(selected):
    assert p._runtime_supported() and p._NATIVE._pnm_state_supported()
    assert ctypes.sizeof(Environment) == 32 and ctypes.alignment(Environment) == 4
    assert p._numeric_policy(), "hardware regression starts from qualified default controls"
    libm = ctypes.CDLL("libm.so.6", use_errno=False)
    for name in ("fegetenv", "fesetenv"):
        function = getattr(libm, name)
        function.argtypes = [ctypes.POINTER(Environment)]
        function.restype = ctypes.c_int
    changed, observed = Environment(), Environment()
    assert libm.fegetenv(ctypes.byref(changed)) == 0
    original_slot = vars(p._downsample)["reduceat"]
    scope = p.accelerate_downsampling()
    incoming = p._NATIVE._pnm_capture_state()
    assert incoming is not None
    gc_enabled = gc.isenabled()
    gc.disable()
    set_result = read_result = None
    nearest_query = policy = installed = None
    try:
        # Preserve exception masks and sticky flags. Only choose named valid
        # controls; no arbitrary user-supplied MXCSR image is restored.
        changed.words[7] = (changed.words[7] & ~0xE040) | selected
        set_result = libm.fesetenv(ctypes.byref(changed))
        if set_result == 0:
            read_result = libm.fegetenv(ctypes.byref(observed))
            nearest_query = p._NATIVE.ephemeris_rounding_nearest()
            policy = p._numeric_policy()
            with scope:
                installed = scope.installed
    finally:
        if gc_enabled:
            gc.enable()
        p._NATIVE._pnm_restore_state(incoming)
    # Assertions happen only after restoring the incoming real environment.
    assert set_result == read_result == 0
    assert observed.words[0] & 0xFFFF == 0x037F
    assert observed.words[7] & 0xE040 == selected
    assert observed.words[7] & 0x1F80 == 0x1F80
    assert nearest_query is True  # The previous x87-only query misses this.
    assert policy is False and installed is False
    assert scope.restored and not scope.active and scope.counts["native_attempts"] == 0
    assert vars(p._downsample)["reduceat"] is original_slot
