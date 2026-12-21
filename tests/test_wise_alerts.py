"""Online report choices on constructed visit histories and representable thresholds."""

import csv
import itertools
import math

import numpy as np
import pytest

from examples import infrared_search as survey
from examples import wise_alerts as app
from examples.wise_history import Update
from rastropy.stats import bayesian_blocks as direct


def test_strict_five_sigma_threshold_in_both_bands():
    old = app.Reading(1.0, 2.0, 3.0, 4.0)
    state, report = app.decide(app.State(), True, old)
    assert state == (True, old) and report == (True,) * 4
    candidates = itertools.product((-math.inf, None, math.inf), repeat=2)
    for dx, dy in candidates:
        # 5 * hypot(3, 4) == 25 exactly.
        x = math.nextafter(26, dx) if dx else 26.0
        y = math.nextafter(27, dy) if dy else 27.0
        reading = app.Reading(x, y, 4.0, 3.0)
        nxt, answer = app.decide(state, True, reading)
        sent = dx == dy == math.inf
        assert answer == (True, False, False, sent)
        assert nxt.last is (reading if sent else old)
        assert state == (True, old)
    end, result = app.decide(state, False, old)
    assert end == (True, None) and result == (False,) * 4
    assert app.decide(end, True, old)[1] == (True, False, True, True)


def test_exhaustive_seven_visits_keep_the_last_sent_value():
    # Codes 1,2,3 increase in steps of six. With unit errors one step
    # does not trigger a new report. Two steps in the same run do.
    points = [app.Reading(1.0 + 6 * k, 1.0 + 6 * k, 1.0, 1.0) for k in range(4)]
    for stream in itertools.product(range(4), repeat=7):
        flagged = [i for i, value in enumerate(stream) if value]
        starts = [i for i in flagged if not i or not stream[i - 1]]
        rises = []
        for a in starts:
            stop = stream.index(0, a) if 0 in stream[a:] else len(stream)
            if stream[a] == 1 and 3 in stream[a:stop]:
                rises.append(stream.index(3, a))
        state = app.State()
        for i, k in enumerate(stream):
            state, result = app.decide(state, bool(k), points[k])
            assert result == (
                i in flagged,
                i in flagged[:1],
                i in starts,
                i in starts + rises,
            )
            assert state.ever == any(stream[: i + 1])


def sample():
    times = [0, 1, 1000, 1100, 3200, 4500, 1, 2, 3, 4, 5, 6, 7]
    flux = np.array([1, 1, 10, 16, 22, 22, 1, 1, 1, 10, 10, 1, 10], dtype=np.float64)
    return survey.Visits(
        np.array([11, 12, 20, 15], dtype=np.int64),
        np.array([0, 6, 6, 7, 13], dtype=np.int64),
        np.array(times, dtype=np.float64),
        np.stack([flux, flux]),
        np.ones((2, len(times))),
        np.full(len(times), 4, dtype=np.int64),
    )


def decisions():
    return [
        Update(11, 2, 1000.0, True, True),
        Update(11, 3, 1100.0, True, True),
        Update(11, 4, 3200.0, True, True),
        Update(11, 5, 4500.0, True, True),
        Update(15, 2, 4.0, True, True),
        Update(15, 3, 5.0, True, False),
        Update(15, 4, 6.0, False, False),
        Update(15, 5, 7.0, True, True),
    ]


def test_source_boundaries_gaps_and_unchanged_inputs():
    v = sample()
    for array in v:
        array.setflags(write=False)
    original = [a.tobytes() for a in v]
    inputs = decisions()
    rows = app.reports(v, iter(inputs))
    assert len(rows) == 8
    assert [i for i, r in enumerate(rows) if r.first] == [0, 4]
    assert [i for i, r in enumerate(rows) if r.start] == [0, 4, 7]
    assert [i for i, r in enumerate(rows) if r.rise] == [0, 2, 4, 7]
    assert inputs == decisions() and original == [a.tobytes() for a in v]
    v = sample()
    v.flux[:, 5] *= 100
    changed = app.reports(v, inputs)
    assert changed[:3] == rows[:3] and changed[4:] == rows[4:]
    assert changed[3].rise and not rows[3].rise


@pytest.mark.parametrize("index", range(8))
def test_missing_misaligned_or_extra_visit(index):
    inputs = decisions()
    v = sample()
    for k, offset in [("parent", 1), ("mjd", -0.1), ("visit", 2)]:
        wrong = inputs.copy()
        wrong[index] = wrong[index]._replace(**{k: getattr(wrong[index], k) + offset})
        with pytest.raises(ValueError, match="misaligned"):
            app.reports(v, wrong)
    with pytest.raises(ValueError, match="missing"):
        app.reports(v, inputs[:index] + inputs[index + 1 :])
    for extra in (inputs[index], None):
        with pytest.raises(ValueError, match="extra"):
            app.reports(v, inputs + [extra])


def test_decisions_match_with_both_imports_and_refuse_output_reuse(tmp_path):
    v = sample()
    first, second = tmp_path / "first.csv", tmp_path / "second.csv"
    counts = app.run(v, first)
    assert app.run(v, second, direct) == counts
    before = first.read_bytes()
    assert before == second.read_bytes()
    rows = list(csv.DictReader(before.decode().splitlines()))
    assert len(rows) == 8
    assert counts == {k: sum(int(r[k]) for r in rows) for k in app.Notice._fields}
    assert all(
        int(r["first"]) <= int(r["start"]) <= int(r["rise"]) <= int(r["every"]) for r in rows
    )
    with pytest.raises(FileExistsError):
        app.run(v, first, None)
    assert first.read_bytes() == before
