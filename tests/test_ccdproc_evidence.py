"""Audit reproducible CCD measurements, their negative controls and the rank model."""

import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "docs/benchmarks/development267"


def test_spatial_median_finite_model():
    assert runpy.run_path(str(ROOT / "proof.py"))["check"]() == {
        "tile_geometries": 4144,
        "windows": 731612,
        "binary_splits": 40242,
        "word_scans": 7345,
        "short_axis_indices": 126,
    }


@pytest.fixture(scope="module")
def analysis():
    return runpy.run_path(str(ROOT / "report.py"))


@pytest.fixture
def data():
    return json.loads((ROOT / "measurements.json").read_bytes())


def test_recompute_published_results(analysis, data):
    assert analysis["report"](data) == (ROOT / "REPORT.md").read_text()
    assert analysis["chart_parts"](ROOT / "results.html")[1] == analysis["chart"](data)


@pytest.mark.parametrize(
    "index,path,value",
    [
        (0, ("fixture", "blocks"), 30),
        (0, ("fixture", "guide_sha256"), "f" * 64),
        (0, ("fixture", "scope_inside_clock"), False),
        (0, ("gate", "arrays", "astropy", "09.cr_cleaned.mask"), "0" * 64),
        (0, ("aa_screen",), "passed"),
        (0, ("performance_verdict",), "faster"),
        (1, ("fixture", "legacy_seed"), 123),
        (1, ("fixture", "shape"), [232, 100]),
        (1, ("repeats",), 7),
        (1, ("warmups",), 1),
        (1, ("dispatch", 0, "calls"), 0),
        (1, ("journal", "orders", 4), ["astropy", "rastropy"]),
        (1, ("timings", "astropy_control", "seconds", 22), -1),
        (2, ("fixture", "selection"), "generated"),
        (2, ("fixture", "frame_sha256"), "e" * 64),
        (2, ("control_gate", "arrays", "control", "clean.mask"), "0" * 64),
        (2, ("algorithm_controls", "single_scipy", "speedup_vs_astropy"), 4),
        (2, ("algorithm_controls", "single_scipy", "parity", "rtol"), 0.1),
        (2, ("timings", "control:single_scipy", "median_seconds"), 0),
        (3, ("memory", "rastropy", "inputs_sha256"), "e" * 64),
        (3, ("speedup_bootstrap_95_interval", 1), 1000),
        (3, ("control_gate", "flagged"), 0),
        (4, ("fixture", "project_votes"), 1),
        (4, ("fixture", "overscan_columns"), 31),
        (4, ("parity", "warnings"), ["unexpected"]),
        (4, ("gate", "arrays", "rastropy", "trim.sigma"), "1" * 64),
    ],
)
def test_reject_damaged_record(analysis, data, index, path, value):
    target = row = data["records"][index]
    for key in path[:-1]:
        target = target[key]
    assert target[path[-1]] != value
    target[path[-1]] = value
    with pytest.raises(ValueError):
        analysis["check_record"](row, data["environment"])


def test_detect_changed_legacy_generator_even_if_backends_agree(analysis, data):
    row = data["records"][0]
    for side in row["gate"]["arrays"].values():
        side["mt_after"] = "0" * 64
    with pytest.raises(ValueError, match="RNG changed"):
        analysis["check_gate"](row)


def test_reject_output_drift_between_guide_runs(analysis, data):
    for side in data["records"][1]["gate"]["arrays"].values():
        side["30.nccd.data"] = "1" * 64
    with pytest.raises(ValueError, match="guide replay"):
        analysis["report"](data)


def test_guard_cannot_be_promoted_to_a_measurement(analysis, data):
    data["guard"]["status"] = "passed"
    with pytest.raises(ValueError, match="guard"):
        analysis["report"](data)
