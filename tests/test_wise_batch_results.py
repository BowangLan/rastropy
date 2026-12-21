"""Trace the displayed WISE comparison to independent visits and selected detections."""

import csv
import io
import json
import statistics
from collections import Counter
from itertools import pairwise, permutations

import pytest

from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.wise_batch import charts, replay, report, study, verify


@pytest.fixture(scope="module")
def data():
    return report.load()


def raw(group):
    return (verify.EVIDENCE / group / "journal.jsonl").read_bytes()


def test_two_complete_groups_include_warmups(data):
    for g, block_count in study.GROUPS.items():
        d = data[g]
        assert len(d["rounds"]) == 8 * block_count
        assert len(d["visits"]) == (8 * block_count + 1) * 8
        assert sum(r["round"] == 0 for r in d["visits"]) == 8
        for start in range(0, len(d["rounds"]), 8):
            order = [list(r) for r in d["rounds"][start : start + 8]]
            assert all(Counter(group) == Counter(study.ARMS) for group in zip(*order, strict=True))
            assert Counter(x for r in order for x in pairwise(r)) == Counter(
                permutations(study.ARMS, 2)
            )
        assert d["head"]["package"]["installed"] == 176
    assert sum(len(v["visits"]) + 4 for v in data.values()) == 280
    assert data["injections"]["result"]["alerts"] == 9514
    assert data["hosts"]["result"]["fits"] == 1610
    assert data["injections"]["result"]["patterns"] == 3962


def test_unpaired_or_reordered_round_is_rejected():
    rounds = [dict.fromkeys(study.ARMS)] * 8
    with pytest.raises(ValueError, match="complete"):
        verify.balance(rounds[1:], 1)
    with pytest.raises(ValueError, match="positions"):
        verify.balance(rounds, 1)
    unbalanced = [dict.fromkeys((*study.ARMS[i:], *study.ARMS[:i])) for i in range(8)]
    with pytest.raises(ValueError, match="predecessors"):
        verify.balance(unbalanced, 1)


@pytest.mark.parametrize(
    "fault",
    [
        "audit",
        "order",
        "reused",
        "visit",
        "cut",
        "peak",
        "flags",
        "clock",
        "zero",
        "rss",
        "duration",
        "revised",
        "route",
        "mixed",
        "truncated",
        "extra",
        "limit",
        "dirty",
        "bool",
    ],
)
def test_resealed_journal_still_requires_parity(fault):
    g = "hosts"
    seq = list(map(json.loads, raw(g).splitlines()))
    d = seq[26]["record"]
    if fault == "audit":
        seq[4]["record"]["dispatch"] = []
    elif fault == "order":
        seq[25]["index"] += 1
    elif fault == "reused":
        d["pid"] = seq[2]["record"]["pid"]
    elif fault == "visit":
        d["input"] = "b" * 64
    elif fault == "cut":
        d["result"]["decisions"] = "b" * 64
    elif fault == "peak":
        d["result"]["selected"] = "e" * 64
    elif fault == "flags":
        d["warnings"].append("warning")
    elif fault == "clock":
        d["timings"]["cpu"] += 1
    elif fault == "zero":
        d["timings"]["fit_cpu"] = 0
    elif fault == "rss":
        d["kib"] = True
    elif fault == "duration":
        d["timings"]["wall"] += 10**14
        d["timings"]["finish_wall"] += 10**14
    elif fault == "revised":
        seq[0]["host"]["revision"] = "0" * 40
    elif fault == "route":
        seq[4]["record"]["dispatch"][0][3] -= 1
    elif fault == "mixed":
        d["package"] = None if d["package"] else seq[0]["package"]
    elif fault == "truncated":
        seq.pop(-2)
    elif fault == "extra":
        d["unexpected"] = True
    elif fault == "limit":
        seq[0]["plan"].pop()
    elif fault == "dirty":
        seq[0]["attempt"] = "2"
    else:
        seq[27]["round"] = True
    seq[-1]["prefix"] = digest(b"".join(canonical(r) + b"\n" for r in seq[:-1]))
    with pytest.raises(ValueError):
        verify.journal(g, b"".join(canonical(r) + b"\n" for r in seq))


def test_raw_repeat_noisy_comparison_cannot_show_a_ratio():
    q = dict(status="Withheld", ratio=None, saved=None)
    assert charts.claim(q) == "Noisy repeats"
    assert report.comparison(q) == ("—", "—")
    q.update(status="Inconclusive", ratio=[1.02, 0.95, 1.10])
    assert charts.claim(q) == "Inconclusive"
    q.update(status="Slower", ratio=[0.8, 0.7, 0.9])
    assert charts.claim(q) == "25.0% slower"


@pytest.mark.parametrize("group", study.GROUPS)
def test_recover_all_paired_points_from_the_raw_workers(data, group):
    doc = report.compact(data)[group]
    visits = [json.loads(r)["record"] for r in raw(group).splitlines()[26:-1:2]]
    rounds = [{v["arm"]: v["timings"] for v in visits[j : j + 8]} for j in range(0, len(visits), 8)]
    for name, (a, b) in verify.CONTRASTS.items():
        pair = doc["pairs"][name]
        assert pair["arms"] == [report.ARMS[a], report.ARMS[b]]
        for clock in verify.CLOCKS:
            for stage in report.STAGES:
                k = clock if stage == "total" else stage + "_" + clock
                r = pair["metrics"][stage][clock]
                values = [[x[key][k] for x in rounds] for key in (a, b)]
                for original, reconstructed in zip((r["a"], r["b"]), values, strict=True):
                    assert original == statistics.median(reconstructed) / 1e9
                if r["status"] == "Withheld":
                    assert r["ratio"] is r["saved"] is None
                    assert any(lo < 0.95 or hi > 1.05 for _, lo, hi in r["controls"])
                else:
                    assert r["ratio"][0] == statistics.median(
                        x / y for x, y in zip(*values, strict=True)
                    )
                    assert r["saved"][0] == statistics.median(
                        (x - y) / 1e9 for x, y in zip(*values, strict=True)
                    )


def test_no_missing_measurements_in_downloads(data):
    files = charts.artifacts(data)
    for path, content in files.items():
        assert (study.HERE / path).read_bytes() == content.encode()
    text = files["compare.html"]
    payload = json.loads(text.split('id="records"', 1)[1].split(">", 1)[1].split("</script>", 1)[0])
    assert canonical(payload) == canonical(report.compact(data))
    assert "%%" not in text and "<script src" not in text
    rows = list(csv.DictReader(io.StringIO(files["visits.csv"])))
    assert len(rows) == 272 and len({(r["group"], r["pid"]) for r in rows}) == 272
    assert Counter(r["group"] for r in rows) == {"hosts": 200, "injections": 72}
    for n in ["15.08", "35.71", "4.75", "5.70", "2.44", "1.26"]:
        for path in ("comparison.svg", "comparison-mobile.svg"):
            assert f"{n}× faster" in files[path]


def test_all_score_differences_are_labeled():
    values = json.loads((study.HERE / "replayed.json").read_bytes())
    assert values["fits"] == 57154
    hosts = values["hosts"]
    assert len({x["csv"] for x in hosts}) == 3
    (only,) = [row for row in hosts if row["matched"]]
    assert only["csv"] == verify.publication()["hosts"]["files"]["hosts.csv"]
    for item in only["changes"].values():
        assert item == dict(changed=0, maximum=0)
    seen = next(r for r in hosts if "arm-3.12" in r["hosts"])
    assert seen["changes"]["run"]["changed"] == 77
    assert seen["changes"]["review"]["changed"] == 18
    raw = (verify.EVIDENCE / "hosts/hosts.csv").read_bytes()
    assert replay.changed(raw, raw) == only["changes"]
    with pytest.raises(ValueError, match="category"):
        replay.changed(raw, raw.replace(b"58153.702", b"58153.705", 1))
