"""Reconstruct paired platform results, and exercise the journal checks after rehashing."""

import csv
import hashlib
import io
import json
from copy import deepcopy
from statistics import median
from xml.etree import ElementTree

import pytest

from docs.benchmarks.astropy8_cost import analysis, charts, study, verify


@pytest.fixture(scope="module")
def public():
    return verify.load()


def test_each_installation_is_an_independent_reference(public):
    assert set(public) == {"x86", "arm", "apple"}
    assert len(verify.FILES) == 10
    for key, host in public.items():
        assert set(host["installs"]) == {"3.11", "3.12", "3.13"}
        for metadata, rows in host["installs"].values():
            assert len(rows) == 823 and len({r["parent"] for r in rows}) == 823
            assert sum(bool(r["first"]) for r in rows) == 238
            assert metadata["versions"]["astropy"] == "8.0.3"
        science = host["jobs"]["j1637"]["result"]
        assert study.digest(science) == verify.BLS7[key]
        assert science["sizes"] == [837, 6_535_967, 13]
        assert [r["index"] for r in science["ties"]] == [974220, 974221]
        assert science["ties"][0]["mask"] == science["ties"][1]["mask"]
    info = analysis.agreement(public)
    assert info["pairs"] == 36 and info["candidates"] == [238]
    assert info["digests"]["edges"] == 1
    assert info["digests"]["file"] == info["digests"]["samples"] == 3
    assert info["fields"]["score"] == info["rows"] == 77 and info["missing"] == 0
    assert {field for field, n in info["fields"].items() if n} == {"score"}
    assert 0 < info["score"] < 1.1e-12


def test_decisions_are_per_clock_and_stage(public):
    panels = analysis.panels(public)
    for host in ("x86", "arm"):
        for pair in panels[host]["times"].values():
            assert {r["decision"] for r in pair.values()} == {"Faster"}
    estimates = panels["apple"]["times"]
    assert {
        (stage, clock)
        for stage, pair in estimates.items()
        for clock, r in pair.items()
        if r["decision"] == "Faster"
    } == {("infrared", "cpu")}
    assert estimates["j1637"]["cpu"]["checks"]["stock"][1] < 0.95
    assert estimates["fit"]["cpu"]["checks"]["rust"][1] < 0.95


def test_compare_within_a_host_and_keep_the_warmup_out(public):
    for host, stats in analysis.panels(public).items():
        for stage, key in analysis.TARGET.items():
            job = public[host]["jobs"][key]
            assert len(job["rounds"]) == 8
            for clock in ("wall", "cpu"):
                reading = ("fit_" if stage == "fit" else "") + clock
                d = stats["times"][stage][clock]
                assert d["warmup"] == {a: r[reading] / 1e9 for a, r in job["warmup"].items()}
                for arm in study.ARMS:
                    ns = [r[arm][reading] for r in job["rounds"]]
                    assert d["median"][arm] == median(ns) / 1e9
                ratios = [r["stock"][reading] / r["rust"][reading] for r in job["rounds"]]
                assert d["ratio"][0] == pytest.approx(median(ratios), rel=1e-14)
                ok = all(0.95 <= lo <= hi <= 1.05 for _, lo, hi in d["checks"].values())
                if not ok:
                    assert d["decision"] == "Withheld" and not d["hundred"]
                if d["decision"] == "Faster":
                    assert ok and d["ratio"][0] > 1.05 and d["ratio"][1] > 1


@pytest.mark.parametrize(
    "field",
    [
        "science",
        "accepted",
        "environment",
        "serial",
        "pid",
        "arm",
        "warnings",
        "restored",
        "wall",
        "fit_cpu",
        "rss",
        "start",
        "end",
        "engine",
    ],
)
def test_cannot_rehash_an_invalid_visit(public, field):
    path = verify.HERE / "x86" / "infrared" / "journal.jsonl"
    head, result, *entries, footer = map(json.loads, path.read_bytes().splitlines())
    record = entries[8]
    replacements = dict(
        science="0" * 64,
        accepted=-1,
        environment="",
        serial=3,
        pid=entries[0]["pid"],
        arm="missing",
        warnings=["warning"],
        restored=False,
        wall=-1,
        fit_cpu=record["fit_cpu"] + 1,
        rss=0,
        start=entries[0]["start"],
        end=record["start"],
        engine={"invalid": True},
    )
    record[field] = replacements[field]
    data = b"".join(study.canonical(d) for d in [head, result, *entries])
    footer["prefix"] = hashlib.sha256(data).hexdigest()
    probe = public["x86"]["installs"]["3.12"][0]
    with pytest.raises(ValueError):
        verify.visits(data + study.canonical(footer), "x86", "infrared", probe, head["sources"])


def test_keep_missing_scores_distinct_from_numerical_rounding(public):
    sample = public["x86"]["installs"]["3.12"][1]
    other = deepcopy(sample)
    changed = next(row for row in other if row["score"])
    changed["score"] = ""
    result = analysis.columns(sample, other)
    assert result["different"] == result["missing"] == result["cells"]["score"] == 1


def test_exact_published_charts_and_data(public):
    products = charts.artifacts(public)
    for name, text in products.items():
        assert (verify.HERE / name).read_bytes() == text.encode()
    rows = list(csv.DictReader(io.StringIO(products["visits.csv"])))
    assert len(rows) == 216
    assert sum(r["warmup"] == "1" for r in rows) == 24
    assert len(list(csv.DictReader(io.StringIO(products["estimates.csv"])))) == 18
    for name in ("comparison.svg", "comparison-mobile.svg"):
        body = " ".join(ElementTree.fromstring(products[name]).itertext())
        assert "Astropy" in body and "Rastropy" in body
    script = products["compare.html"].split('<script type="application/json" id="records">')[1]
    embedded = json.loads(script.split("</script>")[0])
    assert embedded == json.loads(json.dumps(analysis.panels(public)))
