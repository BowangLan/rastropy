"""Regenerate all reported observations and reject drift in the lunar evidence."""

import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "docs/benchmarks/development270"
AUDIT = runpy.run_path(str(STUDY / "report.py"))


@pytest.fixture
def archive():
    return json.loads((STUDY / "measurements.json").read_bytes())


def test_public_archive(archive):
    AUDIT["verify"](archive, ROOT)
    stats = AUDIT["summary"](archive)
    assert AUDIT["markdown"](stats) == (STUDY / "REPORT.md").read_text()
    html = (STUDY / "results.html").read_text()
    assert stats == json.loads(html.split('id="data">')[1].split("</script>", 1)[0])


@pytest.mark.parametrize(
    "path,bad",
    [
        (("observations", "medium", "full", "time", "cache"), []),
        (("observations", "large", "full", "output", 4), 1287),
        (("observations", "super", "unique", "output", -1), "00" * 32),
        (("observations", "medium", "full", "mjd", 3), [16]),
        (("observations", "large", "unique", "time", "scales", "tt", 0, -1), "11" * 32),
        (("observations", "super", "full", "epochs"), 308),
        (("observations", "medium", "full", "warnings"), ["extra"]),
        (("routes", "large", "scope"), []),
        (("routes", "super", "local"), []),
        (("samples", 0, "round"), 2),
        (("samples", 54, "elapsed_ns"), 1),
        (("samples", 80, "cpu_ns"), 1),
        (("samples", 100, "peak_kib"), 1),
        (("samples", 149, "sha256"), "33" * 32),
        (("environment", "seed"), 0),
        (("native",), "44" * 32),
    ],
)
def test_drift(archive, path, bad):
    obj = archive
    for part in path[:-1]:
        obj = obj[part]
    assert obj[path[-1]] != bad
    obj[path[-1]] = bad
    with pytest.raises(ValueError):
        AUDIT["verify"](archive, ROOT)


def test_predeclared_threshold():
    result = AUDIT["verdict"]
    band = [1, 0.95, 1.05]
    assert result([115, 100, 120], band) == "clears 100×"
    assert result([115, 99.999, 120], band) == "faster"
    assert result([115, 100, 120], [1, 0.9499, 1.05]) == "inconclusive"
    assert result([115, 100, 120], [1, 0.95, 1.051]) == "inconclusive"
    assert result([1.05, 1.01, 1.08], band) == "inconclusive"
    assert result([1.5, 1, 2], band) == "inconclusive"
    assert result([1.08, 1.02, 1.09], [1.045, 1, 1.05]) == "inconclusive"


def test_fresh_tier_and_incomplete_run(archive, tmp_path):
    directory = tmp_path / "medium"
    directory.mkdir()
    archive["environment"].update(revision="b" * 40, cpu=[2])
    archive["runtime"][-1] = [2]
    with pytest.raises(ValueError, match="archived study"):
        AUDIT["verify"](archive, ROOT)
    for i, sample in enumerate(archive["samples"][:50], 1):
        worker = sample.copy()
        arm = sample["arm"]
        rnd = worker.pop("round")
        worker.update(
            observations=archive["observations"]["medium"]["unique" if arm == "unique" else "full"],
            runtime=archive["runtime"],
            routes=archive["routes"]["medium"][arm],
            native="a" * 64 if arm in ("local", "scope") else None,
        )
        worker.pop("sha256")
        path = directory / f"{i:03d}-{rnd:02d}-{arm}.json"
        job = dict(
            environment=archive["environment"], worker=worker, sha256=AUDIT["signature"](worker)
        )
        path.write_text(json.dumps(job))
    report = AUDIT["summarize_run"](tmp_path)
    assert "CPU 2" in report and "b" * 40 in report and "a" * 64 in report
    assert report.count("| medium |") == 5 and "| super |" not in report
    assert "measurements.json" not in report
    worker["cpu_ns"] += 1
    path.write_text(json.dumps(job))
    with pytest.raises(ValueError, match="raw worker hash"):
        AUDIT["summarize_run"](tmp_path)
    path.unlink()
    with pytest.raises(ValueError, match="incomplete tier"):
        AUDIT["summarize_run"](tmp_path)
