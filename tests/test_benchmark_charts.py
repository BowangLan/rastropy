"""Measurement checks for the README and local charts, independent of machine speed."""

from collections import Counter
from copy import deepcopy
from itertools import permutations
from xml.etree import ElementTree

import numpy as np
import pytest

from examples.benchmark_methods import ARMS, comparison, schedule, visit
from examples.compare_methods import Example
from scripts.benchmark_charts import chart, summarize, verify_method


def record():
    clocks = {"stock": 200, "scoped": 100, "repeat": 200}
    return {
        "case": "julian_dates",
        "scope": "accelerate_time_scales",
        "warmup_calls": {"time.output|rust|jd.text": 1},
        "rounds_ns": [{arm: [clocks[arm]] for arm in order} for order in schedule()],
    }


def test_local_comparison_and_uncertainty():
    r = record()
    assert Counter(map(tuple, r["rounds_ns"])) == {order: 4 for order in permutations(ARMS)}
    m = comparison(r)
    assert m["native"] and m["ratio"] == 2 and m["low"] == m["high"] == 2
    for mobile in (False, True):
        svg = chart("Local", [("Time(…)", "Dates", m)], mobile)
        root = ElementTree.fromstring(svg)
        assert {"accelerate_time_scales()", "Astropy", "Rastropy", "2.00×"} <= set(root.itertext())
    r["warmup_calls"] = {}
    assert not comparison(r)["native"]
    for row in r["rounds_ns"]:
        row["repeat"] = [150]
    m = comparison(r)
    assert m["ratio"] is None and m["note"] == "Noisy repeat"


def test_pair_before_taking_median():
    stock = np.array([100, 300, 1000])
    scoped = np.array([1, 200, 100])
    assert summarize(stock, scoped, stock, 10)["ratio"] == 10


@pytest.mark.parametrize("problem", ["order", "batch", "clock"])
def test_reject_incomplete_local_timings(problem):
    r = record()
    if problem == "order":
        r["rounds_ns"].pop()
    elif problem == "batch":
        for row in r["rounds_ns"]:
            for key in row:
                row[key] *= 2
    else:
        r["rounds_ns"][0]["stock"] = [0]
    with pytest.raises(ValueError):
        comparison(r)


def test_validate_each_visit_after_scope_exit():
    from contextlib import contextmanager

    events = []

    @contextmanager
    def scope():
        events.append("enter")
        try:
            yield
        finally:
            events.append("exit")

    def observe(result):
        events.append("observe")
        return result

    example = Example(scope, lambda: np.array([-0.0]), observe, "")
    with pytest.raises(AssertionError, match="Different output bytes"):
        visit(example, np.array([0.0]), "scoped")
    assert events == ["enter", "exit", "observe"]


@pytest.mark.parametrize(
    "field,value", [("calls", {}), ("observed", "different"), ("restored", False)]
)
def test_archive_rejects_wrong_dispatch_output_or_state(field, value):
    calls = {"wcs.init|rust|SIP": 20}
    sample = {
        k: dict(calls={}, observed="same", restored=True) for k in ("stock", "control", "current")
    }
    trace = deepcopy(sample)
    trace["current"]["calls"] = calls
    verify_method(trace, [sample], "observed", calls)
    target = trace if field == "calls" else sample
    target["current"][field] = value
    with pytest.raises(ValueError):
        verify_method(trace, [sample], "observed", calls)
