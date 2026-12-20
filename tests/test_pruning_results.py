"""Independent checks for the Gaussian workload reports and interactive plot."""

import json
import re
from copy import deepcopy
from statistics import median
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.gaussian_pruning import charts, report, study, verify, work
from docs.benchmarks.gaussian_pruning.study import ARM, BATCH, CASES, HERE

COMPARISONS = {
    "current": ("stock", "control", "rust", "repeat"),
    "change": ("reverse", "previous", "rust", "repeat"),
    "earlier": ("stock", "control", "reverse", "previous"),
}


@pytest.fixture(scope="module")
def docs():
    return verify.all_records()


@pytest.fixture(scope="module")
def rows(docs):
    files = charts.products(docs)
    for k, body in files.items():
        assert (HERE / k).read_bytes() == body.encode()
    page = files["compare.html"]
    assert "<script src=" not in page and "__ROWS__" not in page
    payload = re.search(r'<script type="application/json" id="records">(.*?)</script>', page)
    assert payload
    data = json.loads(payload[1])
    assert len(data) == 10 and set(data) == set(CASES)
    return data


def interval(values, draws):
    lo, hi = np.quantile(np.median(values[draws], axis=1), [0.025, 0.975])
    return [median(values), lo, hi]


def decision(triple, controls):
    if any(item[1] < 0.95 or item[2] > 1.05 for item in controls.values()):
        return "Withheld"
    mid, lo, hi = triple
    if lo > 1 and mid > 1.05:
        return "Faster"
    if hi < 1 and mid < 0.95:
        return "Slower"
    return "Inconclusive"


@pytest.mark.parametrize("case", CASES)
def test_reconstruct_each_paired_estimate(docs, rows, case):
    d = docs[case]
    observed = rows[case]
    raw = d["rounds"]
    assert len(raw) == 13 and raw[0]["warmup"] is True
    assert not any(v["warmup"] for v in raw[1:])
    assert observed["batch"] == BATCH[case]
    assert observed["output"] == d["outcome"]
    assert len(observed["rounds"]) == 12
    for arm in ARM:
        assert observed["peak"][arm] == max(v["kib"] for r in raw for v in r["arms"][arm]) / 1024
    sample = np.random.default_rng(3872026).integers(0, 12, size=(10000, 12))
    for key in ("cpu", "wall", "fit_wall", "fit_cpu"):
        totals = {}
        for arm in ARM:
            summed = [sum(v["timings"][key] for v in r["arms"][arm]) for r in raw[1:]]
            assert summed == [r[arm][key] for r in observed["rounds"]]
            totals[arm] = np.array(summed, dtype=np.int64)
        for label, (a, ac, b, bc) in COMPARISONS.items():
            s = observed["clocks"][key][label]
            for k in (a, ac, b, bc):
                assert s["median"][k] == median(totals[k]) / (BATCH[case] * 1e9)
            speed = interval(totals[a] / totals[b], sample)
            saved = interval((totals[a] - totals[b]) / (BATCH[case] * 1e9), sample)
            np.testing.assert_allclose(s["ratio"], speed, rtol=1e-15, atol=0)
            np.testing.assert_allclose(s["saving"], saved, rtol=1e-15, atol=0)
            checks = {}
            for x, y in ((a, ac), (b, bc)):
                checks[x] = interval(totals[x] / totals[y], sample)
                np.testing.assert_allclose(s["checks"][x], checks[x], rtol=1e-15, atol=0)
            expected = decision(speed, checks)
            assert s["decision"] == expected
            assert s["hundred"] == bool(expected == "Faster" and speed[1] >= 100)


def test_every_accelerated_visit_and_detection(rows):
    for case, row in rows.items():
        score = row["clocks"]["cpu"]["current"]
        assert score["decision"] == "Faster"
        assert score["hundred"] is (case == "gj1243" or not row["observed"])
    recovered = rows["gj1243"]["output"]["score"]
    assert [recovered[k] for k in ("catalog", "predictions", "matches", "strict")] == [
        6107,
        5974,
        4527,
        1347,
    ]
    assert rows["quiet50"]["output"]["indices"] == [0, 50000]
    assert rows["dip50"]["output"]["truth"] == [23500, 23680]
    assert rows["dip50"]["output"]["indices"] == [0, 23500, 23688, 50000]
    expected = {"noise": [0, 0, 0], "excursion": [20, 0, 0], "frequent": [990, 0, 5]}
    for case, values in expected.items():
        counts = rows[case]["output"]["hits_missed_extra"]
        assert np.sum(counts, axis=0).tolist() == values


@pytest.mark.parametrize("suffix,start,end", [("", 608, 861), ("-mobile", 28, 366)])
def test_plot_uses_paired_ratios_and_real_costs(rows, suffix, start, end):
    root = ElementTree.parse(HERE / f"cost{suffix}.svg")
    assert len(root.findall(".//{*}g")) == 10
    for name, d in rows.items():
        group = root.find(f'.//{{*}}g[@id="{name}"]')
        text = "".join(group.itertext())
        values = d["clocks"]["cpu"]
        for key, role in (("earlier", "ring"), ("current", "new")):
            marker = group.find(f'.//{{*}}circle[@class="{role}"]')
            stats = values[key]
            if stats["decision"] != "Faster":
                assert marker is None
                continue
            where = start + (end - start) * np.log10(stats["ratio"][0]) / 3
            assert abs(float(marker.get("cx")) - where) <= 5.1e-6
            assert f"{stats['ratio'][0]:,.2f}×" in text
        assert report.scale(values["earlier"]["median"]["reverse"]) in text
        for k in ("stock", "rust"):
            assert report.scale(values["current"]["median"][k]) in text


def test_replay_includes_all_work(rows):
    assert rows["noise"]["work"]["total"] == 414024 + 10 * (383 * 384 // 2)
    assert rows["quiet50"]["work"]["exhaustive"] == 50000 * 50001 // 2
    assert rows["quiet50"]["work"]["total"] == 528094 + 383 * 384 // 2
    for case, d in rows.items():
        work_record = d["work"]
        if case in {"flare", "binary", "agn", "gj1243", "frequent"}:
            assert not work_record["forward"]
            assert work_record["reverse"] == work_record["total"]
        else:
            assert work_record["accepted"] == work_record["curves"]
            assert work_record["total"] > work_record["forward"]
    answer = work.reconstruct(HERE, "noise")
    assert answer == json.loads(report.WORK.read_bytes())["noise"]


def test_unresolved_traceback_and_known_constant():
    a = np.ones(1024)
    b = np.repeat([0.0, 1.0], 512)
    exact, _, _ = work.reverse(a, b, 128.0)
    assert work.forward(a, b, 128, exact)[0] == "traceback"
    assert work.forward(a, a, 6, [0] * 1025) == ("one block", 0, 1024)


@pytest.mark.parametrize(
    "kind",
    [
        "attempt",
        "host",
        "baseline",
        "reference",
        "reverse",
        "sources",
        "native",
        "profile",
        "signature",
        "schedule",
        "rss",
        "indices",
        "bytes",
        "truth",
        "replay",
    ],
)
def test_reject_bad_measurement(docs, kind):
    d = deepcopy(docs["dip50"])
    if kind == "attempt":
        d["attempt"] = "2"
    elif kind == "host":
        d["host"]["cpus"] = [0, 1]
    elif kind == "baseline":
        d["baseline"] = verify.REVISION
    elif kind == "reference":
        d["workers"]["control"]["reference"] = {}
    elif kind == "reverse":
        d["reverse_sha256"] = "0" * 64
    elif kind == "sources":
        d["sources"]["files"] -= 1
    elif kind == "native":
        d["binaries"]["adaptive"]["native"] = d["binaries"]["reverse"]["native"]
    elif kind == "profile":
        d["workers"]["rust"]["build"]["opt_level"] = "2"
    elif kind == "signature":
        d["rounds"][0]["arms"]["control"][0]["digest"] = "b" * 64
    elif kind == "schedule":
        d["rounds"][2]["order"].reverse()
    elif kind == "rss":
        d["rounds"][4]["arms"]["previous"][0]["kib"] = 1
    elif kind == "indices":
        d["outcome"]["indices"][1] -= 1
    elif kind == "bytes":
        d["outcome"]["ecsv"] = "0" * 64
    elif kind == "truth":
        d["outcome"]["truth"][0] = 0
    elif kind == "replay":
        d["rounds"][4]["arms"]["repeat"][0]["rust"] = 0
    if kind in ("indices", "bytes"):
        for r in d["rounds"]:
            for visits in r["arms"].values():
                for v in visits:
                    v["digest"] = study.digest(study.canonical(d["outcome"]))
    with pytest.raises(ValueError):
        verify.check_result("dip50", d)


def test_reject_unpinned_bytes(docs, tmp_path, monkeypatch):
    monkeypatch.setattr(verify, "HERE", tmp_path)
    (tmp_path / "agn.json").write_bytes(study.canonical(docs["agn"]) + b"\n\n")
    with pytest.raises(ValueError, match="hosted record"):
        verify.read("agn")
