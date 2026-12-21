"""Independent checks on the 33 known systems, recovery rules and budget graphic."""

import json
import re
from copy import deepcopy
from itertools import accumulate
from statistics import median
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.keller_sample import analysis, charts, verify
from docs.benchmarks.keller_sample.archive import HERE
from docs.benchmarks.keller_sample.study import ARMS
from docs.benchmarks.record_checks import qualify


@pytest.fixture(scope="module")
def docs():
    return verify.all_records()


@pytest.fixture(scope="module")
def result(docs):
    files = charts.products(docs)
    for name, content in files.items():
        assert (HERE / name).read_bytes() == content.encode()
    page = files["compare.html"]
    assert "<script src=" not in page
    payload = re.search(r'<script type="application/json" id="records">(.*?)</script>', page)
    assert payload
    return json.loads(payload[1])


def test_population_and_labels(docs, result):
    rows = result["systems"]
    assert sum(t["n"] for t in rows) == 20879
    assert sum(t["clear"] for t in rows) == 20604
    assert sum(sum(t["grids"].values()) for t in rows) == 428_950_215
    assert len(docs) == len(rows) == 33
    assert sum(len(d["visits"]) for d in docs) == 132
    assert sum(r["pre"] for r in rows) == 29
    for d, r in zip(docs, rows, strict=True):
        assert r["ref"] == ("burdge" if r["table"] == "A4" else "keller")
        a, b = (d["science"]["bands"][k] for k in ("short", "long"))
        expected = a if a["peak"] >= b["peak"] else b
        assert r["peak"]["days"] == expected["ties"][0]["days"]
        assert r["ties"][0]["index"] == expected["winner"]
        assert r["peak"]["index"] == expected["winner"]
        assert r["selected"] == ("short" if expected is a else "long")
        for entry in r["labels"].values():
            offsets = [
                abs(1 / r["peak"]["days"] - k / entry["period"]) / r["df"] for k in (1, 2, 4)
            ]
            assert entry["steps"] == offsets
            assert entry["direct"] is (offsets[0] <= 1)
            assert entry["harmonic"] == next(
                (1 << j for j, x in enumerate(offsets) if x <= 1), None
            )
            assert entry["closest_equal"][0] == min(
                abs(1 / t["days"] - 1 / entry["period"]) / t["df"] for t in r["ties"]
            )
    scores = result["recovery"]
    assert scores["1_keller"]["n"] == 18
    assert scores["bounded"]["n"] == 15
    assert scores["A3_keller"]["n"] == scores["all_burdge"]["n"] == 9
    assert scores["A4_burdge"]["n"] == 6
    for metric in scores.values():
        assert metric["n"] == sum(metric[k] for k in ("direct", "twice", "four", "missed"))
        assert metric["kept"] + metric["gained"] == metric["relaxed"] <= metric["direct"]
        assert metric["other_tied"] <= metric["n"] - metric["direct"]
    for k in scores["all"]:
        assert scores["all"][k] == sum(
            scores[key][k] for key in ("1_keller", "A3_keller", "A4_burdge")
        )


def test_eclipse_membership_every_plotted_fold(docs, result):
    for row, d, fold in zip(result["systems"], docs, result["folds"], strict=True):
        assert len(fold["points"]) == row["n"]
        assert len(fold["fits"]) == len(row["ties"])
        time = np.array([p[0] for p in fold["points"]])
        assert time[0] == 0 and time[-1] == row["baseline"]
        assert sum(p[-1] == 0 for p in fold["points"]) == row["clear"]
        bands = d["science"]["bands"]
        first = bands[row["selected"]]["sha256"]["mask"]
        for peak, fit in zip(row["ties"], fold["fits"], strict=True):
            p = peak["days"]
            cycles = (time - fit["center"]) / p
            inside = np.abs(cycles - np.rint(cycles)) < fit["duration"] / (2 * p)
            assert np.flatnonzero(inside).tolist() == fit["inside"]
            tied = bands[peak["band"]]["ties"]
            expected = next(x["mask"] for x in tied if x["index"] == peak["index"])
            assert verify.digest(inside) == expected
            assert peak["same"] is (first == expected)


def test_readme_replay_and_fates_of_the_five_matches(result):
    home = (HERE.parents[2] / "docs/guide/eclipses.md").read_text()
    timing = result["costs"]["cpu"]
    assert timing["sum"]["decision"] == "Faster"
    assert f"{timing['sum']['ratio'][0]:.2f}× faster" in home
    for arm in ("stock", "rust"):
        assert f"{timing['seconds'][arm] / 60:.1f}" in home
    for name in ("budget.svg", "budget-mobile.svg", "README.md"):
        assert f"../benchmarks/keller_sample/{name}" in home
    assert (
        "https://raw.githubusercontent.com/BowangLan/rastropy/main/"
        "docs/benchmarks/keller_sample/compare.html"
    ) in home
    for hour, completed in (("1", 8), ("2", 16), ("4", 33)):
        costs = result["budgets"][hour]
        for arm, other in (("stock", "rust"), ("control", "repeat")):
            assert costs[arm]["indices"] == costs[other]["indices"][:completed]
            assert len(costs[other]["indices"]) == 33
            assert costs[arm]["hits"]["direct"] == (5 if completed == 33 else 2)
            assert costs[other]["hits"]["direct"] == 5
    rows = result["systems"]
    direct = [r for r in rows if r["labels"][r["ref"]]["direct"]]
    assert len(direct) == 5 and all(r["table"] == "1" and r["post"] for r in direct)
    assert [r["name"] for r in direct if not r["pre"]] == ["J1724+6044"]
    others = [r for r in rows if r not in direct and r["labels"][r["ref"]]["closest_equal"][0] <= 1]
    assert len(others) == 4 and all(r["table"] == "1" for r in others)
    assert all(p["same"] for r in others for p in r["ties"])


def test_readme_executable_comparison_restores_the_binding():
    from astropy.timeseries.periodograms.bls import methods

    before = methods.bls_impl
    home = (HERE.parents[2] / "docs/guide/eclipses.md").read_text()
    section = home.split("### What changes in the search?", 1)[1]
    code = section.split("```python\n", 1)[1].split("```", 1)[0]
    ns = {}
    exec(compile(code, "docs/guide/eclipses.md", "exec"), ns)
    assert before is methods.bls_impl and ns["scope"].restored
    assert ns["scope"].accepted + ns["scope"].declined == 1
    original, fast = ns["original"], ns["fast"]
    assert fast.period[fast.power.argmax()] == 0.05
    assert type(original) is type(fast) and list(original) == list(fast)
    for key, value in original.items():
        actual = fast[key]
        if isinstance(value, np.ndarray):
            assert value.dtype == actual.dtype and value.shape == actual.shape
            assert value.tobytes() == actual.tobytes()
        else:
            assert actual == value


def test_paired_clocks_and_repetitions(docs, result):
    draws = analysis.intervals()
    assert draws.shape == (10000, 33)
    for shard in range(5):
        np.testing.assert_array_equal((draws % 5 == shard).sum(axis=1), len(range(shard, 33, 5)))
    for column, clock in enumerate(("wall", "cpu")):
        times = {k: [] for k in ARMS}
        for d in docs:
            for entry in d["visits"]:
                op = entry["clocks"]
                included = [op["read"]] + [
                    op[b][s] for b in ("short", "long") for s in ("grid", "search")
                ]
                times[entry["arm"]].append(sum(v[column] for v in included))
        summary = result["costs"][clock]
        assert summary["seconds"] == {k: sum(v) / 1e9 for k, v in times.items()}
        for key in ("sum", "median"):
            stats = summary[key]
            for a, b in (("stock", "rust"), ("stock", "control"), ("rust", "repeat")):
                ratio = stats["ratio"] if b == "rust" else stats["checks"][a]
                left, right = times[a], times[b]
                center = (
                    sum(left) / sum(right)
                    if key == "sum"
                    else median(x / y for x, y in zip(left, right, strict=True))
                )
                assert ratio[0] == center
                assert ratio[1] <= ratio[2]
            controls = stats["checks"].values()
            stable = all(c[1] >= 0.95 and c[2] <= 1.05 for c in controls)
            assert (stats["decision"] == "Withheld") is (not stable)
            if not stable and clock == "cpu" and key == "sum":
                assert result["decision"] == "Ratio withheld"
    for k in ARMS:
        assert (
            result["costs"]["peak"][k]
            == max(v["kib"] for d in docs for v in d["visits"] if v["arm"] == k) / 1024
        )


def test_budget_and_linear_bar_scales(result):
    order = np.random.default_rng(3832026).permutation(33).tolist()
    assert result["order"] == order
    rows = result["systems"]
    for suffix in ("", "-mobile"):
        svg = ElementTree.parse(HERE / f"budget{suffix}.svg")
        stock, rust = [
            float(svg.find(f".//*[@id='time-{key}']").get("width")) for key in ("stock", "rust")
        ]
        total = result["costs"]["cpu"]["seconds"]
        assert stock / rust == pytest.approx(total["stock"] / total["rust"])
        for hour in [1, 2, 4]:
            for arm in ARMS:
                totals = accumulate(rows[i]["cpu"][arm] for i in order)
                n = sum(v <= hour * 3_600_000_000_000 for v in totals)
                budget = result["budgets"][str(hour)][arm]
                assert budget["indices"] == order[:n]
                assert budget["ns"] == sum(rows[i]["cpu"][arm] for i in order[:n])
                matches = [rows[i]["labels"][rows[i]["ref"]]["direct"] for i in order[:n]]
                assert budget["hits"]["direct"] == sum(matches)
                if arm in ("stock", "rust"):
                    g = svg.find(f".//*[@id='budget-{hour}-{arm}']")
                    blocks = g.findall("{*}rect")
                    assert len(blocks) == 33
                    assert [b.get("class") for b in blocks] == [
                        arm if hit else arm + " pale" for hit in matches
                    ] + ["off"] * (33 - n)
                    assert len(g.findall("{*}circle")) == sum(matches)


def test_budget_fits_exactly_and_does_not_skip():
    rows = [
        {
            "index": i,
            "cpu": {"stock": 1},
            "labels": {"keller": {"harmonic": 1, "direct": True}},
            "ref": "keller",
            "pre": True,
            "post": True,
        }
        for i in range(33)
    ]
    for r in rows:
        r["labels"]["keller"]["period"] = 0.05
    first, second, *_ = analysis.ORDER
    rows[first]["cpu"]["stock"] = analysis.NS_PER_HOUR
    rows[second]["cpu"]["stock"] = analysis.NS_PER_HOUR + 1
    assert analysis.budget(rows, "stock", 0)["indices"] == []
    assert analysis.budget(rows, "stock", 1)["indices"] == [first]
    assert analysis.budget(rows, "stock", 2)["indices"] == [first]
    assert len(analysis.budget(rows, "stock", 3)["indices"]) == 33
    with pytest.raises(ValueError, match="budget"):
        analysis.budget(rows, "stock", -1)


def test_rounding_intervals_and_controls():
    # Written as 0.10 d with nearest rounding. The first printed endpoint is 0.095.
    rounded = analysis.residuals(0.096, 0.001, 0.001, 500, "0.10")[0]
    assert rounded["minimum"] == 0 and rounded["within_rounding"]
    different = analysis.residuals(0.096, 0.001, 0.001, 500, "0.10000")[0]
    assert different["minimum"] > 1 and not different["within_rounding"]
    assert rounded["widths"] == different["widths"]
    assert analysis.residuals(0.125, 0.5, 0.001, 365, "21600", 86400)[1]["drift"] == 0
    controls = [[1, 0.95, 1.05]] * 2
    assert qualify([10, 9, 11], controls) == "Faster"
    assert qualify([10, 9, 11], [controls[0], [1, 0.95, np.nextafter(1.05, 2)]]) == "Withheld"
    assert qualify([1.05, 1.01, 1.1], controls) == "Inconclusive"
    assert qualify([1.06, 1, 1.1], controls) == "Inconclusive"


@pytest.mark.parametrize("index", [-1, 33, True, 0.0, None])
def test_rejects_invalid_target(index):
    with pytest.raises(ValueError, match="target index"):
        verify.read(index)


@pytest.mark.parametrize(
    "field,value",
    [
        (("host", "cpus"), [0, 1]),
        (("host", "revision"), "f" * 40),
        (("run",), "12345"),
        (("attempt",), "2"),
        (("complete",), False),
        (("visits", 0, "clocks", "read", 1), 0),
        (("visits", 1, "arm"), "tampered"),
        (("visits", 2, "output"), "f" * 64),
        (("science", "initial", "epochs"), 0),
        (("science", "bands", "short", "true"), 5),
        (("science", "bands", "long", "sha256", "mask"), "e" * 64),
        (("science", "bands", "long", "candidate", "center"), -2.0),
        (("science", "bands", "short", "df"), 1.0),
        (("science", "bands", "long", "winner"), -1),
        (("science", "bands", "long", "ties", 0, "days"), 0.1),
        (("science", "decision", "labels", "keller", "direct"), None),
    ],
)
def test_rejects_corruption_after_decoding(docs, field, value):
    record = deepcopy(docs[1])
    parent = record
    for key in field[:-1]:
        parent = parent[key]
    assert parent[field[-1]] != value
    parent[field[-1]] = value
    if field[0] == "science":
        # Even if a changed result were copied into all four visits, recheck the science.
        for visit in record["visits"]:
            visit["output"] = verify.digest(verify.canonical(record["science"]))
    with pytest.raises(ValueError):
        verify.check_result(record, 1)


def test_record_pins_are_checked(monkeypatch, tmp_path, docs):
    # Even a plausible positive clock change must break the recorded digest.
    altered = deepcopy(docs[0])
    altered["visits"][0]["clocks"]["short"]["search"][0] += 1
    (tmp_path / "target00.json").write_bytes(verify.canonical(altered) + b"\n")
    monkeypatch.setattr(verify, "HERE", tmp_path)
    with pytest.raises(ValueError, match="hosted record"):
        verify.read(0)
