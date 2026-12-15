"""Audit the archived spectroscopy comparisons without any downloads."""

import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "docs/benchmarks/development268"


@pytest.fixture(scope="module")
def audit():
    return runpy.run_path(str(ROOT / "report.py"))


@pytest.fixture
def data():
    return json.loads((ROOT / "measurements.json").read_bytes())


@pytest.fixture
def first():
    return json.loads((ROOT / "first-attempt.json").read_bytes())


def test_rederive_report_and_embedded_rounds(audit, first, data):
    assert audit["report"](data) == (ROOT / "REPORT.md").read_text()
    page = (ROOT / "results.html").read_text()
    assert page.split('id="samples">')[1].split("</script>", 1)[0] == audit["chart"](data)
    audit["verify_initial"](first, data)


@pytest.mark.parametrize(
    "i,path,value",
    [
        (0, ("fixture", "code_sha256"), "0" * 64),
        (0, ("sources", "sdss_spectrum"), "1" * 64),
        (0, ("fixture", "units"), 23),
        (0, ("fixture", "plots"), 1),
        (0, ("gate", "ew"), -14.82013888),
        (0, ("gate", "state", "equivalent_width", 2), "nm"),
        (0, ("gate", "arrays", "rastropy", "raw.png"), "a" * 64),
        (0, ("gate", "arrays", "astropy", "normalized.png"), "b" * 64),
        (0, ("dispatch", 0, "calls"), 4),
        (0, ("journal", "orders", 10), ["astropy"]),
        (0, ("timings", "astropy", "seconds", 17), -1),
        (0, ("algorithm_controls", "numpy", "parity", "rtol"), 1e-10),
        (1, ("timings", "control:numpy", "median_seconds"), 0),
        (1, ("fixture", "atlas_sha256"), "f" * 64),
        (2, ("gate", "state", "solver", 1), 0),
        (2, ("gate", "coefficients", 3), 500),
        (2, ("numpy_gate", "arrays", "control", "jac"), "2" * 64),
        (3, ("memory", "rastropy", "inputs_sha256"), "4" * 64),
        (3, ("speedup_bootstrap_95_interval", 0), 1e8),
        (3, ("aa_bootstrap_95_interval", 1), 1e8),
        (4, ("aa_ratio",), 0),
        (4, ("fixture", "scope_inside_clock"), False),
        (5, ("fixture", "start"), 1),
        (5, ("fixture", "project_votes"), 1),
        (6, ("gate", "arrays", "rastropy", "param_cov"), "a" * 64),
        (6, ("algorithm_controls", "numpy", "rastropy_speedup_vs_control"), 1500),
        (6, ("parity", "warnings"), ["new warning"]),
        (6, ("status",), "failed"),
    ],
)
def test_corruption(audit, data, i, path, value):
    row = target = data["records"][i]
    for key in path[:-1]:
        target = target[key]
    assert target[path[-1]] != value
    target[path[-1]] = value
    with pytest.raises(ValueError):
        audit["check"](row, data["environment"])


def test_reject_inconsistent_guide_runs(audit, first, data):
    for gate in ("gate", "numpy_gate"):
        for outputs in first["records"][0][gate]["arrays"].values():
            outputs["raw.png"] = "b" * 64
    with pytest.raises(ValueError, match="unchanged observations"):
        audit["verify_initial"](first, data)


def test_first_failure_must_precede_timing(audit, first, data):
    first["failure"]["timed_rounds"] = 1
    with pytest.raises(ValueError, match="initial timing"):
        audit["verify_initial"](first, data)


def test_guard_is_not_a_sample(audit, data):
    data["guards"][0]["status"] = "passed"
    with pytest.raises(ValueError, match="guard"):
        audit["report"](data)


def test_interruption_is_not_pooled(audit, data):
    partial = json.loads((ROOT / "interrupted.json").read_bytes())
    audit["verify_interruption"](partial, data)
    partial["timings"]["astropy"] = data["records"][5]["timings"]["astropy"]
    with pytest.raises(ValueError, match="reused timings"):
        audit["verify_interruption"](partial, data)
