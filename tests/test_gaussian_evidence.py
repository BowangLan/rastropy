"""Validate the published paired samples and reject damaged parity evidence."""

import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "docs/benchmarks/development266"


@pytest.fixture(scope="module")
def analysis():
    return runpy.run_path(str(ROOT / "report.py"))


def test_archive_reproduces_table_and_embedded_samples(analysis):
    data = json.loads((ROOT / "measurements.json").read_bytes())
    assert analysis["report"](data) == (ROOT / "REPORT.md").read_text()
    assert analysis["chart_parts"](ROOT / "results.html")[1] == analysis["chart"](data)


@pytest.mark.parametrize(
    "index,keys,value",
    [
        (0, ("comparison", "arrays", "rastropy", "svg_80"), "0" * 64),
        (0, ("comparison", "arrays", "astropy", "state"), "1" * 64),
        (0, ("fixture", "blocks"), 34),
        (0, ("fixture", "guide_sha256"), "2" * 64),
        (0, ("dispatch", 0, "calls"), 1),
        (0, ("aa_screen",), "passed"),
        (0, ("performance_verdict",), "faster"),
        (1, ("journal", "orders", 0), ["astropy", "astropy_control", "rastropy"]),
        (1, ("memory", "astropy", "inputs_sha256"), "f" * 64),
        (2, ("fixture", "selection"), "generated"),
        (3, ("speedup_bootstrap_95_interval", 0), 1000),
        (4, ("timings", "rastropy", "seconds", 3), -1),
        (5, ("parity", "warnings"), ["invalid template"]),
        (6, ("fixture", "sources"), 105782),
    ],
)
def test_damaged_observation_is_rejected(analysis, index, keys, value):
    data = json.loads((ROOT / "measurements.json").read_bytes())
    target = row = data["records"][index]
    for key in keys[:-1]:
        target = target[key]
    assert target[keys[-1]] != value
    target[keys[-1]] = value
    with pytest.raises(ValueError):
        analysis["check_record"](row, data["environment"])
