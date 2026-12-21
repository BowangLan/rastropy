"""Prefix comparison, baseline choice, ties, cutoff rounding and caller state."""

import csv
import math
from copy import deepcopy

import numpy as np
import pytest
from astropy.stats import bayesian_blocks

import rastropy as rt
from examples import infrared_search as survey
from examples import wise_history as app
from rastropy.stats import bayesian_blocks as direct


def sample():
    lengths = np.array([0, 1, 2, 7, 0, 3], dtype=np.int64)
    y = np.array([10, 20, 20, 1, 1, 1, 4, 1, 5, 6, 20, 20, 40], dtype=np.float64)
    return survey.Visits(
        np.array([1, 9, 12, 37, 6, 13], dtype=np.int64),
        np.r_[0, np.cumsum(lengths)],
        np.array([1, 1, 3, 1, 2, 200, 300, 400, 500, 520, 0, 3, 4], dtype=np.float64),
        np.stack((y, y * 3)),
        np.array([[0.01] * len(y), [0.03] * len(y)]),
        np.full(len(y), 6, dtype=np.int64),
    )


def packed(data):
    return tuple((x.shape, x.dtype.str, x.strides, x.flags.writeable, x.tobytes()) for x in data)


def replay(v, fn):
    initial = packed(v)
    histories = app.fit(v, fn)
    bases, updates = app.compare(v, histories)
    assert packed(v) == initial
    result = []
    for h, pair, u in zip(histories, bases, updates, strict=True):
        assert h.stop == h.start + u.visit
        assert u.parent == v.parents[h.source] and u.mjd == v.times[h.stop]
        result.append((packed(h.edges), tuple((tuple(b[:3]), packed([b.high])) for b in pair), u))
    return result


def test_no_future_information_and_no_cross_source_history():
    v = sample()
    seen = []

    def capture(t, y, s, **kwargs):
        seen.append((t.copy(), y.copy(), s.copy(), kwargs))
        return bayesian_blocks(t, y, s, **kwargs)

    expected = replay(v, capture)
    assert len(expected) == 6 and len(seen) == 12
    assert [row[-1].visit for row in expected] == [2, 3, 4, 5, 6, 2]
    assert [row[-1].parent for row in expected] == [37] * 5 + [13]
    for k, (a, j) in enumerate([(3, 5), (3, 6), (3, 7), (3, 8), (3, 9), (10, 12)]):
        for band in [0, 1]:
            t, y, s, kw = seen[2 * k + band]
            np.testing.assert_array_equal(t, v.times[a:j])
            np.testing.assert_array_equal(y, v.flux[band, a:j])
            np.testing.assert_array_equal(s, v.errors[band, a:j])
            assert kw == {"fitness": "measures", "ncp_prior": 1.32 + 0.577 * math.log10(j - a)}
        changed = deepcopy(v)
        changed.flux[:, j:] *= 7
        changed.errors[:, j:] *= 10
        actual = replay(changed, bayesian_blocks)
        assert expected[:k] == actual[:k]
        assert expected[k][:-1] == actual[k][:-1]
    assert expected == replay(v, direct)
    with rt.accelerate_bayesian_blocks():
        assert expected == replay(v, bayesian_blocks)


@pytest.mark.parametrize("n", [0, 1, 2])
@pytest.mark.parametrize("solver", [bayesian_blocks, direct, None])
def test_no_decision_without_two_prior_visits(n, solver):
    v = sample()
    short = survey.Visits(
        v.parents[:1],
        np.array([0, n]),
        v.times[3 : 3 + n],
        v.flux[:, 3 : 3 + n],
        v.errors[:, 3 : 3 + n],
        v.counts[:n],
    )
    assert replay(short, solver) == []


def test_repeated_alerts_and_different_baseline():
    v = sample()
    limited = replay(v, bayesian_blocks)
    full = replay(v, None)
    assert [item[-1].alert for item in limited] == [False, True, False, True, True, True]
    assert [item[-1].alert for item in full] == [False, True, False, False, False, True]
    assert limited[:2] == full[:2]
    # A single band cannot trigger the joint rule.
    v.flux[0, 12] = 20
    final = replay(v, bayesian_blocks)[-1][-1]
    assert not final.w1 and final.w2 and not final.alert


def test_strict_cutoff_both_scale_choices():
    for scatter, error, current, scale in (
        (6.0, 3.0, 4.0, 6.0),
        (2.0, 3.0, 4.0, 5.0),
        (5.0, 3.0, 4.0, 5.0),
    ):
        base = survey.Baseline(8.0, scatter, error, np.array([False]))
        limit = 8.0 + 5 * scale
        assert not app.bright(limit, current, base)
        assert not app.bright(np.nextafter(limit, -np.inf), current, base)
        assert app.bright(np.nextafter(limit, np.inf), current, base)


@pytest.mark.parametrize(
    "field,idx,bad",
    [
        ("parents", 1, 1),
        ("offsets", 0, 1),
        ("offsets", 2, 8),
        ("offsets", -1, 12),
        ("times", 4, 1.0),
        ("times", 0, np.nan),
        ("times", 3, np.inf),
        ("flux", (0, 1), 0),
        ("flux", (1, 2), np.nan),
        ("errors", (0, 1), -1),
        ("errors", (1, 3), np.inf),
        ("counts", 1, 2),
    ],
)
def test_invalid_layout_is_rejected_before_first_call(field, idx, bad):
    v = sample()
    getattr(v, field)[idx] = bad
    old = packed(v)
    with pytest.raises(ValueError):
        app.fit(v, lambda *_a, **_k: pytest.fail("unexpected fit"))
    assert old == packed(v)


def test_errors_and_output_behavior(tmp_path):
    v = sample()
    out = tmp_path / "primary.csv"

    def fail(*_, **__):
        raise RuntimeError("test fit failure")

    with pytest.raises(RuntimeError, match="fit failure"):
        app.run(v, out, fail)
    assert not out.exists()
    assert app.run(v, out) == (6, 4, 2)
    raw = out.read_bytes()
    assert b"\r" not in raw
    rows = list(csv.DictReader(raw.decode("ascii").splitlines()))
    assert len(rows) == 6 and rows[-1] == dict(
        parent="13", visit="2", mjd="4.0", w1="1", w2="1", alert="1"
    )
    with pytest.raises(FileExistsError):
        app.run(v, out, None)
    assert out.read_bytes() == raw
    other = tmp_path / "other.csv"
    app.run(v, other, direct)
    assert other.read_bytes() == raw
