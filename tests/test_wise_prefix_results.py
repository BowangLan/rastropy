"""Protect the separation between switching the solver and batching the review."""

import csv
import json
import xml.etree.ElementTree as ET
from collections import Counter
from statistics import median

import numpy as np
import pytest

from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.wise_prefixes import charts, report, study, verify

HERE = study.HERE


@pytest.fixture(scope="module")
def replay():
    return verify.read()


def test_four_reviews_use_the_same_photometry_and_masks(replay):
    baseline = study.previous()[1]
    expected = baseline["result"]
    assert (expected["updates"], expected["alerts"], expected["sources"]) == (8989, 1181, 237)
    assert expected["boundaries"] == 81398
    assert len(replay["visits"]) == 136
    for arm in study.PRIMARY:
        record = replay["checks"][arm]
        for key in ("input", "prefixes", "result"):
            assert record[key] == baseline[key]
        trace = [["stats.bayesian_blocks", "rust", "measures", 17978]]
        assert record["dispatch"] == (trace if arm.startswith("direct") else [])
    visits = replay["visits"]
    assert len({r["pid"] for r in visits}) == len(visits)
    assert Counter(r["arm"] for r in visits) == {k: 17 for k in study.ARMS}
    assert Counter(r["round"] for r in visits) == {k: 8 for k in range(17)}


def test_separate_numerators_for_each_question(replay):
    assert list(verify.PAIRS.values()) == [
        ("astropy_batch", "direct_batch"),
        ("astropy", "direct"),
        ("astropy", "astropy_batch"),
        ("direct", "direct_batch"),
        ("astropy", "direct_batch"),
    ]
    # Rebuild each paired difference independent of the report reader, ignoring warm-ups.
    rows = {(v["arm"], v["round"]): v for v in replay["visits"]}
    draws = np.random.default_rng(8152026).integers(16, size=(10000, 16))

    def estimate(x):
        return (median(x), *np.quantile(np.median(x[draws], axis=1), (0.025, 0.975)))

    def values(key, field):
        return np.array([rows[key, i][field] for i in range(1, 17)])

    for key in study.ARMS:
        peaks = values(key, "kib")
        assert replay["rss"][key] == {"peak": max(peaks) / 1024, "median": median(peaks) / 1024}

    for name, (a, b) in verify.PAIRS.items():
        for stage in ("total", "fit", "review", "write"):
            for clock in ("cpu", "wall"):
                field = clock if stage == "total" else stage + "_" + clock
                item = replay["comparisons"][name][stage][clock]
                good = True
                for key in (a, b):
                    x = values(key, field)
                    stats = estimate(x / values(key + "_repeat", field))
                    np.testing.assert_allclose(stats, item["checks"][key], rtol=1e-14)
                    assert item["median"][key] == median(x) / 1e9
                    good &= 0.95 <= stats[1] <= stats[2] <= 1.05
                x, y = values(a, field), values(b, field)
                np.testing.assert_allclose(estimate((x - y) / 1e9), item["saving"], rtol=1e-14)
                if good:
                    np.testing.assert_allclose(estimate(x / y), item["ratio"], rtol=1e-14)
                    mid, low, high = item["ratio"]
                    expected = "Inconclusive"
                    if mid > 1.05 and low > 1:
                        expected = "Faster"
                    elif mid < 0.95 and high < 1:
                        expected = "Slower"
                    assert item["decision"] == expected
                    assert item["hundred"] == (low >= 100)
                else:
                    assert item["ratio"] is None and item["decision"] == "Withheld"
                    assert not item["hundred"]


def test_broken_repeat_withholds_only_affected_comparisons():
    rounds = [{} for _ in range(16)]
    for mark, key in study.schedule(False):
        if mark <= 0:
            continue
        value = 100 if key.startswith("astropy") else 1
        row = dict(kib=1000)
        for k in ("cpu", "wall"):
            row[k] = 3 * value
            for stage in ("fit", "review", "write"):
                row[stage + "_" + k] = value
        if key == "astropy_batch_repeat":
            row["cpu"] += 100
            row["review_cpu"] += 100
        rounds[mark - 1][key] = row
    results = verify.costs(rounds)["comparisons"]
    for name, pair in verify.PAIRS.items():
        for stage, clocks in results[name].items():
            for clock, result in clocks.items():
                hidden = "astropy_batch" in pair and stage in ("total", "review") and clock == "cpu"
                assert (result["ratio"] is None) == hidden
                assert (report.status(result) == "Withheld") == hidden
                if not hidden:
                    assert result["hundred"] == (
                        pair[1].startswith("direct")
                        and pair[0] == "astropy"
                        or name == "batch_solver"
                    )
    with pytest.raises(ValueError):
        verify.costs(rounds[:-1])
    rounds[3] = rounds[4].copy()
    with pytest.raises(ValueError):
        verify.costs(rounds)


def test_publication_can_be_rebuilt_without_running_the_solver(replay):
    files = charts.artifacts(replay)
    for name, raw in files.items():
        assert (HERE / name).read_bytes() == raw
        if name.endswith(".svg"):
            svg = ET.fromstring(raw)
            assert svg.attrib["role"] == "img"
            assert "8,989" in svg.find("{*}title").text
            assert all(name in svg.find("{*}desc").text for name in report.LABEL.values())
    table = list(csv.DictReader(files["timings.csv"].decode().splitlines()))
    for entry, raw in zip(table, replay["visits"], strict=True):
        assert entry == {k: str(v) for k, v in raw.items()}
    page = files["compare.html"].decode()
    assert "<script src" not in page and "__DATA__" not in page
    content = page.split('id="records" type="application/json">', 1)[1].split("</script>", 1)[0]
    actual = json.loads(content)
    assert canonical(actual["comparisons"]) == canonical(replay["comparisons"])
    assert actual["visits"] == [v for v in replay["visits"] if v["round"] > 0]
    assert actual["pairs"] == {k: list(v) for k, v in verify.PAIRS.items()}


@pytest.mark.parametrize(
    "key",
    [
        "id",
        "attempt",
        "checks",
        "time",
        "pid",
        "prefixes",
        "dispatch",
        "round",
        "review",
        "solver",
        "missing",
        "duplicate",
        "rss",
        "fit",
        "alerts",
        "archive",
        "clock",
        "reordered",
        "sources",
        "warning",
        "result",
        "binary",
        "revision",
    ],
)
def test_reject_changed_evidence_even_with_renewed_seal(key):
    lines = [json.loads(r) for r in (HERE / "journal.jsonl").read_bytes().splitlines()]
    first = lines[2]["record"]
    batch = lines[8]["record"]
    timed = lines[26]["record"]
    if key == "id":
        lines[0]["run"] = "0"
    elif key == "attempt":
        lines[0]["attempt"] = "2"
    elif key == "checks":
        lines[0]["plan"][0][1] = "direct"
    elif key == "time":
        lines[7]["started"] = lines[1]["started"]
    elif key == "pid":
        timed["pid"] = batch["pid"]
    elif key == "prefixes":
        batch["prefixes"] = "e" * 64
    elif key == "dispatch":
        batch["dispatch"][0][3] -= 2
    elif key == "round":
        timed["round"] = True
    elif key == "review":
        batch["review"] = "individual"
    elif key == "solver":
        batch["solver"] = "astropy"
    elif key == "missing":
        lines.pop(-2)
    elif key == "duplicate":
        lines[3:5] = lines[1:3]
    elif key == "rss":
        timed["kib"] = False
    elif key == "fit":
        timed["timings"]["fit_cpu"] += 1
    elif key == "alerts":
        timed["result"]["alerts"] -= 1
    elif key == "archive":
        first["archive"] = "f" * 64
    elif key == "clock":
        for k in ("wall", "review_wall"):
            timed["timings"][k] += 10**15
    elif key == "reordered":
        lines[-3], lines[-2] = lines[-2], lines[-3]
    elif key == "sources":
        lines[0]["sources"][study.JOURNAL] = "b" * 64
    elif key == "warning":
        timed["warnings"].append(["RuntimeWarning", "not clean"])
    elif key == "result":
        timed["result"]["bases"] = "7" * 64
    elif key == "binary":
        batch["package"]["native"] = "b" * 64
    elif key == "revision":
        lines[0]["host"]["revision"] = "0" * 40
    raw = b"".join(canonical(r) + b"\n" for r in lines[:-1])
    lines[-1]["prefix"] = digest(raw)
    with pytest.raises(ValueError):
        verify.journal(raw + canonical(lines[-1]) + b"\n")
