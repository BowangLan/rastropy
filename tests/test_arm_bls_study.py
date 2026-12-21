"""Architecture-independent checks of the ARM64 BLS proof and comparison protocol."""

from collections import Counter
from fractions import Fraction
from itertools import pairwise, permutations

import pytest

from docs.benchmarks.arm_bls import bounds, study


def test_rational_margins():
    factors = bounds.check()
    assert factors["left"] == 1 - Fraction(1, 2**24)
    assert factors["right"] + Fraction(2, 10000) < factors["left"]


def test_no_clock_or_position_confound():
    start, *plan = study.schedule()
    assert study.schedule(True) == [start]
    assert start == list(study.ARMS)
    assert len(plan) == len(start) == 6
    assert all(sorted(r) == sorted(start) for r in plan)
    assert all(sorted(c) == sorted(start) for c in zip(*plan, strict=True))
    assert Counter(p for r in plan for p in pairwise(r)) == Counter(permutations(start, 2))
    for arm in start:
        assert study.candidate(arm) == (arm in ("rust", "repeat"))
        assert study.WORKER[arm] in ("stock", "control", "rust", "repeat")
    with pytest.raises(ValueError):
        study.candidate("accidental")


def test_preflight_requires_same_observations_both_objectives():
    h = dict(label="arm", modules={"astropy.timeseries.periodograms.bls._impl": "solver"})
    checks = {}
    for api, ed, ver in (("7", "0.13.0", "7.2.4"), ("8", "0.13.0+astropy8", "8.0.3")):
        outcomes = {
            k: dict(cases=8192, compared=168068, delegated=360, no_fit=4740, trials=172808)
            for k in study.TESTS
        }
        checks[api] = dict(
            host="arm",
            python="3.12.16",
            numpy="2.5.5",
            astropy=ver,
            edition=ed,
            fused=True,
            objectives=outcomes,
            solver="solver",
        )
    study.gate(checks, h, False)
    for k, bad in (("fused", False), ("host", "apple"), ("solver", "other"), ("astropy", "7.2.4")):
        with pytest.raises(ValueError):
            study.gate({**checks, "8": {**checks["8"], k: bad}}, h, False)
    checks["7"]["objectives"]["snr"]["no_fit"] -= 1
    with pytest.raises(ValueError, match="same defined trials"):
        study.gate(checks, h, False)


def test_one_noisy_control_only_affects_comparisons_using_it():
    rounds = [
        {a: dict(cpu=x, wall=x) for a, x in zip(study.ARMS, [90, 90, 60, 60, 20, 20], strict=True)}
        for _ in range(6)
    ]
    base = study.summarize(rounds)
    assert base["cpu"]["stock / rust"]["ratio"] == (4.5, 4.5, 4.5)
    assert base["wall"]["preview / rust"]["ratio"] == (3.0, 3.0, 3.0)
    for r in rounds:
        r["prior"]["cpu"] = 100
    after = study.summarize(rounds)
    assert after["cpu"]["preview / rust"]["decision"] == "Withheld"
    assert after["cpu"]["stock / preview"]["decision"] == "Withheld"
    assert after["cpu"]["stock / rust"]["decision"] == "Faster"
    assert after["wall"] == base["wall"]
    with pytest.raises(ValueError, match="balanced"):
        study.summarize(rounds[:5])
