"""Independent checks of the light-curve sample, detector, recovery and timing records."""

import hashlib
import math
from collections import Counter
from copy import deepcopy

import numpy as np
import pytest
from astropy.stats import bayesian_blocks as stock

import rastropy as rt
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.variability.neowise import FROZEN
from docs.benchmarks.variability.study import (
    ACCELERATED,
    ARMS,
    SHA,
    SIZES,
    n_sources,
    schedule,
    verify_round,
)
from docs.benchmarks.variability.visit import batch_hash, checked_output, visit
from examples import neowise_blocks as wise
from examples import sparse_survey as sim
from rastropy.stats import bayesian_blocks as fast


@pytest.mark.parametrize("band,size", [("W1", 19), ("W2", 17)])
def test_real_exposures_and_eligible_fits(band, size):
    assert hashlib.sha256(FROZEN.read_bytes()).hexdigest() == SHA
    t, y, s, counts = wise.visits(FROZEN, band)
    assert len(t) == len(counts) == 22 and sum(counts) == 277
    assert np.all(np.diff(t) > 60) and np.all(y > 0) and np.all(s > 0)
    assert np.all(np.isfinite([t, y, s]))
    expected = wise.fit(FROZEN, band)
    with rt.capture_dispatch() as calls:
        actual = wise.fit(FROZEN, band, blocks=fast)
    assert calls == {("stats.bayesian_blocks", "rust", "measures"): 1}
    assert len(actual) == size and actual.tobytes() == expected.tobytes()


def slow_detection(batch, edges):
    # Deliberately use direct masks, scalar sums and sets, sharing no
    # indexing convention with the fast cumulative-sum implementation.
    t, x, s = batch[:3]
    rows = []
    flagged = set()
    recovered = set()
    for k, bounds in enumerate(edges):
        if len(bounds) < 3:
            continue
        for left, right in zip(bounds, bounds[1:]):
            selected = {j for j, a in enumerate(t) if left <= a <= right}
            z = math.fsum(x[k, j] / (s[j] * s[j]) for j in selected) / math.sqrt(
                math.fsum(1.0 / (s[j] * s[j]) for j in selected)
            )
            if abs(z) < 4:
                continue
            rows.append((k, min(selected), max(selected) + 1, 1 if z > 0 else -1))
            flagged.add(k)
            truth = set(range(batch.start[k], batch.stop[k]))
            if (batch.kind[k] == 3) == (z < 0) and len(truth & selected) / len(
                truth | selected
            ) >= 0.5:
                recovered.add(k)
    return rows, flagged, recovered


@pytest.mark.parametrize("length", sim.LENGTHS)
def test_blind_detection_and_scoring(length):
    sample = wise.visits(FROZEN)
    b = sim.simulate(sample, length, 80, 231)
    assert batch_hash(b) == batch_hash(sim.simulate(sample, length, 80, 231))
    assert batch_hash(b) != batch_hash(sim.simulate(sample, length, 80, 232))
    assert Counter(b.kind) == Counter(dict.fromkeys(range(4), 20))
    assert np.all((b.start >= 1) & (b.stop < length))
    for k, width in enumerate(sim.WIDTHS):
        m = b.kind == k
        assert np.all((b.stop - b.start)[m] == width)
        if k > 0:
            assert Counter(b.strength[m]) == Counter(dict.fromkeys(sim.AMPLITUDES, 4))
    before = batch_hash(b)
    edges = sim.fit(*b[:3], blocks=stock)
    trial = sim.fit(*b[:3], blocks=fast)
    assert all(a.tobytes() == c.tobytes() for a, c in zip(edges, trial, strict=True))
    predictions = sim.detect(*b[:3], edges)
    flags, hits = sim.evaluate(b, predictions)
    expected, flag, hit = slow_detection(b, edges)
    assert list(zip(*predictions, strict=True)) == expected
    assert set(np.flatnonzero(flags)) == flag
    assert set(np.flatnonzero(hits)) == hit
    assert not np.any(hits[b.kind == 0])
    checked_output(b, edges, predictions, before, hashlib.sha256())
    bad = list(edges)
    bad[-1] = bad[0]
    with pytest.raises(ValueError, match="shared"):
        checked_output(b, bad, predictions, before, hashlib.sha256())
    b.values[0, 0] += 0.25
    with pytest.raises(ValueError, match="inputs"):
        checked_output(b, edges, predictions, before, hashlib.sha256())


def test_endpoint_threshold_and_wrong_sign():
    t = np.arange(4.0, dtype=float)
    x = np.array(
        [[4.0, 0.0, 0.0, 0.0], [-4.0, 0.0, 0.0, 0.0], [np.nextafter(4.0, 0.0), 0.0, 0.0, 0.0]]
    )
    limits = [np.array([0.0, 0.5, 3.0])] * 3
    predictions = sim.detect(t, x, np.ones(4), limits)
    assert list(zip(*predictions, strict=True)) == [(0, 0, 1, 1), (1, 0, 1, -1)]
    # Exactly half overlap meets the rule. Repeated detections credit one object.
    meta = sim.Batch(
        t, x, np.ones(4), np.ones(3, int), np.full(3, 4), np.zeros(3, int), np.full(3, 2)
    )
    flag, hit = sim.evaluate(meta, predictions)
    assert flag.tolist() == [True, True, False]
    assert hit.tolist() == [True, False, False]
    assert not sim.detect(t, x * 100, np.ones(4), [t[[0, -1]]] * 3).source.size


def test_cross_worker_evidence():
    template = wise.visits(FROZEN)
    result, times, count = visit(template, 20, 1, stock, None)
    outcome, _, nr = visit(template, 20, 1, fast, rt)
    assert result == outcome and count == 0 and nr == 100
    order = schedule("smoke")[1]
    rows = {
        arm: dict(
            timings=times,
            rust=nr if arm in ACCELERATED else 0,
            digest=digest(canonical(result)),
            kib=100,
        )
        for arm in ARMS
    }
    frame = dict(order=order, warmup=False, draw=1, arms=rows, outcome=outcome)
    verify_round(frame, "smoke", 1, order)
    for kind in ("order", "route", "population", "timing", "hit", "missing"):
        fake = deepcopy(frame)
        if kind == "order":
            fake["order"].reverse()
        elif kind == "route":
            fake["arms"]["rust"]["rust"] -= 1
        elif kind == "population":
            fake["outcome"]["input"] = "0" * 64
        elif kind == "timing":
            fake["arms"]["control"]["timings"][0][0] = 0
        elif kind == "hit":
            fake["outcome"]["counts"][-1]["hit"][0] = 1
        else:
            del fake["arms"]["repeat"]
        with pytest.raises(ValueError):
            verify_round(fake, "smoke", 1, order)


def test_population_denominators():
    assert [n_sources(k) for k in SIZES] == [400, 16_000, 200_000, 2_000_000]
    for k in SIZES:
        assert len(schedule(k)) == 1 + SIZES[k][1] * 4
