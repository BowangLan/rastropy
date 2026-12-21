"""Recompute every public FITS timing pair and check archived failure gates."""

import json
import re
from copy import deepcopy
from itertools import permutations
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.development346 import charts, report


@pytest.fixture(scope="module")
def jobs():
    return report.load()


def test_archive_and_interactive_fits_charts(jobs):
    html = (report.HERE / "compare.html").read_text()
    assert "<script src=" not in html and "<link " not in html
    assert html == charts.interactive(charts.panels(jobs))
    groups = json.loads(html.split("const inputs=", 1)[1].split(";\n", 1)[0])
    assert set(groups) == {"job", "write"}
    for key, group in groups.items():
        sizes = list(report.SIZES)
        if key == "write":
            sizes.append("stress")
        assert [row["size"] for row in group["rows"]] == sizes
        labels = []
        for row in group["rows"]:
            size = row["size"]
            stress = size == "stress"
            method = "write" if key == "write" else "fits job"
            order = (
                ["stock", "repeat", "rust"] if stress else ["stock", "repeat", "previous", "rust"]
            )
            times = []
            for job in jobs:
                data = job["super"]["stress"] if stress else job[size]
                rounds = data["rounds"][1:]
                if stress:
                    assert {tuple(v["arm"] for v in group) for group in rounds} == set(
                        permutations(order)
                    )
                host = []
                for visits in rounds:
                    ns = {v["arm"]: v["ns"] if stress else v["ns"][method] for v in visits}
                    host.append([ns[arm] for arm in order])
                times.append(host)
            raw = np.asarray(times)
            assert raw.shape == (4, 6 if stress else 8, len(order), 2)
            for clock in (0, 1):
                t = raw[:, :, :, clock]
                assert np.array_equal(report.timings(jobs, size, method, clock), t)
                n = t.shape[1]
                idx = np.random.default_rng(346202612).integers(n, size=(10000, 4, n))
                stats = report.metrics(t, method)
                if not clock:
                    assert stats.items() <= row.items()
                    if row["stable"]:
                        labels.append(f"{row['ratio']:.2f}×")
                for i, arm in enumerate(order):
                    assert stats["scoped" if arm == "rust" else arm] == np.median(t[:, :, i]) / 1e6
                pairs = [
                    (0, 1, stats["control"]),
                    (0, -1, [stats[k] for k in ("ratio", "low", "high")]),
                ]
                if not stress:
                    pairs.append((2, -1, stats["additional"]))
                for a, b, value in pairs:
                    ratios = t[:, :, a] / t[:, :, b]
                    trials = np.hstack([ratios[i][idx[:, i]] for i in range(4)])
                    bounds = np.percentile(np.median(trials, axis=1), [2.5, 97.5])
                    if b == 1:
                        assert stats["stable"] == (0.95 <= bounds[0] <= bounds[1] <= 1.05)
                    if stats["stable"] or b == 1:
                        assert value == [np.median(ratios), *bounds]
                    else:
                        assert value == [None] * 3
        for suffix in ("", "-mobile"):
            svg = ElementTree.parse(report.HERE / f"{key}{suffix}.svg")
            words = [v.text for v in svg.iter("{http://www.w3.org/2000/svg}text")]
            assert [s for s in words if s.endswith("×")] == labels
            assert words.count("Astropy") == words.count("Rastropy") == len(sizes)
            assert words.count("Selection") == (0 if key == "write" else len(sizes))
        home = (report.HERE.parents[2] / "docs/guide/fits.md").read_text()
        alt = re.search(rf'development346/{key}\.svg" alt="([^"]+)"', home)
        assert alt and re.findall(r"[\d.]+×", alt[1]) == labels


@pytest.mark.parametrize("shape", [(4, 6, 3), (4, 8, 4)])
def test_noisy_write_withholds_ratios(shape):
    sample = np.ones(shape)
    sample[:, :, 1] = 1.07
    m = report.metrics(sample, "write")
    assert not m["stable"] and m["scoped"] > 0
    assert [m[k] for k in ("ratio", "low", "high")] == [None] * 3
    assert m["additional"] in (None, [None] * 3)


@pytest.mark.parametrize(
    "damage",
    ["dispatch", "output", "order", "clock", "length", "columns", "hash", "stress dispatch"],
)
def test_rejects_changed_writer_evidence(jobs, damage):
    tiers = deepcopy(jobs[0])
    data = tiers["large"]
    big = tiers["super"]["stress"]
    if damage == "dispatch":
        del data["rounds"][0][-1]["routes"]["fits.table_write|rust|fixed"]
    elif damage == "output":
        data["rounds"][3][0]["observed"]["fits"] = "0" * 64
    elif damage == "order":
        big["rounds"][1].reverse()
    elif damage == "clock":
        ns = data["rounds"][1][2]["ns"]
        ns["write"][0] = ns["fits job"][0]
    elif damage == "length":
        big["rounds"][2][0]["length"] -= 1
    elif damage == "columns":
        big["columns"][0] = "0" * 64
    elif damage == "hash":
        big["rounds"][2][0]["fits"] = "0" * 64
    else:
        big["rounds"][0][-1]["routes"].clear()
    with pytest.raises(ValueError):
        report.validate(0, {"slot": 0, "tiers": tiers}, report.previous.load()[0])
