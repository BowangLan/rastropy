"""Finite state checks for the Rust cache, independent of the public model guard."""

import itertools
from collections import OrderedDict

import numpy as np
import pytest
from astropy.wcs import WCS

from rastropy import _native


def reference_cases():
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [275.19583333, -16.17166667]
    w.wcs.cdelt = [-1 / 3600, 1 / 3600]
    x = np.array([[0.0, 1.0], [2.5, -1.0]])
    z = x.copy()
    z[0, 0] = -0.0
    # One synthetic key, two offset conventions and a signed-zero distinction.
    # A fourth lookup uses a different model and a different byte charge.
    cases = []
    for key, offset, a in [
        (b"A", True, x),
        (b"A", False, x),
        (b"A", False, z),
        (b"BB", False, np.vstack((x, [1.0, 4.0]))),
    ]:
        if key == b"BB":
            w.wcs.crval[0] += 1
        y = w.all_pix2world(a.copy(), 0 if offset else 1)
        assert np.isfinite(y).all()
        cases.append((key, offset, a, y, len(key) + a.nbytes + y.nbytes))
    return cases


@pytest.mark.parametrize(
    ("budget", "capacity"),
    [(64, 4), (65, 4), (130, 4), (163, 4), (1024, 2), (1024, 4)],
)
def test_cache_histories(budget, capacity):
    cases = reference_cases()
    assert [c[-1] for c in cases] == [65, 65, 65, 98]
    # Every shorter history also occurs as a prefix. An explicit clear
    # releases the payload but preserves the cumulative eviction counter.
    for history in itertools.product(range(5), repeat=4):
        cache = _native.WcsGridCache(budget, capacity)
        model = OrderedDict()
        evictions = 0
        for action in history:
            if action == 4:
                cache.clear()
                model.clear()
            else:
                key, offset, x, expected, size = cases[action]
                allowed, result = cache.lookup(key, offset, x)
                assert allowed is (size <= budget)
                if action in model:
                    assert result.tobytes() == expected.tobytes()
                    assert result.flags.owndata and result.flags.writeable
                    result.fill(0.0)
                    model.move_to_end(action)
                elif allowed:
                    assert result is None
                    source, output = x.copy(), expected.copy()
                    assert cache.store(key, offset, source, output)
                    source.fill(0.0)
                    output.fill(0.0)
                    model[action] = size
                    while len(model) > capacity or sum(model.values()) > budget:
                        model.popitem(last=False)
                        evictions += 1
                else:
                    assert result is None
                    assert not cache.store(key, offset, x, expected)
            assert cache.stats() == (len(model), sum(model.values()), evictions)
        # Inspect final membership without changing the order during the trace.
        for action, (key, offset, x, expected, _) in enumerate(cases):
            _, y = cache.lookup(key, offset, x)
            assert (y is not None) == (action in model)
            if y is not None:
                assert y.tobytes() == expected.tobytes()


@pytest.mark.parametrize("key_length", [0, 1, 65535, 65536, 65537])
def test_exact_key_limits(key_length):
    key = bytes(key_length)
    x = np.ones((1, 2))
    cache = _native.WcsGridCache(65568, 1)
    admissible = 1 <= key_length <= 65536
    assert cache.lookup(key, True, x) == (admissible, None)
    assert cache.store(key, True, x, x.copy()) is admissible
    assert cache.stats() == ((1, key_length + 32, 0) if admissible else (0, 0, 0))


@pytest.mark.parametrize("budget,limit", [(64, 3), (65, 4), (130, 4), (163, 4), (512, 2), (512, 4)])
def test_mixed_mapping_histories(budget, limit):
    # The flat payload of case 0 is byte-identical to the concatenated
    # columns in case 1. Distinct results expose cross-format confusion.
    x = np.array([0.0, 1.0])
    y = np.array([2.0, 3.0])
    cases = [
        (b"A", False, np.stack([x, y])),
        (b"A", True, np.stack([x, y])),
        (b"A", True, np.stack([-x * [1, -1], y])),
        (b"BB", True, np.arange(6.0).reshape(2, 3)),
    ]
    assert cases[1][2].tobytes() != cases[2][2].tobytes()
    output = [np.full((v.shape[1], 2), i + 1.0) for i, (_, _, v) in enumerate(cases)]

    def lookup(cache, case):
        key, columns, values = cases[case]
        if columns:
            return cache.lookup_columns(key, values[0], values[1])
        return cache.lookup(key, False, values)

    for sequence in itertools.product(range(5), repeat=4):
        cache = _native.WcsGridCache(budget, limit)
        expected = OrderedDict()
        evictions = 0
        for case in sequence:
            if case == 4:
                expected.clear()
                cache.clear()
            else:
                key, columns, v = cases[case]
                cost = len(key) + 2 * v.nbytes
                admitted, result = lookup(cache, case)
                assert admitted == (cost <= budget)
                if case in expected:
                    assert result.tobytes() == output[case].tobytes()
                    result.fill(-1)
                    expected.move_to_end(case)
                else:
                    assert result is None
                    inputs, values = v.copy(), output[case].copy()
                    if columns:
                        stored = cache.store_columns(key, inputs[0], inputs[1], values)
                    else:
                        stored = cache.store(key, False, inputs, values)
                    assert stored == admitted
                    inputs.fill(-1)
                    values.fill(-1)
                    if stored:
                        expected[case] = cost
                        while sum(expected.values()) > budget or len(expected) > limit:
                            expected.popitem(last=False)
                            evictions += 1
            assert cache.stats() == (len(expected), sum(expected.values()), evictions)
        for i in range(4):
            _, result = lookup(cache, i)
            assert (result is not None) == (i in expected)
            if result is not None:
                assert result.tobytes() == output[i].tobytes()
