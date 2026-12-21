"""One-visit review keeps previous candidates and measures the exact additional date range."""

import csv
import json
import lzma
import math

import numpy as np
import pytest

from docs.benchmarks.infrared_alerts import audit, search, study
from docs.benchmarks.infrared_cadence import windows
from docs.benchmarks.infrared_controls.science import OFFSET
from docs.benchmarks.infrared_survey import convert
from examples import infrared_search as app
from examples import wise_followup as follow
from rastropy.stats import bayesian_blocks


def baseline(high):
    return app.Baseline(10.0, 0.1, 0.3, np.array(high, dtype=bool))


def test_singleton_ranking_first_tie_baseline_uncertainty_and_scatter():
    t = np.arange(6.0)
    y = np.array([[15.0, 13, 10, 15, 1, 69], [14.0, 12, 10, 14, 4, 10]])
    s = np.full_like(y, 0.4)
    decision = app.Prediction(1, 6, False, None)
    bases = (baseline([1, 1, 0, 1, 0, 1]), baseline([1, 0, 1, 1, 0, 0])._replace(scatter=2.0))
    assert follow.extra(t, y, s, decision, bases) == follow.Alert(0, 0.0, 12.0)
    # A larger joint excess at the later visit wins even when one band was higher earlier.
    y[0, 3] += 1.0
    y[1, 3] -= 1.0
    assert follow.extra(t, y, s, decision, bases) == follow.Alert(3, 3.0, 13.5)
    bases[1].high[5] = True
    bases[1].high[1] = True
    with pytest.raises(ValueError, match="inconsistent"):
        follow.extra(t, y, s, decision, bases)
    peak = app.Peak(0.0, 1.0, 0.0, 0.0, 12.0)
    decision = decision._replace(peak=peak)
    assert follow.extra(t, y, s, decision, bases) is None
    assert decision.peak is peak


@pytest.mark.parametrize(
    "time",
    [
        [],
        [55230.0],
        [55200.0, 55290.0],
        [55200.0, 55380.0, 55560.0],
        [55200.0, 55290.0, 55380.0, 55470.0, 55560.0],
        [55300.0, 55390.0, 59670.0, 59854.999999, 59944.0],
        [55200.0, 55200.00000000001, 59945.0],
    ],
)
def test_exact_complement_on_edges_and_gaps(time):
    v = app.Visits(np.array([1]), np.array([0, len(time)]), np.array(time, float), None, None, None)
    split = search.calendar(v)
    assert len(split.source) == (len(time) if len(time) >= 2 else 0)
    assert np.all(split.source == 0)
    for j, d in enumerate(search.DAYS):
        parts = windows.sweep(
            windows.ticks(v.times),
            d * windows.TICKS,
            windows.FIRST * windows.TICKS,
            (windows.LAST - d) * windows.TICKS,
        )
        assert split.lengths[:, j].tolist() == [
            parts.get((k, k + 1), 0) for k in range(len(split.visit))
        ]
        assert sum(split.lengths[:, j]) <= windows.span(d)


def pairs():
    counts = np.array([0, 1, 2, 8, 0, 1, 2, 8])
    ids = np.array([5, 17, 21, 63])
    t = np.concatenate([55220.0 + 180 * np.arange(k) for k in counts])
    return app.Visits(
        np.r_[ids, ids + OFFSET],
        np.r_[0, np.cumsum(counts)],
        t,
        np.ones((2, len(t))),
        np.full((2, len(t)), 0.01),
        np.full(len(t), 3),
    )


def test_every_injected_row_one_source_one_visit_one_amplitude():
    v = pairs()
    f = search.fields(v)
    c = search.calendar(f)
    assert list(c.source) == [2] * 2 + [3] * 8
    assert c.visit.tolist() == [0, 1, *range(8)]
    test = search.batch(v, f, c)
    assert test.parents.tolist() == v.parents.tolist() + list(range(-1, -71, -1))
    for k in range(10):
        for j, inc in enumerate(
            (
                (0.25, 0.25),
                (0.5, 0.5),
                (1.0, 1.0),
                (0.04, 0.04),
                (0.08, 0.08),
                (0.5, 0.0),
                (0.0, 0.5),
            )
        ):
            row = 8 + 7 * k + j
            start, stop = test.offsets[row : row + 2]
            expected = np.ones((2, stop - start))
            expected[:, c.visit[k]] += inc
            np.testing.assert_array_equal(test.flux[:, start:stop], expected)
    assert np.all(v.flux == 1.0)


def test_all_credit_outcomes_are_exclusive():
    t = app.Prediction(1, 10, False, None)
    chosen = app.Peak(11.0, 12.0, 11.0, 11.0, 5.0)
    first = follow.Alert(0, 11.0, 12.0)
    later = follow.Alert(3, 16.0, 12.0)
    assert search.outcome(None, t, None, 0) == search.NO_ALERT
    assert search.outcome(None, t._replace(peak=chosen), None, 0) == search.REGULAR
    assert search.outcome(None, t, later, 0) == search.WRONG
    assert search.outcome(first, t, first, 0) == search.OLD
    assert search.outcome(later, t, first, 0) == search.NEW
    assert search.outcome(None, t, first, 0) == search.NEW


def test_restore_all_arrays_and_decline_nonmatching_results():
    v = pairs()
    before = study.calendar.identity(v)
    x = search.evaluate(v, app.bayesian_blocks)
    y = search.evaluate(v, bayesian_blocks)
    assert audit.fingerprint(x) == audit.fingerprint(y)
    assert audit.archive(x) == audit.archive(y)
    audit.verify(v, y)
    assert before == study.calendar.identity(v)
    assert not any(x.alerts[:8])
    assert not x.ticks[:2].any()
    assert np.all(x.kinds[2:, 1] == search.NEW)
    assert np.all(x.kinds[:, -2:] == search.NO_ALERT)
    raw, h = audit.archive(x)
    rebuilt = audit.reconstruct(v, raw, h, refit=True)
    assert audit.fingerprint(x) == audit.fingerprint(rebuilt)
    edit = json.loads(lzma.decompress(raw))
    edit["ticks"][-1][0][1][-1] += 1
    changed = audit.canonical(edit)
    with pytest.raises(ValueError, match="credits"):
        audit.reconstruct(v, lzma.compress(changed), audit.digest(changed))
    with pytest.raises(ValueError, match="unaligned"):
        follow.review(v, list(reversed(x.choices[:8])), x.states[:8])
    y.sample.flux[0, -1] = math.inf
    with pytest.raises(ValueError, match="injection"):
        audit.verify_injections(v, y)


def test_offline_cli_separate_review_and_two_visit_leads(tmp_path):
    p = np.array([2, 4, 7])
    t = np.arange(10)
    rows = np.zeros(90, dtype=app.FIELDS)
    rows["parent"] = np.repeat(p, 30)
    rows["mjd"] = np.tile(np.repeat(55220.0 + 180 * t, 3) + np.tile([0.0, 0.1, 0.2], 10), 3)
    rows["quality"], rows["frame"], rows["qi"], rows["cc"] = b"AA", 1, 1, b"00"
    mag = np.full(30, 12.0)
    mag[2:4] = 11.0
    mag[15] = 11.0
    rows["w1"] = rows["w2"] = np.repeat(mag, 3)
    rows["e1"] = rows["e2"] = 0.02
    src = tmp_path / "test.fits"
    convert.build(src, p, rows)
    a, b = tmp_path / "stock.csv", tmp_path / "rust.csv"
    assert follow.run(src, a) == follow.run(src, b, bayesian_blocks) == (1, 1)
    assert a.read_bytes() == b.read_bytes()
    with a.open() as f:
        records = list(csv.DictReader(f))
    assert [(row["parent"], row["kind"]) for row in records] == [("2", "run"), ("4", "review")]
    with pytest.raises(FileExistsError):
        follow.run(src, a)
