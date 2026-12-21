"""Check both Table.loc key types against the archived visits and byte oracles."""

import json
import re
from copy import deepcopy
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.development348 import charts, report


@pytest.fixture(scope="module")
def jobs():
    return report.load()


def test_direct_selection_and_job_charts(jobs):
    page = (report.HERE / "compare.html").read_text()
    assert page == charts.interactive(list(charts.panels(jobs)))
    assert "<script src=" not in page and "<link " not in page
    assert "direct=False" in page and "accelerate_indexed_slicing()" in page
    inputs = json.loads(page.split("const inputs=", 1)[1].split(";\n", 1)[0])
    assert [p["size"] for p in inputs] == ["medium", "large", "super"]
    rng = np.random.default_rng(348202612)
    samples = rng.integers(8, size=(10000, 4, 8))
    for panel in inputs:
        size = panel["size"]
        turns = [(k, op) for k in ("names", "ids") for op in ("selection", "fits job")]
        assert [(r["key"], r["operation"]) for r in panel["rows"]] == turns
        labels = []
        for row in panel["rows"]:
            key = size + ("_id" if row["key"] == "ids" else "")
            task = row["operation"]
            arms = ["stock", "repeat", "previous", "rust"]
            times = []
            for job in jobs:
                host = []
                for group in job[key]["rounds"][1:]:
                    visits = {v["arm"]: v["ns"][task] for v in group}
                    host.append([visits[a] for a in arms])
                times.append(host)
            raw = np.asarray(times)
            assert raw.shape == (4, 8, 4, 2)
            for clock in (0, 1):
                t = raw[:, :, :, clock]
                assert np.array_equal(report.timings(jobs, key, task, clock), t)
                stats = report.metrics(t, task)
                if not clock:
                    stats.pop("label")
                    assert stats.items() <= row.items()
                    if row["stable"]:
                        labels.append(f"{row['ratio']:.2f}×")
                for i, k in enumerate(["stock", "repeat", "previous", "scoped"]):
                    assert stats[k] == np.median(t[:, :, i]) / 1e6
                for a, b, value in (
                    (0, 1, stats["control"]),
                    (0, 3, [stats["ratio"], stats["low"], stats["high"]]),
                    (2, 3, stats["additional"]),
                ):
                    ratios = t[:, :, a] / t[:, :, b]
                    trials = np.hstack([ratios[i][samples[:, i]] for i in range(4)])
                    bounds = np.percentile(np.median(trials, axis=1), [2.5, 97.5])
                    if b == 1:
                        assert stats["stable"] == (0.95 <= bounds[0] <= bounds[1] <= 1.05)
                    if b == 1 or stats["stable"]:
                        assert value == [np.median(ratios), *bounds]
                    else:
                        assert value == [None] * 3
        for suffix in ("", "-mobile"):
            tree = ElementTree.parse(report.HERE / f"{size}{suffix}.svg")
            words = [e.text for e in tree.iter("{http://www.w3.org/2000/svg}text")]
            assert [s for s in words if s.endswith("×")] == labels
            assert words.count("Astropy") == words.count("List") == words.count("Rastropy") == 4
        if size == "large":
            home = (report.HERE.parents[2] / "docs/guide/catalogs.md").read_text()
            alt = re.search(r'development348/large\.svg" alt="([^"]+)"', home)
            assert alt and re.findall(r"[\d.]+×", alt[1]) == labels


def test_noisy_direct_control_is_suppressed(jobs):
    sample = np.ones((4, 8, 4))
    sample[:, :, 1] *= 1.08
    m = report.metrics(sample, "selection")
    assert not m["stable"]
    assert [m["ratio"], m["low"], m["high"]] == m["additional"] == [None] * 3
    panel = next(charts.panels(jobs))
    panel["rows"][0].update(m)
    assert "Noisy repeat" in charts.graphics(panel, False)


@pytest.mark.parametrize(
    "damage",
    ["route", "count", "key", "query", "source labels", "index", "clock", "round", "out", "file"],
)
def test_direct_archive_rejects_damaged_visits(jobs, damage):
    data = deepcopy(jobs[0])
    case = data["super_id"]
    groups = case["rounds"]
    obs = groups[-1][0]["observed"]
    corrupt = "0" * 64
    if damage == "route":
        groups[0][-1]["routes"].pop("table.index_lookup.rows|rust|array")
    elif damage == "count":
        next(r for r in groups[2] if r["arm"] == "rust")["relabel"]["list_gathers"] = 1
    elif damage == "key":
        case["info"]["key"] = "name"
    elif damage == "query":
        obs["query"] = corrupt
    elif damage == "source labels":
        obs["input"][-1] = corrupt
    elif damage == "index":
        obs["output"][-1] = corrupt
    elif damage == "clock":
        ns = groups[7][1]["ns"]
        ns["fits job"][0] = ns["selection"][0]
    elif damage == "round":
        groups[3].reverse()
    elif damage == "out":
        obs["output"][0] = corrupt
    else:
        obs["fits"] = corrupt
    with pytest.raises(ValueError):
        report.validate(0, dict(slot=0, tiers=data), report.previous.load()[0])


@pytest.fixture(scope="module")
def controls():
    return charts.order_report.load()


def test_byte_order_comparisons_recompute_intervals(controls):
    order = charts.order_report
    indices = np.random.default_rng(348202612).integers(8, size=(10000, 4, 8))
    page = (report.HERE / "compare.html").read_text()
    inputs = json.loads(page.split("const inputs=", 1)[1].split(";\n", 1)[0])
    native_labels = []
    for panel in inputs:
        tier = panel["size"]
        assert panel["controls"] == list(order.rows(controls, tier))
        for clock in range(2):
            raw = {}
            for row in panel["controls"]:
                by_host = []
                for host in controls:
                    rounds = []
                    for group in host[tier]["rounds"][1:]:
                        calls = {
                            v["arm"]: v["ns"][clock] for v in group if v["case"] == row["case"]
                        }
                        rounds.append([calls[k] for k in ("stock", "repeat", "previous", "rust")])
                    by_host.append(rounds)
                values = np.asarray(by_host)
                raw[row["case"]] = values
                assert values.shape == (4, 8, 4)
                assert np.array_equal(values, order.matrix(controls, tier, row["case"], clock))
                if not clock and row["stable"]:
                    assert row["ratio"] == np.median(values[:, :, 0] / values[:, :, 3])
                    if row["case"] == "native":
                        native_labels.append(f"{row['ratio']:.2f}×")
            valid = all(
                report.metrics(raw[k], "selection")["stable"]
                for k in ("native_sample", "fits_sample")
            )
            for arm, interval in zip((0, 3), order.difference(controls, tier, clock), strict=True):
                ratios = raw["fits_sample"][:, :, arm] / raw["native_sample"][:, :, arm]
                draws = np.hstack([ratios[i][indices[:, i]] for i in range(4)])
                low, high = np.percentile(np.median(draws, axis=1), [2.5, 97.5])
                assert interval == ([np.median(ratios), low, high] if valid else [None] * 3)
    for suffix in ("", "-mobile"):
        tree = ElementTree.parse(report.HERE / f"native{suffix}.svg")
        words = [e.text for e in tree.iter("{http://www.w3.org/2000/svg}text")]
        assert [s for s in words if s.endswith("×")] == native_labels


@pytest.mark.parametrize("damage", ["order", "dtype", "key", "count", "clock", "dispatch"])
def test_rejects_changed_byte_order_evidence(controls, damage):
    order = charts.order_report
    reference = json.loads((order.HERE / "order-reference.json").read_bytes())
    data = deepcopy(controls[0])
    t = data["super"]
    if damage == "order":
        t["rounds"][3].reverse()
    elif damage == "dtype":
        t["fixtures"]["fits_sample"]["endian"] = "<i8"
        reference["super"]["fits_sample"]["endian"] = "<i8"
    elif damage == "key":
        t["fixtures"]["native"]["keys"] = "0" * 64
    elif damage == "count":
        t["rounds"][1][1]["counts"]["other"] = 1
    elif damage == "clock":
        t["rounds"][4][2]["ns"][0] = 0
    else:
        next(x for x in t["rounds"][0] if x["arm"] == "rust")["routes"].clear()
    with pytest.raises(ValueError):
        order.verify(0, dict(slot=0, tiers=data), reference, report.previous.load()[0])


def test_direct_match_limit_archive():
    saved = json.loads((report.HERE / "boundaries.json").read_bytes())
    assert saved.keys() == {"4000000", "4000001"}
    for n, visits in saved.items():
        a, b = visits["stock"], visits["direct"]
        assert a["rows"] == b["rows"] == int(n)
        for key in ("result", "source", "order"):
            assert a[key] == b[key]
        assert not a["events"] and not a["counters"]
        if int(n) == 4_000_000:
            assert b["events"] == {
                "table.index_lookup|rust|1": 1,
                "table.index_lookup.rows|rust|array": 1,
                "table.gather.records|rust|packed": 1,
            }
            assert b["counters"]["accepted"] == b["counters"]["direct_gathers"] == 1
        else:
            assert not b["events"] and not b["counters"]
