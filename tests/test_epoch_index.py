"""Exercise rolling and interleaved grids, storage growth and error isolation."""

import itertools

import erfa
import numpy as np
import pytest

import rastropy as r
from rastropy import _native, _observing


def dates(indices):
    i = np.array(indices, dtype=np.float64)
    return np.full(i.shape, 2457754.0), i / 262144.0


def matrix(d, p):
    return np.stack((d, p), axis=-1)


def test_finite_histories():
    # A small independent first-occurrence model includes repeated invalid
    # requests, signed zeros, and two adjacent binary64 dates.
    options = [0.0, -0.0, 0.125, np.nextafter(0.125, 1.0), 0.51]
    for history in itertools.product(options, repeat=4):
        table = _native.EpochIndex()
        seen = {}
        for step in (history[:2], history[2:], history[:2]):
            answer = table.extend(np.full(2, 2457754.0), np.asarray(step))
            if 0.51 in step:
                assert answer is None
            else:
                first, labels = answer
                new, expected = [], []
                for i, word in enumerate(np.asarray(step).view("u8")):
                    if word not in seen:
                        new.append(i)
                    expected.append(seen.setdefault(word, len(seen)))
                assert first.tolist() == new
                assert labels.tolist() == expected
                first.fill(0)
                labels.fill(-1)
            assert table.size == len(seen)


@pytest.mark.parametrize("name", _observing._NAMES)
def test_retain_night_across_short_exposure_and_edit(name):
    grid = dates(np.arange(4320))
    small = dates([41, 42, 4900])
    fn = getattr(erfa, name)
    refs = [fn(*grid), fn(*small)]
    with r.capture_dispatch() as calls, r.accelerate_observing():
        invoke = getattr(erfa, name)
        for i in (0, 1, 0, 1):
            args = (grid, small)[i]
            actual = invoke(*args)
            expected = refs[i]
            if not isinstance(actual, tuple):
                actual, expected = (actual,), (expected,)
            for out, ref in zip(actual, expected, strict=True):
                assert out.flags.owndata and out.flags.writeable
                assert (out.dtype, out.shape, out.strides, out.flags.num) == (
                    ref.dtype,
                    ref.shape,
                    ref.strides,
                    ref.flags.num,
                )
                assert out.tobytes() == ref.tobytes()
                out.view("u1").fill(255)
    assert calls == {
        (f"observing.{name}", "astropy", "cold"): 1,
        (f"observing.{name}", "rust", "subset"): 1,
        (f"observing.{name}", "rust", "reuse"): 2,
    }


def test_growth_and_repeated_input_edits():
    cache = {}
    sizes = []
    calls = []

    def evaluate(d, p):
        calls.append(len(d))
        return matrix(d, p)

    for i in range(8192):
        day, part = dates([0, i, i])
        answer = _observing._evaluate("pnm06a", evaluate, day, part, cache)
        assert answer.tobytes() == matrix(day, part).tobytes()
        day[:] = 2400001
        part[:] = -0.25
        answer[:] = 0
        index, (buffer,) = cache["pnm06a"]
        assert index.size == i + 1
        assert index.size <= len(buffer) <= 65536
        sizes.append(len(buffer))
    assert sorted(set(sizes)) == [2**n for n in range(4, 14)]
    assert calls == [1] * 8192


def test_failure_cannot_publish_incomplete_answers():
    cache = {}
    day, part = dates([1, 3, 5])
    _observing._evaluate("pnm06a", matrix, day, part, cache)

    def broken(d, p):
        assert d.size == 1
        raise ArithmeticError("no result")

    part[-1] = 0.25
    with pytest.raises(ArithmeticError, match="no result"):
        _observing._evaluate("pnm06a", broken, day, part, cache)
    assert not cache
    actual = _observing._evaluate("pnm06a", matrix, day, part, cache)
    assert actual.tobytes() == matrix(day, part).tobytes()


def test_reentrant_read_is_independent():
    cache = {}
    args = dates([1, 3, 5])
    _observing._evaluate("pnm06a", matrix, *args, cache)
    nested = dates([1, 4, 8])

    def reenter(d, p):
        assert "pnm06a" not in cache
        result = _observing._evaluate("pnm06a", matrix, *nested, cache)
        assert result.tobytes() == matrix(*nested).tobytes()
        return matrix(d, p)

    actual = _observing._evaluate("pnm06a", reenter, *nested, cache)
    assert actual.tobytes() == matrix(*nested).tobytes()
    for data in [args, nested]:
        actual = _observing._evaluate("pnm06a", matrix, *data, cache)
        assert actual.tobytes() == matrix(*data).tobytes()


def test_invalid_dates_do_not_displace_previous_entries():
    cache = {}
    day, part = dates(np.arange(4320))
    _observing._evaluate("pnm06a", matrix, day, part, cache)
    bad = dates([4321, 4322, 4323])
    bad[1][-1] = np.nextafter(0.5, 1)
    with r.capture_dispatch() as calls:
        _observing._evaluate("pnm06a", matrix, *bad, cache)
        assert cache["pnm06a"][0].size == 4320
        result = _observing._evaluate("pnm06a", matrix, day, part, cache)
        assert result.tobytes() == matrix(day, part).tobytes()
    assert calls["observing.pnm06a", "rust", "reuse"] == 1
    assert calls["observing.pnm06a", "astropy", "date or capacity"] == 1


def test_changed_index_binding_delegates(monkeypatch):
    original = erfa.pnm06a
    day, part = dates([1, 3, 1])
    with r.accelerate_observing(), r.capture_dispatch() as calls:
        monkeypatch.setattr(_native, "EpochIndex", None)
        assert erfa.pnm06a(day, part).tobytes() == original(day, part).tobytes()
    assert not calls
