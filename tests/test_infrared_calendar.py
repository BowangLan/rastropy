"""Exact time integration, coverage conservation and endpoints of the WISE injection design."""

from collections import Counter
from itertools import combinations
from types import SimpleNamespace

import numpy as np
import pytest

from docs.benchmarks.infrared_cadence import windows as w


def enumerate_ticks(t, width, low, high):
    """Each unit interval (s-1, s] is represented by its integer right endpoint."""
    durations = Counter()
    for start in range(low + 1, high + 1):
        indices = [i for i, x in enumerate(t) if start <= x < start + width]
        durations[(indices[0], indices[-1] + 1) if indices else w.EMPTY] += 1
    return durations


def test_all_subsets_of_eight_dates_with_survey_gaps():
    # Include times on both sides of the survey, empty slices and coincident transitions.
    for n in range(9):
        for dates in combinations(range(-2, 6), n):
            for width in range(1, 11):
                for low, high in [(-1, 4), (-3, 6), (0, 1), (0, 5), (2, 4)]:
                    args = dates, width, low, high
                    expected = dict(enumerate_ticks(*args))
                    assert w.sweep(*args) == expected
                    assert w.intersections(*args) == expected


def test_edges_at_exactly_one_tick_apart_and_one_duration_apart():
    first = float(w.FIRST)
    following = np.nextafter(first, np.inf)
    before = np.nextafter(first, -np.inf)
    t = w.ticks(np.array([before, first, following, first + 180]))
    k = w.FIRST * w.TICKS
    assert t == (k - 1, k, k + 1, k + 180 * w.TICKS)
    for width in (1, 2, 180 * w.TICKS - 1, 180 * w.TICKS, 180 * w.TICKS + 1):
        args = t, width, k - 3, k + 3
        assert w.intersections(*args) == w.sweep(*args) == enumerate_ticks(*args)


@pytest.mark.parametrize(
    "bad",
    [
        [np.inf],
        [np.nan],
        [65536.0],
        [32767.0],
        [55555.0, 55000.0],
        [55555.0, 55555.0],
        np.array([55555], dtype=np.float32),
        [55000],
        [[55000.0]],
    ],
)
def test_unrepresentable_or_ambiguous_dates_rejected(bad):
    with pytest.raises(ValueError):
        w.ticks(bad)


@pytest.mark.parametrize("bad", [False, None, 0, -2, 1.5, 4745, 4746])
def test_positive_duration_and_window_needed(bad):
    with pytest.raises(ValueError):
        w.span(bad)


def visits(*series):
    return SimpleNamespace(
        parents=np.arange(len(series)),
        offsets=np.r_[0, np.cumsum(list(map(len, series)), dtype=np.int64)],
        times=np.concatenate([np.asarray(s, dtype=float) for s in series]),
    )


def test_identical_slices_are_shared_across_durations_and_keep_separate_source_weights():
    v = visits([], [55300], [55300, 55310], [55300, 55310, 56500], [55300, 55310, 56500])
    c = w.calendar(v)
    independent = w.calendar(v, independent=True)
    for name in ("coverage", "patterns", "lengths"):
        assert np.array_equal(getattr(c, name), getattr(independent, name))
    assert c.patterns.tolist() == [[3, 0, 2], [4, 0, 2]]
    assert np.array_equal(c.coverage[0, :, 0], list(map(w.span, w.DAYS)))
    assert c.coverage[0, :, 1:].sum() == 0
    assert c.coverage[:3, :, 3].sum() == 0
    assert c.coverage[2, 0, 2] == 20 * w.TICKS
    assert np.all(c.lengths[:, 0] == 20 * w.TICKS)
    assert np.all(c.lengths[:, 1] == 80 * w.TICKS)
    assert np.all(c.lengths[:, 2:] == 100 * w.TICKS)
    assert np.array_equal(c.coverage[3:, :, 3], c.lengths)


def test_calendar_without_eligible_windows_preserves_every_source():
    v = visits([], [55400, 58020], [55422])
    c = w.calendar(v)
    assert c.patterns.shape == (0, 3)
    assert c.lengths.shape == (0, 7)
    assert np.all(c.coverage.sum(axis=2) == list(map(w.span, w.DAYS)))
    assert c.coverage[:, :, 2:].sum() == 0
    v.offsets[-1] += 1
    with pytest.raises(ValueError, match="offsets"):
        w.calendar(v)
