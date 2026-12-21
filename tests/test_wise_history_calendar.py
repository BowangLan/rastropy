"""Boundary, duration and alert tests for the past-only detector."""

from copy import deepcopy

import numpy as np
import pytest
from astropy.stats import bayesian_blocks

from docs.benchmarks.infrared_alerts import search
from docs.benchmarks.infrared_cadence import windows
from docs.benchmarks.infrared_controls.catalog import OFFSET
from docs.benchmarks.wise_history import analysis as a
from examples import infrared_search as survey
from examples import wise_history as app

T = windows.TICKS


def visits():
    ids = np.array([4, 9, 13], dtype=np.int64)
    # Hosts include one empty place, one short series, and another empty.
    # The corresponding field sources have one, eight and zero visits.
    t = [55300, 55400, 55401, 55230, 55231, 55232, 55300, 55305, 55306, 55440, 55600]
    y = np.array([5, 6, 12, 17, 17, 35, 17, 16, 13, 18, 17], dtype=np.float64)
    return survey.Visits(
        np.r_[ids, ids + OFFSET],
        np.array([0, 0, 2, 2, 3, 11, 11], dtype=np.int64),
        np.array(t, dtype=np.float64),
        np.stack([y, y * 2]),
        np.tile([[0.5], [1.8]], (1, len(t))),
        np.full(len(t), 10, dtype=np.int64),
    )


@pytest.mark.parametrize("days", search.DAYS)
@pytest.mark.parametrize(
    "times",
    [
        [],
        [55200],
        [59945],
        [55200, 55290, 55380],
        [55100, 55200, 55215, 59945, 60100],
        [55200, 55212.25, 55290, 55379.5, 55380, 59944.5],
    ],
)
def test_first_visit_and_empty_starts(days, times):
    t = windows.ticks(np.asarray(times, dtype=np.float64))
    missing, first = a.lengths(t, days)
    # Every corner is a multiple of a quarter day. Enumerate the right endpoints.
    starts = np.arange(windows.FIRST * 4 + 1, (windows.LAST - days) * 4 + 1, dtype=np.int64)
    labels = np.full(len(starts), -1, dtype=np.int64)
    for i, time in enumerate(times):
        labels[(labels < 0) & (starts <= 4 * time) & (starts + 4 * days > 4 * time)] = i
    for i, length in enumerate([missing, *first], -1):
        assert length == np.count_nonzero(labels == i) * (T // 4)


def test_one_tick_at_both_ends():
    lo = windows.FIRST * T
    hi = (windows.LAST - 90) * T
    assert a.lengths((lo + 1, hi + 90 * T - 1), 90) == (hi - lo - 2, [1, 1])


def fitted(v):
    return [app.compare(v, app.fit(v, solver)) for solver in (None, bayesian_blocks)]


@pytest.mark.parametrize("level", range(len(search.LEVELS)))
def test_reuse_matches_refitting_each_possible_injected_slice(level):
    v = visits()
    original = fitted(v)
    result = a.evaluate(v, *original)
    assert not result.new[:3].any()
    assert not result.new[3].any()  # A real alert on the first eligible visit.
    delta = search.amounts(search.fields(v))[1, level]
    for start in range(5, 11):
        for stop in range(start + 1, 12):
            trial = deepcopy(v)
            trial.flux[:, start:stop] += delta[:, None]
            for rule, (states, updates) in enumerate(fitted(trial)):
                i = start - 5
                before = original[rule][1][i]
                assert updates[i].mjd == v.times[start]
                assert result.new[start - 2, level, rule] == (updates[i].alert and not before.alert)
                for k, base in enumerate(states[i]):
                    orig = original[rule][0][i][k]
                    assert base[:3] == orig[:3]
                    np.testing.assert_array_equal(base.high, orig.high)


def test_calendar_preserves_first_and_short_series_and_two_distinct_policies():
    v = visits()
    data = a.evaluate(v, *fitted(v))
    spans = np.array(list(map(windows.span, search.DAYS)))
    np.testing.assert_array_equal(data.missed[2], spans)
    np.testing.assert_array_equal(data.missed[0] + data.short[0], spans)
    assert not data.outcomes[[0, 2]].any()
    assert (data.outcomes[1, :, :, 2] > 0).any()
    assert np.all((spans - data.missed - data.short)[:, :, None] == data.outcomes.sum(axis=-1))
    for k, delta in enumerate(data.outcomes[1, 1]):
        assert delta.sum() == sum(a.lengths(windows.ticks(v.times[3:]), 90)[1][2:])
        assert data.contrast(1, k)[1] == delta[2] - delta[1]


def test_first_match_at_inclusive_boundaries_and_repeat_cost():
    v = visits()
    state = np.zeros((len(v.times), 2), dtype=bool)
    state[[5, 6, 7], 0] = True
    state[[6, 7, 9], 1] = True
    ref = np.full(len(v.parents), 55390.0)
    r = a.observed(v, state, ref)
    assert r["first"][4].tolist() == [False, True]
    assert r["any"][4].tolist() == [True, True]
    assert r["repeats"][4].tolist() == [2, 2]
    assert r["earlier"][4].tolist() == [True, False]
    assert r["decisions"][4].tolist() == [2, 1, 1, 2]
    assert np.isnan(r["time"][0]).all()
    ref[4] = 55210
    assert a.observed(v, state, ref)["first"][4].all()
    ref[4] = np.nextafter(55210.0, 0)
    assert not a.observed(v, state, ref)["first"][4, 1]


def test_pair_resampling_uses_sums_before_dividing():
    i = np.array([[0, 1, 2], [0, 0, 0], [2, 1, 2], [1, 2, 1]])
    counts = np.stack([np.bincount(ids, minlength=3) for ids in i])
    x = np.array([-5, 1, 3], dtype=np.int64)
    y = np.array([3, 2, 50], dtype=np.int64)
    got = a.interval(x, y, counts)
    r = x[i].sum(axis=1) / y[i].sum(axis=1) * 100
    assert got == (x.sum() / y.sum() * 100, *np.percentile(r, [2.5, 97.5]))
    with pytest.raises(ValueError, match="denominators"):
        a.interval(x, 0, counts)
