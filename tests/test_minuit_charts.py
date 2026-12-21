"""Recompute the seven H.E.S.S. chart rows directly from the paired visits."""

import json
from pathlib import Path
from xml.etree import ElementTree

import numpy as np

STUDY = Path(__file__).resolve().parents[1] / "docs/benchmarks/development351"


def clocks():
    samples = []
    for i in range(8):
        doc = json.loads((STUDY / f"slot{i}.json").read_bytes())
        rows = {r["role"]: r for r in doc["results"] if r["phase"] == "timed"}
        arm = []
        for role in ("stock", "control", "previous", "current"):
            row = rows[role]
            times = [t[0] for t in row["times"]]
            assert len(row["optimizations"]) == 132
            arm.append(
                [
                    sum(times),
                    times[72] + times[105],
                    sum(t[1] for t in row["optimizations"]),
                    sum(t[0] for t in row["slices"]),
                ]
            )
        samples.append(arm)
    yield from np.asarray(samples).transpose(2, 0, 1)
    for n in (4, 32, 256):
        doc = json.loads((STUDY / f"scale-{n}.json").read_bytes())
        samples = []
        for group in doc["rounds"][1:]:
            visits = {r["arm"]: r for r in group}
            assert visits["A"]["observed"] == visits["D"]["observed"]
            samples.append([visits[role]["ns"][0] for role in "ABCD"])
        yield np.asarray(samples)


def test_minuit_comparison():
    page = (STUDY / "compare.html").read_text()
    assert "<script src=" not in page and "<link " not in page
    block = page.split('<script id="measurements" type="application/json">')[1]
    rows = json.loads(block.split("</script>")[0])
    assert len(rows) == 7
    draws = np.random.default_rng(3172026).integers(8, size=(10000, 8))
    for row, samples in zip(rows, clocks(), strict=True):
        assert samples.shape == (8, 4)
        assert row["times"] == list(np.median(samples, axis=0) / 1e9)
        for label, a, b in (("control", 0, 1), ("stock", 0, 3), ("extra", 2, 3)):
            ratios = samples[:, a] / samples[:, b]
            limits = np.percentile(np.median(ratios[draws], axis=1), [2.5, 97.5])
            assert row[label] == [np.median(ratios), *limits]
        stable = 0.95 <= row["control"][1] <= row["control"][2] <= 1.05
        assert stable == row["stable"]
        for key, label in (("stock", "decision"), ("extra", "incremental")):
            mid, lo, hi = row[key]
            decision = "Inconclusive"
            if not stable:
                decision = "Unstable"
            elif mid > 1.05 and lo > 1:
                decision = "Faster"
            elif mid < 0.95 and hi < 1:
                decision = "Slower"
            assert row[label] == decision
    for name, subset in (("tutorial", rows[:4]), ("fits", rows[4:])):
        for suffix in ("", "-mobile"):
            image = ElementTree.parse(STUDY / f"{name}{suffix}.svg")
            labels = " ".join(image.getroot().itertext())
            assert labels.count("Noisy repeat") == sum(not r["stable"] for r in subset)
            for row in subset:
                if row["stable"]:
                    assert f"{row['stock'][0]:.2f}×" in labels
        for path in (STUDY / "README.md", STUDY.parents[2] / "docs/guide/spectra.md"):
            text = path.read_text()
            assert f"{name}-mobile.svg" in text and "minuit_batch=True" in text
            assert all(f"{r['stock'][0]:.2f}×" in text for r in subset if r["stable"])
