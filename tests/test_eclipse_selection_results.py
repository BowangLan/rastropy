"""Cross-check the exported eclipse decisions, exact masks and paired costs offline."""

import base64
import json
import re
from collections import Counter, defaultdict
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.eclipse_selection import analysis, charts, graphic, report, signals, verify
from docs.benchmarks.eclipse_selection.sample import HERE


@pytest.fixture(scope="module")
def data():
    text = (HERE / "compare.html").read_text()
    (payload,) = re.findall(r'<script type="application/json" id="records">(.*?)</script>', text)
    content = json.loads(payload)
    assert not content["counts"].get("draft")
    assert "src=" not in text and "__DATA__" not in text
    return content


def test_source_identity_and_decisions(data):
    names = signals.sources()
    rows = data["rows"]
    assert len(rows) == len(data["folds"]) == 384
    assert [(r["index"], r["source"], r["case"]) for r in rows] == [
        (i, source, k) for i, source in enumerate(names) for k in signals.CASES
    ]
    assert [r["index"] for r in rows if not r["eligible"]] == [36]
    for r, packed in zip(rows, data["folds"], strict=True):
        if not r["eligible"]:
            assert packed == [None, None]
            assert r["case"] == "limit4" and r["n"] == 97 and r["lost"] == 4
            assert r["stock_cpu_ns"] is r["rust_cpu_ns"] is None
            assert not any(r[k] for k in ("hit", "passes", "confirmed", "periods"))
            continue
        assert r["passes"] == (r["variance_ratio"] >= 1.5 and r["skew"] > 0 and r["faint"] >= 5)
        period = r["days"]
        veto = min(abs(period - p) for p in (0.02, 0.1)) <= 0.0005
        post = r["in_transit"] >= 5 and 2 * r["duration"] <= period and not veto
        assert r["post"] == post
        assert r["hit"] == (post and (r["injected_days"] is None or r["steps"] <= 1))
        if r["phase_den"] is not None:
            num, den = int(r["phase_num"]), int(r["phase_den"])
            assert 0 <= num <= den and den > 0 and r["phase_tail"] == num / den
            assert r["phase_sum"] > 0 and 5 <= r["phase_inside"] <= r["later"] - 5
            assert r["phase_support"] == (1280 * num <= den)
        else:
            assert not r["phase_support"]
        assert r["confirmed"] == bool(r["hit"] and r["phase_support"])
        if r["minimum_tail"] is None:
            assert not r["threshold_attainable"] and not r["phase_support"]
            assert r["limit_reason"] in {"window", "coverage"}
        else:
            a, b = int(r["minimum_numerator"]), int(r["minimum_denominator"])
            assert 0 <= a <= b and b > 0 and r["minimum_tail"] == a / b
            assert r["threshold_attainable"] == (1280 * a <= b)
            if r["phase_tail"] is not None:
                assert a * int(r["phase_den"]) <= b * int(r["phase_num"])
            if r["phase_support"]:
                assert r["threshold_attainable"]

        for w, values in enumerate(packed):
            if w and not r["eligible_later"]:
                assert values is None
                continue
            raw = np.frombuffer(base64.b64decode(values, validate=True), dtype="u1")
            assert raw.size == 7 * r["later" if w else "n"]
            flags = raw.reshape(-1, 7)[:, 6]
            assert not np.any(flags & 128) and (flags % 4 < 3).all()
            assert np.count_nonzero(flags & 4) == r["phase_inside" if w else "in_transit"]
            if not w:
                assert np.count_nonzero(flags & 64) == r["flagged"]
            if r["injected_days"] is None:
                assert not np.any(flags & 56)
            else:
                expected = (
                    r["affected_later" if w else "affected"] - r["lost_later" if w else "lost"]
                )
                assert np.count_nonzero(flags & 16) == expected
                assert not np.any((flags & 32 != 0) & (flags & 16 == 0))


def test_cost_scope_and_band_routes(data):
    costs = defaultdict(list)
    bands = data["bands"]
    for b in bands:
        assert b["route"] == ("Astropy" if b["no_fit"] else "Rust")
        assert not b["no_fit"] or b["supplemental"]
        assert 0 <= b["first"] < b["periods"]
        costs[b["index"], b["case"]].append(b)
    count = data["counts"]
    assert len(bands) == 766 and len(costs) == count["eligible"] == 383
    assert sum(b["periods"] for b in bands) == 4_731_207_631
    assert sum(b["no_fit"] for b in bands) == count["no_fit"]
    assert Counter(b["route"] for b in bands) == {
        "Astropy": count["delegated"],
        "Rust": count["native"],
    }
    for row in data["rows"]:
        parts = costs.get((row["index"], row["case"]), [])
        if not row["eligible"]:
            assert not parts
            continue
        assert [p["band"] for p in parts] == ["short", "long"]
        assert all(p["job"] == row["job"] for p in parts)
        winner = max(parts, key=lambda b: b["power"])
        assert winner["band"] == row["selected"]
        if row["injected_days"] is not None:
            delta = abs(1 / row["days"] - 1 / row["injected_days"])
            assert row["steps"] == delta / winner["df"]
        for arm in ("stock", "rust"):
            for clock in ("cpu", "wall"):
                assert row[f"{arm}_{clock}_ns"] == sum(
                    b[f"{arm}_{op}_{clock}_ns"] for b in parts for op in ("grid", "search")
                )


def test_published_strategies(data):
    rows = data["rows"]
    for k, record in data["result"]["cases"].items():
        eligible = [r for r in rows if r["case"] == k and r["eligible"]]
        assert len(eligible) == 64 - (k == "limit4")
        for name, stats in record["strategies"].items():
            sample = [r for r in eligible if name == "all" or r["passes"] == (name == "screen")]
            assert stats["searches"] == len(sample)
            for total, field in (
                ("periods", "periods"),
                ("hits", "hit"),
                ("confirmed", "confirmed"),
                ("peaks", "post"),
                ("delegated", "delegated"),
            ):
                assert stats[total] == sum(r[field] for r in sample)
            for arm in ("stock", "rust"):
                for metric in ("cpu", "wall"):
                    key = f"{arm}_{metric}_ns"
                    assert stats[key] == sum(r[key] for r in sample)
        if k in signals.DEPTH:
            assert record["gain"]["rate"] == record["strategies"]["extra"]["hits"] / 64
        else:
            assert "gain" not in record
    assert data["result"] == analysis.summarize(rows)


def test_exported_views_and_sources(data):
    info = verify.registry()
    pairs, orphan = verify.assemble(info)
    assert len(orphan) == data["counts"]["unpaired"]
    bands = [b for p in pairs for b in analysis.band_records(p)]
    rows = analysis.panel(pairs)
    assert bands == data["bands"] and rows == data["rows"]
    summary = data["result"]
    for name, entries in (("stars", rows), ("bands", bands)):
        assert analysis.to_csv(entries).encode() == (HERE / f"{name}.csv").read_bytes()
    assert (HERE / "REPORT.md").read_text() == report.render(summary, rows, bands, data["counts"])
    expected = charts.interactive(rows, data["folds"], bands, summary, data["counts"])
    assert (HERE / "compare.html").read_text() == expected
    for mobile in (False, True):
        suffix = "-mobile.svg" if mobile else ".svg"
        for stem, svg in (
            ("recoveries", graphic.selection(summary, rows, mobile)),
            ("cost", graphic.cost(summary, mobile)),
        ):
            assert (HERE / (stem + suffix)).read_text() == svg
            root = ElementTree.fromstring(svg)
            assert root.attrib["role"] == "img"
            assert all(root.find("{*}" + x).text for x in ("title", "desc"))
