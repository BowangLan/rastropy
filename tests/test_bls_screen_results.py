"""Independent arithmetic, control failures and budget boundaries of the 33-star study."""

import csv
import io
import json
from copy import deepcopy
from statistics import median
from xml.etree import ElementTree as ET

import pytest

from docs.benchmarks.bls_screen import analysis as a
from docs.benchmarks.bls_screen import charts, study, verify
from docs.benchmarks.keller_sample import analysis as prior


@pytest.fixture(scope="module")
def docs():
    return verify.all_records()


@pytest.fixture(scope="module")
def result(docs):
    return a.analyze(docs)


def test_repeats_use_the_same_data_and_own_binary(docs):
    assert len(docs) == 33
    assert sum(len(d["visits"]) for d in docs) == 198
    for d in docs:
        expected = d["binaries"]
        assert expected["preview"]["native"] != expected["current"]["native"]
        assert [v["arm"] for v in d["visits"]] == d["order"]
        assert len({v["output"] for v in d["visits"]}) == 1
        for v in d["visits"]:
            arm = v["arm"]
            key = {
                "rust": "current",
                "repeat": "current",
                "preview": "preview",
                "second": "preview",
            }.get(arm)
            assert v["native"] == (expected[key]["native"] if key else None)


def test_reconstruct_every_cost_and_median_independently(docs, result):
    assert result["recovery"]["all"]["direct"] == 5
    for position, key in enumerate(("wall", "cpu")):
        times = {a: [] for a in study.ARMS}
        for row, d in zip(result["systems"], docs, strict=True):
            for v in d["visits"]:
                c = v["clocks"]
                total = c["read"][position]
                for k in ("short", "long"):
                    total += c[k]["grid"][position] + c[k]["search"][position]
                assert total == row[key][v["arm"]]
                times[v["arm"]].append(total)
        costs = result["costs"][key]
        assert costs["seconds"] == {k: sum(v) / 1e9 for k, v in times.items()}
        for k in a.BASES:
            expected = sum(times[k]) / sum(times["rust"])
            typical = median(x / y for x, y in zip(times[k], times["rust"], strict=True))
            assert costs["sum"]["scores"][k]["ratio"][0] == expected
            assert costs["median"]["scores"][k]["ratio"][0] == typical
            for kind in ("sum", "median"):
                stats = costs[kind]
                stable = all(
                    0.95 <= stats["controls"][q][1] <= stats["controls"][q][2] <= 1.05
                    for q in (k, "rust")
                )
                assert (stats["scores"][k]["decision"] == "Withheld") == (not stable)


def test_preview_noise_only_disqualifies_that_comparison(result):
    rows = deepcopy(result["systems"])
    for row in rows:
        for key in prior.CLOCKS:
            for arm, repeat in a.CHECKS.items():
                row[key][repeat] = row[key][arm] * (2 if arm == "preview" else 1)
    for clock in prior.CLOCKS:
        stats = a.summary(rows)[clock]
        for kind in ("sum", "median"):
            assert stats[kind]["scores"]["preview"]["decision"] == "Withheld"
            assert stats[kind]["scores"]["stock"]["decision"] != "Withheld"
            assert stats[kind]["controls"]["preview"] == [0.5, 0.5, 0.5]


def test_no_partial_next_star_and_equality_boundary(result):
    rows = result["systems"]
    assert len(set(prior.ORDER)) == len(rows)
    for arm in study.ARMS:
        ns = 0
        for pos, idx in enumerate(prior.ORDER, 1):
            ns += rows[idx]["cpu"][arm]
            for minutes in a.MINUTES:
                record = result["budgets"][str(minutes)][arm]
                finished = ns <= minutes * 60_000_000_000
                assert (idx in record["indices"]) == finished
                assert (len(record["indices"]) >= pos) == finished
        for minutes in a.MINUTES:
            record = result["budgets"][str(minutes)][arm]
            selected = [rows[i] for i in record["indices"]]
            assert record["ns"] == sum(r["cpu"][arm] for r in selected)
            assert record["hits"]["direct"] == sum(
                r["labels"][r["ref"]]["direct"] for r in selected
            )
            assert record["printed"]["direct"] == sum(
                r["labels"]["keller"]["direct"] for r in selected
            )
    example = deepcopy(rows)
    for pos, i in enumerate(prior.ORDER):
        example[i]["cpu"]["preview"] = a.MINUTE_NS * (1 if pos != 1 else 10)
    assert a.budget(example, "preview", 0)["indices"] == []
    assert a.budget(example, "preview", 1)["indices"] == prior.ORDER[:1]
    assert a.budget(example, "preview", 5)["indices"] == prior.ORDER[:1]
    assert a.budget(example, "preview", 11)["indices"] == prior.ORDER[:2]


@pytest.mark.parametrize(
    "fault", ["module", "grid", "driver", "wheel", "order", "degenerate", "clock", "output"]
)
def test_corruption_is_detected(docs, fault):
    doc = deepcopy(docs[0])
    if fault == "module":
        doc["stack"]["modules"].popitem()
    elif fault == "grid":
        doc["science"]["bands"]["short"]["sha256"]["period"] = "7" * 64
    elif fault == "driver":
        doc["sources"]["current"]["combined"] = "a" * 64
    elif fault == "wheel":
        doc["binaries"]["preview"] = doc["binaries"]["current"]
    elif fault == "order":
        doc["visits"].reverse()
    elif fault == "degenerate":
        doc["visits"][2]["clocks"]["long"]["route"] = [0, 1, 0, True]
    elif fault == "clock":
        doc["visits"][0]["clocks"]["read"][0] = 0
    elif fault == "output":
        doc["visits"][1]["output"] = "f" * 64
    with pytest.raises(ValueError):
        verify.identity(doc)
        study.verify(doc, 0)


def test_downloads_and_embedded_data(docs, result):
    products = charts.artifacts(result, docs)
    for path, x in products.items():
        assert (study.HERE / path).read_bytes() == x.encode()
        if path.endswith(".svg"):
            root = ET.fromstring(x)
            assert root.attrib["role"] == "img" and root.find("{*}title").text
            assert "30 minutes" in root.find("{*}desc").text
    for name, n in (("visits", 198), ("budgets", 48)):
        assert len(list(csv.DictReader(io.StringIO(products[name + ".csv"])))) == n
    raw = products["compare.html"].partition('id="records" type="application/json">')[2]
    assert json.loads(raw.partition("</script>")[0]) == result


def test_summary_uses_only_the_measured_pass_and_reachable_matches(result):
    home = (study.HERE.parents[2] / "docs/guide/eclipses.md").read_text()
    page = (study.HERE / "README.md").read_text()
    cpu = result["costs"]["cpu"]
    current = cpu["sum"]["scores"]["stock"]
    assert current["decision"] == cpu["sum"]["scores"]["preview"]["decision"] == "Faster"
    for doc in (home, page):
        for key in ("stock", "preview", "rust"):
            assert f"{cpu['seconds'][key] / 60:.2f}" in doc
        assert f"{current['ratio'][0]:.2f}× faster" in doc
        for name in ("compare.html", "comparison.svg", "comparison-mobile.svg"):
            assert name in doc
    for minutes, expected in (
        ("20", [(3, 0), (21, 3), (33, 5)]),
        ("30", [(4, 0), (32, 5), (33, 5)]),
        ("60", [(9, 2), (33, 5), (33, 5)]),
    ):
        for methods, (finished, hits) in zip(a.CHECKS.items(), expected, strict=True):
            for m in methods:
                row = result["budgets"][minutes][m]
                assert row["indices"] == prior.ORDER[:finished]
                assert row["hits"]["direct"] == row["printed"]["direct"] == hits
