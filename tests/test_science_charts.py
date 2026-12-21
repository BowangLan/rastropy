"""Recompute savings and speeds from the actual matched clocks, including repeats."""

import json
import re
from statistics import median
from xml.etree import ElementTree

import numpy as np
import pytest

from scripts import science_charts as charts

ROOT = charts.ROOT
FIXTURES = {
    "notebook": ("353/kepler", 8, 2782026),
    "candidates": ("355/holdout", 8, 3552026),
    "blocks": ("294/super", 12, 2942026),
    "field": ("355/ztf", 8, 3552026),
}


def raw(key):
    return json.loads((ROOT / f"docs/benchmarks/development{FIXTURES[key][0]}.json").read_bytes())


def times(key):
    obs = raw(key)
    if key == "blocks":
        for r in obs["results"]["kepler"]["rounds"]:
            if r["warmup"]:
                continue
            by_name = {v["arm"]: v["timing"]["whole"][0] for v in r["samples"]}
            yield tuple(by_name[k] for k in "ABD")
        return
    names = ("stock", "control", "current")
    if key == "notebook":
        for r in obs["rounds"][1:]:
            yield tuple(r["samples"][k]["elapsed_ns"] for k in names)
        return
    for index in range(1, 9):
        archive = next(iter(obs.values()))
        by_name = {
            v["arm"]: v["elapsed_ns"] for v in archive["series"]["super"] if v["index"] == index
        }
        yield tuple(by_name[k] for k in names)


def test_generated_files_and_hero_example():
    for name, expected in charts.files().items():
        assert (charts.FOLDER / name).read_bytes() == expected.encode()
    text = (ROOT / "docs/guide/blocks.md").read_text()
    code = text.split("### Try Bayesian Blocks", 1)[1].split("```python\n", 1)[1].split("```", 1)[0]
    ns = {}
    exec(compile(code, "docs/guide/blocks.md", "exec"), ns)
    assert list(ns["fast"]) == list(ns["original"]) == [0.0, 39.5, 79.5, 119.0]
    assert len(ns["calls"]) == 1 and sum(ns["calls"].values()) == 1
    operation, backend, reason = next(iter(ns["calls"]))
    assert operation == "stats.bayesian_blocks"
    assert backend == "astropy" or (backend, reason) == ("rust", "measures")
    home = (ROOT / "README.md").read_text()
    assert "## Common Astropy calls" in home
    assert "docs/guide/blocks.md#try-bayesian-blocks" in home
    assert "docs/guide/eclipses.md#what-changes-in-the-search" in home
    text = (ROOT / "docs/guide/eclipses.md").read_text()
    assert "6,535,967 periods" in text and "0.004 to 0.1 days" in text
    assert "../benchmarks/keller-bls/README.md" in text


@pytest.mark.parametrize("key", FIXTURES)
def test_interactive_chart_saved_seconds_and_svg_bars(key):
    page = (charts.FOLDER / "compare.html").read_text()
    assert "<script src=" not in page
    payload = re.search(r'<script type="application/json" id="records">(.*?)</script>', page)
    records = {r["id"]: r for r in json.loads(payload.group(1))}
    assert records.keys() == FIXTURES.keys()
    entry = records[key]
    _, n, seed = FIXTURES[key]
    pairs = list(times(key))
    assert len(pairs) == n == entry["rounds"]
    assert seed == entry["seed"]
    np.testing.assert_array_equal(np.array(pairs) / 1e9, entry["times"])
    stock, repeat, current = zip(*pairs, strict=True)
    assert [entry[k] for k in ("stock", "repeat", "current")] == [
        median(t) / 1e9 for t in (stock, repeat, current)
    ]
    indices = np.random.default_rng(seed).integers(0, n, size=(10_000, n))
    for metric, values in [
        ("speed", [a / c for a, b, c in pairs]),
        ("control", [a / b for a, b, c in pairs]),
        ("saved", [(a - c) / 1e9 for a, b, c in pairs]),
    ]:
        draw = np.median(np.take(values, indices), axis=1)
        ref = [median(values), *np.quantile(draw, [0.025, 0.975])]
        np.testing.assert_allclose(ref, entry[metric], rtol=2e-15, atol=0)
    assert entry["control"][1] >= 0.95 and entry["control"][2] <= 1.05
    home = (ROOT / "docs/guide/eclipses.md").read_text()
    for suffix, total in [("", 281), ("-mobile", 166)]:
        svg = "light-curves" + suffix + ".svg"
        assert "../science/" + svg in home
        tree = ElementTree.parse(charts.FOLDER / svg)
        row = tree.find(f'.//{{*}}g[@id="{key}"]')
        bars = row.findall("{*}rect")
        assert [b.get("class") for b in bars] == ["stock", "current"]
        assert bars[0].get("x") == bars[1].get("x")
        for series, bar in zip((stock, current), bars, strict=True):
            assert float(bar.get("width")) == pytest.approx(
                total * median(series) / 35e9, abs=5.1e-8
            )
        text = "".join(row.itertext())
        assert f"{entry['saved'][0]:.2f} s" in text
        assert f"{entry['speed'][0]:.2f}×" in home and f"{entry['speed'][0]:.2f}×" in text
    for k in ("archive", "source", "link"):
        assert (ROOT / entry[k]).is_file()


@pytest.mark.parametrize("key", FIXTURES)
def test_chart_rejects_missing_or_different_science(key):
    obs = raw(key)
    if key == "blocks":
        obs["results"]["kepler"]["rounds"][-1]["samples"][-1]["output"]["product"] = "wrong"
    elif key == "notebook":
        obs["rounds"][2]["checks"]["stock-current"]["selected_observations_match"] = False
    else:
        obs = next(iter(obs.values()))
        if key == "field":
            obs["series"]["super"].pop()
        else:
            obs["series"]["super"][-1]["output"]["sha256"] = "wrong"
    with pytest.raises(ValueError):
        list(charts.paired_records(key, obs))
