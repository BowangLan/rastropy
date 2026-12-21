"""Rebuild all 1,164 WISE timelines, actual alerts and pulse scenarios."""

import csv
import io
import json
from collections import Counter
from copy import deepcopy
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.wise_notice import analysis as a
from docs.benchmarks.wise_notice import report, review
from examples import wise_alerts as app


def parse(data):
    return list(csv.DictReader(io.StringIO(data.decode())))


@pytest.fixture(scope="module")
def files():
    visits, answers, _ = review.old.read()
    return report.artifacts(visits, answers)


def test_publication_matches_the_frozen_decisions(files):
    for name, raw in files.items():
        assert (review.HERE / name).read_bytes() == raw, name
        if name.endswith(".svg"):
            svg = ElementTree.fromstring(raw)
            assert svg.attrib["role"] == "img"
            assert "829" in "".join(svg.itertext())
    html = files["compare.html"].decode()
    assert "__DATA__" not in html
    data = json.loads(html.split('<script id="records" type="application/json">')[1].split("</")[0])
    assert data["counts"] == json.loads(files["review.json"])
    all_visits = parse(files["visits.csv"])
    assert len(all_visits) == 10723
    assert sum(int(r["eligible"]) for r in all_visits) == 8989
    places = parse(files["sources.csv"])
    assert len(places) == len(data["series"]) == 1164
    pos = 0
    for i, (row, obj) in enumerate(zip(places, data["series"], strict=True)):
        n = int(row["visits"])
        section = all_visits[pos : pos + n]
        pos += n
        assert row["source"] == obj["source"]
        assert row["name"] == obj["name"]
        assert row["sample"] == obj["sample"] == ("host" if i < 582 else "field")
        for j, (r, v) in enumerate(zip(section, obj["visits"], strict=True)):
            assert r["source"] == row["source"] and int(r["visit"]) == j
            assert float(r["mjd"]) == v[0]
            assert v[5] == int(r["near"]) == (abs(v[0] - float(row["ref_mjd"])) <= 90.0)
            for k, column in enumerate(("w1", "w2", "w1_error", "w2_error"), 1):
                assert float(r[column]) == v[k]
        for method in a.RULES:
            group = obj[method]
            for policy in a.P:
                k = method + "_" + policy
                assert [j for j, r in enumerate(section) if r[k] == "1"] == group[policy]
                assert len(group[policy]) == int(row[k])
                assert sum(obj["visits"][j][5] for j in group[policy]) == int(row[k + "_near"])
            f, s, r, e = (group[p] for p in ("first", "start", "rise", "every"))
            assert f == e[:1] and set(f) <= set(s) <= set(r) <= set(e)
            assert s == [j for j in e if j - 1 not in e]
    assert pos == len(all_visits)
    i, j = data["loss"]
    assert (data["series"][i]["source"], j) == ("114089197", 5)
    injected = iter(parse(files["injected.csv"]))
    for item in data["series"][582:]:
        for j in range(len(item["visits"])):
            record = next(injected)
            assert int(record["visit"]) == j and record["source"] == item["source"]
            for method in a.RULES:
                for k, level in enumerate(data["levels"]):
                    bits = item["pulse"][method][j][k]
                    for p, policy in enumerate(data["policies"]):
                        key = f"{method}_{level}_{policy}"
                        assert (bits >> p) & 1 == int(record[key])
    assert next(injected, None) is None


def test_paired_differences_resample_whole_positions(files):
    counts = json.loads(files["review.json"])["host"]["blocks"]
    row = counts["rise"]
    assert (row["reports"], row["matched"], row["restored"]) == (351, 140, 57)
    assert row["saved"] == [829, 711, 954]
    assert row["lost"] == [63, 49, 78]
    positions = parse(files["sources.csv"])[:582]
    draws = np.random.default_rng(8132026).integers(0, 582, (10_000, 582))
    for key in ("first", "start", "rise"):
        a0, b = (np.array([int(r["blocks_" + k]) for r in positions]) for k in ("every", key))
        a1, c = (
            np.array([int(int(r["blocks_" + k + "_near"]) > 0) for r in positions])
            for k in ("every", key)
        )
        for label, delta in (("saved", a0 - b), ("lost", a1 - c)):
            assert np.all(delta >= 0)
            assert int(delta.sum()) == counts[key][label][0]
            sums = delta[draws].sum(axis=1)
            expected = np.percentile(sums, (2.5, 97.5), method="linear")
            np.testing.assert_array_equal(expected, counts[key][label][1:])


def test_sum_first_affected_visits_and_account_for_every_change(files):
    old = parse((a.PRIOR / "first_visits.csv").read_bytes())
    flags = parse(files["injected.csv"])
    settings = parse(files["settings.csv"])
    assert len(old) == len(flags) == 3996 and len(settings) == 392
    differences = set()
    for left, right in zip(old, flags, strict=True):
        assert (left["source"], left["visit"]) == (right["source"], right["visit"])
        for method in a.RULES:
            for level in a.search.LEVELS:
                k = method + "_" + level
                assert left[k] == right[k + "_every"]
                flags_in_order = [int(right[k + "_" + a.P[i]]) for i in a.MEMBERS]
                assert flags_in_order == sorted(flags_in_order)
                if flags_in_order[2] != flags_in_order[3]:
                    differences.add((right["source"], right["visit"], method, level))
    assert differences == {("114089197", "5", "blocks", k) for k in ("flux25", "error8")}
    outcomes = Counter()
    for r in settings:
        prefix = r["baseline"] + "_" + r["level"]
        key, scale = prefix + "_" + r["policy"], "ticks_" + r["days"]
        total = sum(int(v[scale]) * int(s[key]) for v, s in zip(old, flags, strict=True))
        assert total == int(r["reported_ticks"])
        assert float(r["eligible_pct"]) == total / int(r["eligible_ticks"]) * 100
        assert float(r["all_pct"]) == total / int(r["all_ticks"]) * 100
        if r["days"] == "90" and r["level"] == "flux50":
            outcomes[r["baseline"], r["policy"]] = total
    assert outcomes["blocks", "every"] == outcomes["blocks", "rise"] > outcomes["blocks", "start"]


def test_independent_grouping_detects_a_false_rise(monkeypatch):
    v = a.search.visits()
    updates = [
        app.history.Update(int(v.parents[i]), j - start, float(v.times[j]), True, True)
        for i, start, j in review.audit.indices(v)
    ]
    messages = deepcopy(app.reports(v, updates))
    messages[0] = messages[0]._replace(rise=False)
    monkeypatch.setattr(app, "reports", lambda *_: messages)
    with pytest.raises(ValueError, match="episodes and rises"):
        review.validate(v, updates)
