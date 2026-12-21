"""Check injected flux, state, sample weighting and the calendar recovery criterion."""

import json
import lzma

import numpy as np
import pytest
from astropy.stats import bayesian_blocks

from docs.benchmarks.infrared_cadence import audit, search, windows
from docs.benchmarks.infrared_survey import check
from examples import infrared_search as app


def small():
    t = np.array([55230.0, 55242.0, 55700.0, 55881.0, 56180.0, 56450.0, 56990.0, 57020.0])
    f = np.array(
        [[10.0, 10.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0], [20.0, 20.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0]]
    )
    s = np.array(
        [[0.25, 0.25, 0.05, 0.04, 0.05, 0.05, 0.07, 0.05], [0.5, 0.5, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1]]
    )
    return app.Visits(np.arange(3), np.array([0, 0, 2, 8]), t, f, s, np.full(len(t), 5))


@pytest.mark.parametrize(
    "run,hit",
    [
        (None, False),
        ((1, 3), False),
        ((3, 5), True),
        ((3, 7), True),
        ((0, 5), False),
        ((2, 6), True),
        ((1, 7), True),
        ((1, 8), False),
        ((7, 10), False),
    ],
)
def test_recovery_needs_two_common_visits_and_half_the_union(run, hit):
    assert search.match(3, 6, run) is hit


def test_one_visit_subset_is_never_recovered():
    assert not search.match(1, 3, (1, 2))


def test_actual_calendar_is_fully_accounted_at_each_duration():
    v = search.visits()
    before = check.arrays(*v)
    left = windows.calendar(v)
    right = windows.calendar(v, independent=True)
    for name in ("coverage", "patterns", "lengths"):
        assert np.array_equal(getattr(left, name), getattr(right, name))
    assert left.coverage.shape == (582, 7, 4)
    assert len(left.patterns) == 9549
    assert left.coverage[:, :2, 3].sum() == 0
    assert np.count_nonzero(left.coverage[:, 4, 3]) == 249
    assert (
        left.coverage[:, :, 3].sum(axis=0) <= 582 * np.array(list(map(windows.span, windows.DAYS)))
    ).all()
    assert check.arrays(*v) == before


def test_all_injected_values_and_calendar_outcomes_roundtrip():
    v = small()
    before = check.arrays(*v)
    levels = search.amounts(v)
    assert not levels[:2].any()
    assert levels[2].tolist() == [[0.25, 0.5], [0.5, 1.0], [1.0, 2.0], [0.2, 0.4], [0.4, 0.8]]
    marks = []
    result = search.evaluate(v, bayesian_blocks, lambda: marks.append("clock"))
    assert marks == ["clock", "clock"]
    assert check.arrays(*v) == before
    assert not np.shares_memory(result.injected.flux, v.flux)
    assert len(result.choices) == 5 * len(result.calendar.patterns) > 0
    audit.verify(v, result)
    encoded, sha = audit.archive(result)
    replay = audit.reconstruct(v, encoded, sha, refit=True)
    assert audit.fingerprint(replay) == audit.fingerprint(result)
    assert audit.archive(replay) == (encoded, sha)
    assert not replay.outcomes[:2].any()
    assert np.any(replay.outcomes[2, :, 2, 2] > 0)
    assert check.arrays(*v) == before


@pytest.mark.parametrize(
    "field,reason",
    [
        ("flux", "injected flux"),
        ("errors", "fixed errors"),
        ("times", "visit dates"),
        ("run", "selected visits"),
        ("outcome", "date-weighted outcomes"),
        ("length", "calendar lengths"),
    ],
)
def test_tampering_rejected(field, reason):
    v = small()
    r = search.evaluate(v, bayesian_blocks)
    if field in ("flux", "errors", "times"):
        array = getattr(r.injected, field)
        array.flat[0] = np.nextafter(array.flat[0], np.inf)
    else:
        target = {"run": r.runs, "outcome": r.outcomes, "length": r.calendar.lengths}[field]
        target.flat[0] += 1
    with pytest.raises(ValueError, match=reason):
        audit.verify(v, r)


def test_resealed_outcomes_cannot_change_results():
    v = small()
    encoded, _ = audit.archive(search.evaluate(v, bayesian_blocks))
    obj = json.loads(lzma.decompress(encoded))
    obj["outcomes"][0][0][0][0] = 1
    raw = audit.canonical(obj)
    with pytest.raises(ValueError, match="replayed outcomes"):
        audit.reconstruct(v, lzma.compress(raw), audit.digest(raw))
