"""Coverage, pairing and rejection checks independent of machine speed."""

import copy
from collections import Counter
from itertools import pairwise, permutations

import numpy as np
import pytest

from docs.benchmarks.eclipse_grid.study import (
    ARMS,
    CASES,
    OLD,
    canonical,
    digest,
    original,
    plan,
    verify_outcome,
    verify_visit,
)
from docs.benchmarks.eclipse_grid.worker import outcome, prepare, snapshot


def test_trial_schedule():
    assert tuple(CASES) == ("short", "long", "j1637", "smoke")
    assert plan("smoke") == [list(ARMS)]
    for key in ("short", "long", "j1637"):
        first, *rounds = plan(key)
        assert first == list(ARMS) and len(rounds) == 8
        for offset in (0, 4):
            block = rounds[offset : offset + 4]
            assert all(Counter(r) == Counter(ARMS) for r in block)
            assert all(Counter(r) == Counter(ARMS) for r in zip(*block, strict=True))
            assert Counter(p for r in block for p in pairwise(r)) == Counter(permutations(ARMS, 2))


def test_real_input_consistency():
    case = "j1637"
    model, t, flux, periods, durations, df, truth, eclipse = prepare(case)
    assert (OLD / "j1637.csv").is_file()
    assert eclipse is None and truth == 0.04270769 and model.dy is None
    assert periods.size == 6_535_967 and len(t) == 837
    ref = original(case)
    assert digest(np.stack([t, flux])) == ref["input_sha256"]
    assert digest(periods) == ref["sha256"]["period"]
    assert durations.size == 13 and df == ref["spacing_per_day"]
    assert np.all(np.diff(periods) < 0)


def test_changed_science_and_state():
    inputs = list(prepare("smoke"))
    # Restrict this test of the validator to a cheap subgrid. A complete
    # smoke round is also runnable from the archived protocol.
    inputs[3] = inputs[3][:1001].copy()
    model, t, _, p, d = inputs[:5]
    before = snapshot(*inputs[:5])
    fit = model.power(p, d, method="fast", objective="likelihood", oversample=10)
    k = int(np.argmax(fit.power))
    mask = model.transit_mask(t, fit.period[k], fit.duration[k], fit.transit_time[k])
    args = fit, k, mask
    reference = outcome(inputs, args, before)
    sample = dict(
        pid=1,
        wall=2,
        cpu=3,
        peak_kib=4,
        arm="rust",
        index=1,
        route=[1, 0, 1],
        outcome=digest(canonical(reference)),
    )
    verify_visit(sample, "rust", reference, 1)
    for name in (
        "mask",
        "period",
        "duration",
        "power",
        "transit_time",
        "depth",
        "depth_err",
        "log_likelihood",
        "depth_snr",
    ):
        altered = copy.deepcopy(reference)
        altered["sha256"][name] = "0" * 64
        with pytest.raises(ValueError, match="changed result"):
            verify_visit(sample, "rust", altered, 1)
    for field, changed in (("route", [0, 1, 0]), ("wall", 0), ("arm", "stock"), ("index", 2)):
        with pytest.raises(ValueError):
            verify_visit({**sample, field: changed}, "rust", reference, 1)
    with pytest.raises(ValueError, match="grid"):
        verify_outcome("smoke", reference)
    fit.depth[:] = -1
    with pytest.raises(ValueError, match="changed result"):
        verify_visit(sample, "rust", outcome(inputs, args, before), 1)
    model.y[0] += 0.01
    with pytest.raises(ValueError, match="changed inputs"):
        outcome(inputs, args, before)
