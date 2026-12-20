"""Recompute timing and detection claims from unaggregated survey records."""

import json
import re
from copy import deepcopy
from statistics import median
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.variability import charts, verify
from docs.benchmarks.variability.study import ARMS, CLOCKS, HERE, LENGTHS, SIZES


@pytest.fixture(scope="module")
def embedded():
    html = (HERE / "compare.html").read_text()
    assert "<script src=" not in html
    data = re.search(r'<script id="records" type="application/json">(.*?)</script>', html)
    assert data
    return json.loads(data[1])


def test_generated_reports_and_true_scale(embedded):
    files = charts.files()
    for name, body in files.items():
        assert body.encode() == (HERE / name).read_bytes()
    primary = embedded["super"]["all"]
    c = primary["counts"]
    for suffix in ("", "-mobile"):
        root = ElementTree.fromstring(files["screening" + suffix + ".svg"])
        bars = root.findall("{*}rect")[1:]
        assert len(bars) == 34
        for i, (track, bar) in enumerate(zip(bars[::2], bars[1::2], strict=True)):
            assert track.get("x") == bar.get("x") and track.get("y") == bar.get("y")
            if i < 2:
                key = ("stock", "rust")[i]
                assert bar.get("class") == key
                ratio = primary["seconds"][key]["wall"] / primary["seconds"]["stock"]["wall"]
            else:
                assert bar.get("class") == "hit"
                ratio = c["hit"][i - 1] / c["n"][i - 1]
            assert float(bar.get("width")) == pytest.approx(
                float(track.get("width")) * ratio, rel=0, abs=1.1e-7
            )
        assert "1,537 of 500,000" in "".join(root.itertext())
        assert "81.60×" in "".join(root.itertext())


@pytest.mark.parametrize("tier", verify.JOBS)
def test_matched_round_bootstrap(embedded, tier):
    d = verify.read(tier)
    size, blocks = SIZES[tier]
    original = d["rounds"][1:]
    assert len(original) == blocks * 4
    for n in ("all", *LENGTHS):
        result = embedded[tier][str(n)]
        rows = [i for i, k in enumerate(LENGTHS) if n == k or n == "all"]
        assert result["size"] == len(rows) * len(original) * size
        assert result["rounds"] == len(original)
        for col, clock in enumerate(CLOCKS):
            v = result["clocks"][clock]
            times = {}
            for arm in ARMS:
                ns = np.array([r["arms"][arm]["timings"] for r in original])
                times[arm] = np.sum(ns[:, rows, col], axis=1)
                assert v["median"][arm] == median(times[arm]) / 1e9
                assert result["seconds"][arm][clock] == times[arm].sum() / 1e9
            stock, control, rust, repeat = (times[a] for a in ARMS)
            assert v["checks"]["stock"][0] == median(stock / control)
            assert v["checks"]["rust"][0] == median(rust / repeat)
            assert v["saving"][0] == median((stock - rust) / 1e9)
            assert v["ratio"][0] == median(stock / rust)
            admit = all(lo >= 0.95 and hi <= 1.05 for _, lo, hi in v["checks"].values())
            assert admit == (v["decision"] == "Faster") == ((tier, n) != ("medium", 12))
            if not admit:
                assert v["decision"] == "Withheld"
            assert v["hundred"] is (admit and v["ratio"][1] >= 100)
            if n == "all" and clock == "wall":
                indices = np.random.default_rng(3812026).integers(
                    len(original), size=(10000, len(original))
                )
                reconstructed = np.median((stock / rust)[indices], axis=1)
                limits = np.quantile(reconstructed, [0.025, 0.975])
                np.testing.assert_allclose(v["ratio"][1:], limits, rtol=1e-15, atol=0)


@pytest.mark.parametrize("tier", verify.JOBS)
def test_scientific_counts_across_lengths(embedded, tier):
    raw = verify.read(tier)
    for group, row in embedded[tier].items():
        counts = row["counts"]
        parts = [
            c
            for frame in raw["rounds"][1:]
            for k, c in zip(LENGTHS, frame["outcome"]["counts"], strict=True)
            if group in ("all", str(k))
        ]
        assert sum(counts["n"]) == row["size"]
        assert counts["n"] == [row["size"] // 4] + [row["size"] // 20] * 15
        assert counts["edges"] == sum(c["edges"] for c in parts)
        for metric in ("flag", "split", "hit"):
            for index, n in enumerate(counts["n"]):
                hits = sum(c[metric][index] for c in parts)
                assert hits == counts[metric][index]
                p, lo, hi = row["ci"][metric][index]
                assert p == hits / n and 0 <= lo <= p <= hi <= 1
                # Score-test inversion independently characterizes the two limits.
                for end in (lo, hi):
                    if 0 < end < 1 and 0 < hits < n:
                        z = np.sqrt(n) * abs(end - p) / np.sqrt(end * (1 - end))
                        assert z == pytest.approx(1.959963984540054, rel=2e-9)
    if tier == "super":
        total = embedded[tier]["all"]["counts"]
        assert total["edges"] == 7338268
        assert total["flag"][0] == 1537 and total["split"][0] == 172735
        assert [total["hit"][3 + i * 5] for i in range(3)] == [41227, 83096, 74058]


def test_failed_visit_invalidates_comparison():
    raw = verify.read("medium")
    for change in (
        ("outcome", "counts", 0, "hit", 0, 1),
        ("outcome", "counts", 2, "edges", 4),
        ("outcome", "counts", 3, "split", 2, 4000),
        ("outcome", "output", "0" * 64),
        ("outcome", "input", raw["rounds"][0]["outcome"]["input"]),
        ("arms", "rust", "rust", 1999),
        ("arms", "stock", "rust", 1),
        ("arms", "control", "timings", 1, 0, 1),
        ("arms", "repeat", "timings", 0, 2, 0),
        ("arms", "repeat", "kib", 1),
        ("arms", "rust", "digest", "a" * 64),
        ("warmup", True),
        ("draw", 2),
    ):
        d = deepcopy(raw)
        obj = d["rounds"][1]
        for name in change[:-2]:
            obj = obj[name]
        obj[change[-2]] = change[-1]
        with pytest.raises(ValueError):
            verify.check_result("medium", d)


@pytest.mark.parametrize("n", (1, 2, 20, 100000, 500000))
def test_closed_wilson_interval(n):
    assert verify.wilson(0, n)[1] == 0
    assert verify.wilson(n, n)[2] == 1
    for hits, count in ((-1, n), (n + 1, n), (0, 0)):
        with pytest.raises(ValueError):
            verify.wilson(hits, count)
