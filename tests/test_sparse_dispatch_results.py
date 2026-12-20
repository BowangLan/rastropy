"""Audit the six-worker comparison against each original survey draw."""

import json
import math
import re
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations
from statistics import median
from xml.etree import ElementTree as ET

import numpy as np
import pytest

from docs.benchmarks.sparse_dispatch import graphic, report, study, verify
from docs.benchmarks.sparse_dispatch.study import ARM, HERE, PAIRS
from docs.benchmarks.variability.study import CLOCKS, LENGTHS


@pytest.fixture(scope="module")
def rows():
    page = (HERE / "compare.html").read_text()
    match = re.search(r'<script type="application/json" id="records">(.+?)</script>', page)
    assert page.replace(match[1], "__ROWS__") == (HERE / "explorer.html").read_text()
    data = json.loads(match[1])
    assert tuple(data) == ("medium", "large", "super")
    return data


@pytest.mark.parametrize("key", ["medium", "large", "super"])
def test_pairings_agree_with_original_and_chart(key, rows):
    doc = verify.read(key)
    old = verify.earlier.read(key)
    rec = rows[key]
    assert doc["host"]["model"] == rec["host"]
    assert list(ARM) == rec["arms"] and list(CLOCKS) == rec["clocks"]
    assert [s["outcome"] for s in doc["rounds"]] == [s["outcome"] for s in old["rounds"]]
    draws = doc["rounds"][1:]
    placements = [r["order"] for r in draws]
    for col in zip(*placements, strict=True):
        counts = Counter(col)
        assert max(counts.values()) - min(counts.values()) <= 1
    adjacent = Counter(x for order in placements for x in pairwise(order))
    assert set(adjacent) == set(permutations(ARM, 2))
    assert max(adjacent.values()) - min(adjacent.values()) <= 1
    assert set(rec["groups"]) == {"all", *map(str, LENGTHS)}
    for group, r in rec["groups"].items():
        ids = list(range(5)) if group == "all" else [LENGTHS.index(int(group))]
        assert len(draws) == r["draws"]
        assert r["size"] == doc["size"] * len(ids) // 5
        assert r["counts"]["edges"] == sum(
            d["outcome"]["counts"][j]["edges"] for j in ids for d in draws
        )
        for measure in ("hit", "flag", "split"):
            total = sum((np.array(d["outcome"]["counts"][j][measure]) for d in draws for j in ids))
            np.testing.assert_array_equal(r["counts"][measure], total)
        for m, name in enumerate(ARM):
            assert r["mib"][name] == max(d["arms"][name]["kib"] for d in draws) / 1024
        for n, c in enumerate(CLOCKS):
            times = {}
            for m, arm in enumerate(ARM):
                t = np.array([sum(d["arms"][arm]["timings"][i][n] for i in ids) for d in draws])
                times[arm] = t
                assert t.sum() / 1e9 == r["seconds"][arm][c]
                assert t.tolist() == [s[m + 6 * n] for s in r["samples"]]
            for comp, (a, b, u, v) in PAIRS.items():
                stat = r["pairs"][comp][c]
                ratio = times[a] / times[u]
                assert median(ratio) == stat["ratio"][0]
                for method, repeat in [(a, b), (u, v)]:
                    assert median(times[method] / times[repeat]) == stat["checks"][method][0]
                ok = all(lo >= 0.95 and hi <= 1.05 for _, lo, hi in stat["checks"].values())
                assert (stat["decision"] == "Withheld") == (not ok)
                assert stat["hundred"] == (ok and stat["ratio"][1] >= 100)
                if group == "all" and c == "wall":
                    rng = np.random.default_rng(3882026)
                    samples = rng.choice(ratio, size=(10000, len(ratio)), replace=True)
                    bounds = np.percentile(np.median(samples, axis=1), [2.5, 97.5], method="linear")
                    np.testing.assert_array_equal(bounds, stat["ratio"][1:])


def test_primary_and_unstable_comparisons(rows):
    main = rows["super"]["groups"]["all"]
    current = main["pairs"]["current"]["wall"]
    assert current["hundred"] and [round(x, 2) for x in current["ratio"]] == [
        107.35,
        106.97,
        107.70,
    ]
    assert main["counts"]["edges"] == 7338268 and main["counts"]["flag"][0] == 1537
    assert main["counts"]["hit"][3::5] == [41227, 83096, 74058]
    assert round(main["pairs"]["change"]["wall"]["ratio"][0], 2) == 1.54
    earlier = rows["large"]["groups"]["all"]["pairs"]["change"]["wall"]
    assert earlier["decision"] == report.result(earlier) == "Withheld"
    assert (HERE / "REPORT.md").read_text() == report.report(rows)


@pytest.mark.parametrize("small", [False, True])
def test_svg_markers_on_log_time_scale_and_linear_fractions(rows, small):
    path = HERE / ("screening-mobile.svg" if small else "screening.svg")
    assert path.read_text() == graphic.plot(rows, small)
    root = ET.parse(path).getroot()
    assert "107.35×" in "".join(root.itertext())
    markers = [p for p in root.findall("{*}circle") if p.get("data-seconds")]
    start, end = (40, 360) if small else (173, 778)
    assert len(markers) == 6
    for idx, pt in enumerate(markers):
        name = ("rust", "stock")[idx % 2]
        t = list(rows.values())[idx // 2]["groups"]["all"]["seconds"][name]["wall"]
        assert float(pt.get("data-seconds")) == t and pt.get("class") == f"{name} point"
        assert float(pt.get("cx")) == pytest.approx(start + (end - start) * math.log10(10 * t) / 5)
    bars = root.findall("{*}rect")[1:]
    assert len(bars) == 6
    for i, value in enumerate((0.41227, 0.83096, 0.74058)):
        ratio = float(bars[2 * i + 1].get("width")) / float(bars[2 * i].get("width"))
        assert ratio == pytest.approx(value)


@pytest.mark.parametrize(
    "issue", ["order", "hit", "worker", "native", "earlier", "digest", "source"]
)
def test_worker_drift_and_outcome_mutation_fail(issue):
    doc = deepcopy(verify.read("medium"))
    frame = doc["rounds"][1]
    if issue == "order":
        frame["order"].reverse()
    elif issue == "hit":
        frame["outcome"]["counts"][0]["hit"][4] += 1
    elif issue == "worker":
        doc["workers"]["previous"]["pid"] = doc["workers"]["stock"]["pid"]
    elif issue == "native":
        doc["workers"]["earlier"]["native"] = "0" * 64
    elif issue == "earlier":
        doc["dispatch"]["prior"] = verify.CURRENT
    elif issue == "digest":
        frame["arms"]["rust"]["digest"] = "f" * 64
    else:
        doc["sources"]["combined"] = study.EARLIER
    with pytest.raises(ValueError):
        verify.check_result(doc, "medium")
