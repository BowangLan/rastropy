"""Proposed binding tests: execute only after the new native class is built.

These validate storage/domain/lifecycle behavior, not astronomical equivalence
of a future Python scope. The ERFA case obtains every matrix from original
ERFA; it does not treat native storage as an astronomy implementation.
"""

import ctypes
import gc
import sys

import erfa
import numpy as np
import pytest

from rastropy import _native


def dates(n=256, day=2461383.0, fraction=0.0):
    return np.full(n, day, dtype=np.float64), np.full(n, fraction, dtype=np.float64)


def payload(n, word=27):
    return np.full(n * 72, word, dtype=np.uint8)


def cache(**kwargs):
    # A missing new native class must fail; do not silently skip an old binary.
    return _native.Pnm06aCache(**kwargs)


@pytest.mark.parametrize("n", [3, 100, 256, 4320, 131072])
def test_exact_original_pnm06a_output_bytes_and_fresh_hit_copies(n):
    left, right = dates(n)
    left.flags.writeable = right.flags.writeable = False
    original = erfa.pnm06a(left, right)
    assert type(original) is np.ndarray
    assert original.dtype == np.dtype(np.float64) and original.shape == (n, 3, 3)
    assert original.flags.owndata and original.flags.c_contiguous
    before = left.tobytes(), right.tobytes(), original.tobytes()
    values = cache()
    assert values.probe(left, right) == (True, None)
    assert values.store(left, right, original.view(np.uint8).reshape(-1))
    eligible, first = values.probe(left.copy(), right.copy())
    assert eligible and type(first) is bytes and first == before[2]
    _, second = values.probe(left, right)
    assert first is not second and first == second
    rebuilt = np.array(np.frombuffer(first, dtype=np.float64).reshape(n, 3, 3), copy=True)
    assert rebuilt.flags.owndata and rebuilt.base is None and rebuilt.flags.writeable
    assert not np.shares_memory(rebuilt, original)
    rebuilt[0, 0, 0] = 123.0
    original[0, 0, 0] = 456.0
    assert values.probe(left, right)[1] == before[2]
    assert (left.tobytes(), right.tobytes()) == before[:2]
    assert not left.flags.writeable and not right.flags.writeable


def test_exact_keys_keep_signed_zero_and_adjacent_fraction_words_separate():
    left, right = dates()
    values = cache()
    assert values.store(left, right, payload(256, 1))
    negative = right.copy()
    negative[0] = -0.0
    assert values.probe(left, negative) == (True, None)
    assert values.store(left, negative, payload(256, 2))
    normal = right.copy()
    normal[0] = np.finfo(np.float64).tiny
    assert values.probe(left, normal) == (True, None)
    adjacent = normal.copy()
    adjacent[0] = np.nextafter(normal[0], np.inf)
    assert values.store(left, normal, payload(256, 3))
    assert values.probe(left, adjacent) == (True, None)
    assert values.probe(left, right)[1] == payload(256, 1).tobytes()
    assert values.probe(left, negative)[1] == payload(256, 2).tobytes()


def test_cache_owns_copies_of_input_keys_and_stored_payload():
    left, right = dates()
    matrix = payload(256)
    values = cache()
    assert values.store(left, right, matrix)
    left_saved, right_saved, payload_saved = left.copy(), right.copy(), matrix.tobytes()
    left.fill(2461384.0)
    right.fill(0.125)
    matrix.fill(90)
    assert values.probe(left_saved, right_saved)[1] == payload_saved
    assert values.probe(left, right) == (True, None)


@pytest.mark.parametrize("n", [0, 1, 2, 4, 99, 101, 255, 131073])
def test_unsupported_lengths_reject_without_storing(n):
    left, right = dates(n)
    values = cache()
    assert values.probe(left, right) == (False, None)
    assert not values.store(left, right, payload(n))
    assert values.stats()["entries"] == values.stats()["stores"] == 0


@pytest.mark.parametrize("part,value", [
    (0, 2415020.0), (0, 2488070.0), (0, 2461383.5),
    (0, np.inf), (0, -np.inf), (0, np.nan),
    (1, np.nextafter(0.5, np.inf)), (1, np.nextafter(-0.5, -np.inf)),
    (1, np.nextafter(0.0, 1.0)), (1, np.inf), (1, np.nan),
])
def test_bit_domain_rejects_boundaries_without_storing(part, value):
    left, right = dates()
    (left, right)[part][0] = value
    values = cache()
    before = left.tobytes(), right.tobytes()
    assert values.probe(left, right) == (False, None)
    assert not values.store(left, right, payload(256))
    assert (left.tobytes(), right.tobytes()) == before
    assert values.stats()["entries"] == values.stats()["stores"] == 0


def test_lru_probe_promotes_and_replacement_is_most_recent():
    values = cache(max_entries=2)
    a = dates(day=2461383.0)
    b = dates(day=2461384.0)
    c = dates(day=2461385.0)
    assert values.store(*a, payload(256, 1))
    assert values.store(*b, payload(256, 2))
    assert values.probe(*a)[1] == payload(256, 1).tobytes()
    assert values.store(*c, payload(256, 3))
    assert values.probe(*b) == (True, None)
    assert values.probe(*a)[1] == payload(256, 1).tobytes()
    assert values.store(*a, payload(256, 4))
    assert values.store(*b, payload(256, 2))
    assert values.probe(*c) == (True, None)
    assert values.probe(*a)[1] == payload(256, 4).tobytes()


def test_oversized_new_store_preserves_existing_entries_and_counters():
    values = cache(max_bytes=32768, max_entries=2)
    a = dates()
    assert values.store(*a, payload(256, 1))
    before = values.stats()
    large = dates(4320)
    assert not values.store(*large, payload(4320))
    assert values.stats() == before
    assert values.probe(*a)[1] == payload(256, 1).tobytes()


def test_malformed_output_raises_without_destroying_the_previous_value():
    values = cache()
    a = dates()
    assert values.store(*a, payload(256, 1))
    before = values.stats()
    with pytest.raises(ValueError, match="n\\*72"):
        values.store(*a, payload(256)[:-1])
    assert values.stats() == before
    assert values.probe(*a)[1] == payload(256, 1).tobytes()


def test_wrong_layout_or_dtype_fails_without_changing_cache_state():
    values = cache()
    left, right = dates()
    assert values.store(left, right, payload(256))
    before = values.stats()
    for invalid in [left.astype(np.float32), left.reshape(16, 16), np.tile(left, 2)[::2]]:
        with pytest.raises(TypeError):
            values.probe(invalid, right)
        with pytest.raises(TypeError):
            values.store(invalid, right, payload(256))
        assert values.stats() == before
    unaligned = np.ndarray(left.shape, dtype=np.float64,
                           buffer=np.empty(left.nbytes + 1, dtype=np.uint8), offset=1)
    unaligned[:] = left
    with pytest.raises(ValueError, match="aligned"):
        values.probe(unaligned, right)
    with pytest.raises(ValueError, match="aligned"):
        values.store(unaligned, right, payload(256))
    assert values.stats() == before


def test_clear_drops_retained_payload_and_keeps_counter_history():
    values = cache()
    a = dates()
    assert values.store(*a, payload(256))
    assert values.probe(*a)[1] is not None
    before = values.stats()
    values.clear()
    after = values.stats()
    assert after["entries"] == after["payload_bytes"] == 0
    assert after["accounted_bytes"] == after["entry_capacity_bytes"]
    assert after["stores"] == before["stores"]
    assert after["hits"] == before["hits"]
    assert values.probe(*a) == (True, None)


@pytest.mark.parametrize("kwargs", [
    {"max_bytes":32767}, {"max_bytes":134217729},
    {"max_entries":0}, {"max_entries":33},
])
def test_constructor_rejects_outside_bounded_storage_contract(kwargs):
    with pytest.raises(ValueError, match="bounded"):
        cache(**kwargs)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux/glibc FENV probe")
def test_native_key_and_byte_operations_preserve_observed_sticky_fenv_flags():
    libm = ctypes.CDLL("libm.so.6")
    libm.feclearexcept.argtypes = [ctypes.c_int]
    libm.fetestexcept.argtypes = [ctypes.c_int]
    libm.feraiseexcept.argtypes = [ctypes.c_int]
    all_except, inexact = 0x3D, 0x20
    a = dates()
    matrix = payload(256)
    values = cache()
    # Allocate/calculate every Python operand before clearing flags. These
    # finite observations do not establish every allocator, trap or platform.
    original = libm.fetestexcept(all_except)
    gc_was_enabled = gc.isenabled()
    gc.disable()
    try:
        for initial in [0, inexact]:
            libm.feclearexcept(all_except)
            if initial:
                libm.feraiseexcept(initial)
            values.probe(*a)
            assert libm.fetestexcept(all_except) == initial
            values.store(*a, matrix)
            assert libm.fetestexcept(all_except) == initial
            values.probe(*a)
            assert libm.fetestexcept(all_except) == initial
            values.clear()
            assert libm.fetestexcept(all_except) == initial
    finally:
        libm.feclearexcept(all_except)
        if original:
            libm.feraiseexcept(original)
        if gc_was_enabled:
            gc.enable()
