"""Cross-check both Rust baselines against the raw SDSS measurements."""

import json
from copy import deepcopy
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.development359 import analysis
from docs.benchmarks.development359.charts import data
from scripts.benchmark_charts import ROOT, measurements


@pytest.mark.parametrize("tier", analysis.SIZES)
def test_jackknife_clocks_and_controls(tier):
    raw = analysis.read(tier)
    tab = data()[tier]
    html = (analysis.HERE / "compare.html").read_text()
    payload = html.split('id="timings" type="application/json">', 1)[1].split("</script>", 1)[0]
    assert json.loads(payload)[tier] == json.loads(json.dumps(tab))
    assert len(raw["samples"]) == 12
    for case, row in zip(("survey", "mean", "median", "std"), tab, strict=True):
        series = {}
        for name in ("stock", "prior", "control", "current"):
            clocks = [block["arms"][name][case] for block in raw["samples"]]
            series[name] = np.array([c["wall"] / c["count"] for c in clocks])
            assert row["times"][name] == np.median(series[name]) / 1e6
        for key, num, den in (
            ("stock", "stock", "current"),
            ("prior", "prior", "current"),
            ("control", "stock", "control"),
        ):
            ratio = series[num] / series[den]
            rng = np.random.default_rng(2842026)
            draws = np.sort(ratio[rng.integers(0, 12, size=(10000, 12))], axis=1)
            interval = np.percentile((draws[:, 5] + draws[:, 6]) / 2, [2.5, 97.5])
            assert tuple(row[key]) == (np.median(ratio), *interval)
        visual = measurements(359, case, tier)
        assert visual["previous"] == row["times"]["prior"]
        assert visual["ratio"] == row["stock"][0]
        assert tuple(visual["repeat_interval"]) == row["control"][1:]


def test_variance_charts_withhold_both_gains_on_wide_stock_control():
    d = deepcopy(analysis.read("large"))
    for sample in d["samples"]:
        sample["arms"]["control"]["survey"]["wall"] *= 2
    r = analysis.results(d)["survey"]
    assert r["stock"][0] > 100
    assert r["decision"] == r["incremental"] == "Unstable"
    for base in ("stock", "prior"):
        assert analysis.for_chart(r, base=base)["ratio"] is None


@pytest.mark.parametrize("name", ["sdss-files", "sdss-stats"])
def test_variance_figures_keep_three_linear_bars_per_row(name):
    tabs = data()
    if name == "sdss-files":
        rows = [tab[0] for tab in tabs.values()]
    else:
        rows = tabs["super"][1:]
    for suffix, width in (("", 220), ("-mobile", 148)):
        root = ElementTree.parse(ROOT / f"assets/{name}{suffix}.svg").getroot()
        assert "100.0% saved" not in "".join(root.itertext())
        if name == "sdss-stats":
            assert ">99.9% saved" in "".join(root.itertext())
        for group, row in zip(root.findall("{*}g"), rows, strict=True):
            bars = group.findall("{*}rect")
            assert [b.get("class") for b in bars] == ["stock", "previous", "scoped"]
            assert f"{row['stock'][0]:.2f}×" in "".join(group.itertext())
            times = row["times"]
            for bar, key in zip(bars, ("stock", "prior", "current"), strict=True):
                assert float(bar.get("width")) == round(width * times[key] / times["stock"], 3)
