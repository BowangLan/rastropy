"""Protocol-only tests for timing inference. These numbers are fixture values."""

import runpy
from pathlib import Path

import pytest

NOTEBOOK = Path(__file__).resolve().parents[1] / "docs/benchmarks/development211/notebook"


@pytest.fixture
def summarize(monkeypatch):
    monkeypatch.syspath_prepend(str(NOTEBOOK))
    return runpy.run_path(str(NOTEBOOK / "measure.py"))["summarize"]


def row(reference, control, candidate):
    return {
        "samples": {
            "reference": {"elapsed_ns": reference},
            "control": {"elapsed_ns": control},
            "candidate": {"elapsed_ns": candidate},
        }
    }


def test_short_runs_cannot_produce_speed_estimates(summarize):
    for count in range(5):
        stats = summarize([row(500, 500, 1)] * count, 8)
        assert stats["speedup"] is stats["speedup_interval"] is None
        assert stats["inference"] == "insufficient rounds"


def test_bootstrap_keeps_whole_rounds_together(summarize):
    samples = [row(2 * n, 2 * n, n) for n in (1, 9, 3, 8, 10, 100, 5)]
    stats = summarize(samples, 99)
    assert stats["speedup_interval"] == [2.0, 2.0]
    assert stats["aa_interval"] == [1.0, 1.0]
    assert stats["aa_interval_inside_five_percent"]


def test_unstable_originals_and_invalid_samples(summarize):
    samples = [row(30, 30, 1)] * 3 + [row(30, 20, 1)] * 2
    stats = summarize(samples, 42)
    assert stats["aa_ratio"] == 1
    assert stats["inference"] == "unstable original controls"
    for bad in (0, -1, float("inf"), float("nan")):
        with pytest.raises(ValueError, match="positive and finite"):
            summarize(samples + [row(1, 1, bad)], 42)
