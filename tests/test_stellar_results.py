"""Recompute the stellar time pairs and challenge scientific outcome validation."""

import json
from copy import deepcopy
from statistics import median
from xml.etree import ElementTree

import numpy as np
import pytest
from astropy.stats import bayesian_blocks

from docs.benchmarks.populations import charts, pruning, verify
from docs.benchmarks.populations.study import ARMS, CLOCKS, COUNTS, HERE


def test_generated_stellar_charts():
    files = charts.files()
    for name, body in files.items():
        assert (HERE / name).read_bytes() == body.encode()
    for name in ("elapsed", "fitting"):
        for suffix in ("", "-mobile"):
            root = ElementTree.fromstring(files[name + suffix + ".svg"])
            assert len(root.findall("{*}g")) == len(COUNTS)
            for row in root.findall("{*}g"):
                key = row.attrib["id"]
                d = verify.read(key)
                clock = "wall" if name == "elapsed" else "fit_wall"
                a, b = [
                    median(e["arms"][arm]["timings"][clock] for e in d["rounds"][1:])
                    for arm in ("stock", "rust")
                ]
                bars = [r for r in row.findall("{*}rect") if r.get("class") != "track"]
                assert [bar.get("class") for bar in bars] == ["stock", "current"]
                assert float(bars[1].get("width")) == pytest.approx(
                    float(bars[0].get("width")) * b / a, abs=5.1e-7
                )
                if key == "binary" and clock == "fit_wall":
                    assert "Noisy repeat" in "".join(row.itertext())
                    assert "1196.76" not in "".join(row.itertext())


@pytest.mark.parametrize("name", COUNTS)
def test_record_pairing(name):
    raw = verify.read(name)
    r = verify.analyze(raw)
    frames = raw["rounds"][1:]
    for k in CLOCKS:
        sample = {a: [row["arms"][a]["timings"][k] for row in frames] for a in ARMS}
        stats = r["clocks"][k]
        ratios = [a / b for a, b in zip(sample["stock"], sample["rust"], strict=True)]
        assert stats["ratio"][0] == median(ratios)
        rng = np.random.default_rng(3822026)
        ids = rng.integers(len(frames), size=(10000, len(frames)))
        pct = np.quantile(np.median(np.take(ratios, ids), axis=1), [0.025, 0.975])
        np.testing.assert_allclose(stats["ratio"][1:], pct, rtol=1e-15, atol=0)
        for a in ARMS:
            assert stats["median"][a] == median(sample[a]) / 1e9
    if name in pruning.CASES:
        assert r["work"]["possible"] >= r["work"]["visited"]
    assert r["clocks"]["wall"]["decision"] == "Faster"


def test_corruption_of_labels_clock_and_state():
    doc = verify.read("gj1243")
    for key in ("score", "input", "timing", "route", "edges", "length", "hash", "flags", "untimed"):
        d = deepcopy(doc)
        entry = d["rounds"][1]["arms"]["rust"]
        if key == "score":
            d["outcome"]["threshold"]["score"]["matches"] -= 1
        elif key == "input":
            d["outcome"]["blocks"]["input"] = "0" * 64
        elif key == "timing":
            entry["timings"]["fit_wall"] = entry["timings"]["wall"] + 1
        elif key == "route":
            entry["rust"] -= 1
        elif key == "edges":
            d["outcome"]["blocks"]["edges"] = "f" * 64
        elif key == "length":
            d["rounds"].pop()
        elif key == "hash":
            entry["digest"] = "0" * 64
        elif key == "flags":
            d["inputs"].clear()
        else:
            d["rounds"][2]["warmup"] = True
        with pytest.raises(ValueError):
            verify.check_result("gj1243", d)


def test_pruning_work_against_plain_solver():
    rng = np.random.default_rng(518)
    for n in (2, 3, 11, 34, 107):
        t = np.cumsum(rng.uniform(1, 3, n))
        for x in (rng.normal(size=n), np.zeros(n), 50.0 * (np.arange(n) % 2)):
            s = rng.uniform(0.8, 1.3, n)
            result, count, total = pruning.reconstruction(t, x, s)
            full, nfull, _ = pruning.reconstruction(t, x, s, prune=False)
            original = bayesian_blocks(t, x, s, fitness="measures")
            assert n <= count <= total == nfull == n * (n + 1) // 2
            assert result.tobytes() == original.tobytes() == full.tobytes()
    values = json.loads((HERE / "candidates.json").read_bytes())
    pruning.check(values)
    assert values["noise"]["visited"] == values["noise"]["possible"]
    assert sum(values["frequent"]["visited"]) < sum(values["excursion"]["visited"])
