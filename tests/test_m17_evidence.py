"""Require the complete order, observations and times of the published M17 run."""

import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "docs/benchmarks/development269"
AUDIT = runpy.run_path(str(STUDY / "report.py"))


@pytest.fixture
def archive():
    return json.loads((STUDY / "measurements.json").read_bytes())


def test_archive_and_summary(archive):
    AUDIT["verify"](archive, ROOT)
    AUDIT["check_interruption"](archive, STUDY)
    summaries = AUDIT["summaries"](archive)
    assert AUDIT["report"](summaries) == (STUDY / "REPORT.md").read_text()
    html = (STUDY / "results.html").read_text()
    payload = html.split('id="samples">')[1].split("</script>", 1)[0]
    assert json.loads(payload) == summaries


@pytest.mark.parametrize(
    ("path", "bad"),
    [
        (("observations", "medium", "arrays", "ordinary.array", "owned"), False),
        (("observations", "large", "arrays", "ordinary.array", "nbytes"), 0),
        (("observations", "super", "arrays", "ordinary.array_bgmatch", "sha256"), "f0" * 32),
        (("observations", "super", "arrays", "ordinary._", "writeable"), False),
        (("observations", "super", "tables", "plot", 1, 0), "changed"),
        (("observations", "super", "steps", 21, 1), []),
        (("observations", "super", "requests"), []),
        (("observations", "super", "plot_sha256", "png"), "00" * 32),
        (("observations", "super", "warnings"), ["unexpected"]),
        (("observations", "super", "rng", 1), "ff" * 32),
        (("build", "native_sha256"), "11" * 32),
        (("samples", 0, "round"), 3),
        (("samples", 1, "arm"), "reuse"),
        (("samples", 2, "route", "restored"), False),
        (("samples", 36, "peak_kib"), 1),
        (("samples", 50, "route", "hits"), 0),
        (("samples", 71, "elapsed_ns"), 0),
        (("environment", "settings", "RAYON_NUM_THREADS"), "4"),
    ],
)
def test_archive_disagrees(archive, path, bad):
    target = archive
    for key in path[:-1]:
        target = target[key]
    assert target[path[-1]] != bad
    target[path[-1]] = bad
    with pytest.raises(ValueError):
        AUDIT["verify"](archive, ROOT)


@pytest.mark.parametrize(
    ("ratio", "interval", "aa", "noise", "result"),
    [
        (1.2, [1.1, 1.3], 1, [0.95, 1.05], "faster"),
        (0.8, [0.7, 0.9], 1, [0.95, 1.05], "slower"),
        (1.05, [1.01, 1.1], 1, [0.96, 1.04], "inconclusive"),
        (0.95, [0.93, 0.99], 1, [0.96, 1.04], "inconclusive"),
        (1.07, [1.04, 1.1], 1.04, [1.01, 1.05], "inconclusive"),
        (1.2, [1, 1.3], 1, [0.99, 1.01], "inconclusive"),
        (1.2, [1.1, 1.3], 1, [0.94, 1.05], "inconclusive"),
        (1.2, [1.1, 1.3], 1, [0.95, 1.06], "inconclusive"),
    ],
)
def test_predeclared_thresholds(ratio, interval, aa, noise, result):
    assert AUDIT["verdict"](ratio, interval, aa, noise) == result
