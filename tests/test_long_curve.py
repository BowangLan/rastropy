"""Verify the million-sample edge evidence and reject altered benchmark records."""

from collections import Counter
from copy import deepcopy
from itertools import permutations

import numpy as np
import pytest

from docs.benchmarks.gaussian_pruning import challenge, million
from docs.benchmarks.long_curve import run, worker


@pytest.mark.parametrize("n", challenge.PHOTOMETRY)
def test_edges_against_stock(n):
    from rastropy.stats import _events

    result = challenge.record(n)["result"]
    offsets = [10, 0] if n == 100_000 else [1, -1]
    np.testing.assert_array_equal(challenge.check_result(result, n), offsets)
    if _events._point_runtime_issue() is None:
        np.testing.assert_array_equal(challenge.replay(n), offsets)


def test_no_expensive_call_when_disabled(monkeypatch):
    monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    with pytest.raises(ValueError, match="native support"):
        challenge.replay(1_000_000)


@pytest.mark.parametrize("change", ["layout", "input", "boundary", "nextafter", "penalty"])
def test_modified_output_fails(change):
    result = deepcopy(challenge.record(100_000)["result"])
    if change == "layout":
        result["edges"]["strides"] = [16]
    if change == "input":
        result["inputs"][1]["sha256"] = "f" * 64
    if change == "boundary":
        result["boundaries"][2] -= 1
    if change == "nextafter":
        result["values"][1] = float(np.nextafter(result["values"][1], np.inf))
    if change == "penalty":
        result["p0"] = 0.01
    with pytest.raises(ValueError, match="different fitted"):
        challenge.check_result(result, 100_000)


def test_warning_and_input_mutation_rejected():
    import warnings

    def mutated(t, y, e, **kwargs):
        e[0] = 1e-8
        return t[[0, -1]]

    def warns(t, y, e, **kwargs):
        warnings.warn("unexpected", RuntimeWarning, stacklevel=2)
        return t[[0, -1]]

    for f in (mutated, warns):
        with pytest.raises(ValueError, match="unexpected warning"):
            million.observation(f, 600)


def test_counterbalance():
    assert len(run.ORDERS) == 9
    for size, k in ((100_000, 2), (1_000_000, 1)):
        order = [x for n, x in run.ORDERS if n == size]
        assert len(order) == len(set(order)) == 3 * k
        for column in zip(*order, strict=True):
            assert Counter(column) == Counter(A=k, D=k, S=k)
        if k == 2:
            assert set(order) == {"".join(t) for t in permutations("ADS")}


@pytest.mark.parametrize("arm", list("ADS"))
def test_visit_contract(arm):
    ref = {"observations": 100_000}
    package = dict(
        native=worker.NATIVE,
        wheel=worker.WHEEL,
        build=dict(profile="release", fast_math=False, debug_assertions=False),
        installed=175,
    )
    record = dict(
        host={},
        arm=arm,
        observation=ref,
        start="1",
        end="2",
        pid=50,
        kib=4000,
        fit=dict(wall=4, cpu=3),
        full=dict(wall=10, cpu=8),
        package=None if arm == "A" else package,
        dispatch=[] if arm == "A" else [["stats.bayesian_blocks", "rust", "measures", 1]],
    )

    def check(row):
        run.check(row, 100_000, arm, {}, ref)

    check(record)
    for update in (
        dict(arm="Z"),
        dict(start="3"),
        dict(kib=-1),
        dict(fit=record["full"]),
        dict(observation={}),
        dict(dispatch=[["stats.bayesian_blocks", "astropy", "fallback", 1]]),
    ):
        with pytest.raises(ValueError):
            check(record | update)
    if arm != "A":
        for bad in (dict(wheel="a" * 64), dict(native="f" * 64), dict(installed=174)):
            with pytest.raises(ValueError):
                check(record | dict(package=package | bad))
