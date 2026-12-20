"""Offline checks of population schedules, clocks and partition validation."""

from collections import Counter
from itertools import pairwise, permutations

import numpy as np
import pytest
from astropy.stats import bayesian_blocks

from docs.benchmarks.populations.study import (
    COUNTS,
    HERE,
    OBSERVED,
    arms,
    schedule,
    verify_outcome,
    verify_round,
)
from docs.benchmarks.populations.visit import checked_edges, signature, visit
from examples.stellar_blocks import load


@pytest.mark.parametrize("case", list(COUNTS))
def test_position_and_immediate_predecessor_balance(case):
    workers = arms(case)
    n = len(workers)
    warmup, *orders = schedule(case)
    assert len(orders) == (24 if case in OBSERVED else 12)
    assert tuple(warmup) == workers
    for i in range(0, len(orders), n):
        block = orders[i : i + n]
        for col in zip(*block, strict=True):
            assert Counter(col) == Counter(workers)
        pairs = Counter(pair for row in block for pair in pairwise(row))
        assert pairs == Counter(permutations(workers, 2))


def test_synthetic_truth_is_added_to_identical_noise():
    a = load("noise", ".")
    b = load("excursion", ".")
    c = load("frequent", ".")
    assert len(a) == len(b) == len(c) == 10
    for quiet, isolated, frequent in zip(a, b, c, strict=True):
        t, x, s = quiet
        assert np.array_equal(t, np.arange(5000))
        assert np.all(s == 1)
        assert np.array_equal(isolated[1], x + 8 * ((t >= 2400) & (t < 2600)))
        assert np.array_equal(frequent[1], x + 8 * ((t // 50) % 2))


def test_exact_edge_checks():
    t = np.arange(5000.0)
    series = [(t, np.zeros_like(t), np.ones_like(t))]
    e = np.array([0.0, 2399.5, 2600.5, 4999.0])
    obs = checked_edges("excursion", series, [e])
    assert obs["hits_missed_extra"] == [[1, 1, 1]]
    for invalid in (e.view(), e.astype("f4"), e[::-1].copy(), e + 1e-12):
        with pytest.raises(ValueError):
            checked_edges("excursion", series, [invalid])
    e[1] = np.nextafter(e[1], 0.0)
    with pytest.raises(ValueError, match="non-cell"):
        checked_edges("excursion", series, [e])


def test_visit_checks_input_state_and_route(tmp_path):
    folder = HERE.parent / "variability"
    before = signature(load("wise", folder))
    path = tmp_path / "sample.ecsv"
    result, clocks, count = visit(folder, path, "wise", bayesian_blocks, None, before)
    assert not path.exists() and count == 0
    assert clocks["wall"] >= clocks["fit_wall"] > 0
    assert result["blocks"] == [18, 16]
    expected = {"blocks": result}
    verify_outcome(expected, "wise")
    frame = dict(order=arms("wise"), warmup=True, index=0, arms={})
    for arm in arms("wise"):
        frame["arms"][arm] = dict(digest="f" * 64, timings=clocks, kib=1, rust=0)
    with pytest.raises(ValueError, match="changed"):
        verify_round(frame, expected, "wise", 0, arms("wise"))

    def change(t, x, s, **kwargs):
        values = bayesian_blocks(t, x, s, **kwargs)
        x[0] = np.nextafter(x[0], np.inf)
        return values

    with pytest.raises(ValueError, match="changed inputs"):
        visit(folder, path, "wise", change, None, before)
