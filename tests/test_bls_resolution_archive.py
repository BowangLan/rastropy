"""Reconstruct the registered comparisons directly from all 33 measured systems."""

import csv
import io
import json
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from xml.etree import ElementTree as ET

import pytest

from docs.benchmarks.bls_resolution import analysis, charts, study, verify


@pytest.fixture(scope="module")
def run():
    docs = verify.all_records()
    return docs, analysis.summarize(docs)


def test_every_trial_is_accounted_for_and_subset_maxima_refit(run):
    docs, result = run
    stats = Counter()
    for doc in docs:
        stats.update(verify.replay(doc))
    assert stats == Counter(calls=264, trials=1_715_800_744, maxima=499)
    assert result["audit"] == dict(no_fit=0, delegated=0, maxima=499)
    trial_counts = {1: 428_950_215, 2: 857_900_392, 4: 1_715_800_744}
    for q, count in trial_counts.items():
        assert (
            sum(
                sum(
                    d["records"][key]["fit"]["sizes"][1]
                    for key in d["records"]
                    if int(key[-1]) % (4 // q) == 0
                )
                for d in docs
            )
            == count
        )
        assert result["science"]["all"][q]["trials"] == count


def test_first_winner_in_increasing_frequency_and_fixed_primary_membership(run):
    docs, result = run
    primary = result["science"]["primary"]
    assert [(r["match"], r["tie_only"], r["strict"]) for r in primary.values()] == [
        (5, 4, 5),
        (5, 5, 2),
        (3, 6, 0),
    ]
    assert primary[4]["changes"]["match"] == dict(
        gained=["J1844+4857"], lost=["J1637+4917", "J1758+7642", "J1724+6044"]
    )
    assert primary[4]["changes"]["any_match"] == dict(gained=["J1844+4857"], lost=["J1637+4917"])
    rows = {r["name"]: r for r in result["rows"]}
    for name in ("J1758+7642", "J1724+6044"):
        original, _, fine = rows[name]["fits"].values()
        assert original["match"] and not fine["match"] and fine["any_match"]
        assert fine["peak"]["power"] == original["peak"]["power"]
        assert fine["first"]["mask"] == original["first"]["mask"]
    for name, old, new in (("J1637+4917", 11, 12), ("J1844+4857", 9, 10)):
        original, _, fine = rows[name]["fits"].values()
        assert fine["peak"]["power"] > original["peak"]["power"]
        assert original["peak"]["in_transit"] == old and fine["peak"]["in_transit"] == new
        assert fine["changed_mask"]
    for doc, r in zip(docs, result["rows"], strict=True):
        for density, f in r["fits"].items():
            # Compare all winning rows at once. A tie cannot prefer the first executed slot.
            winners = []
            for k, v in doc["records"].items():
                slot = int(k[-1])
                if (slot * density) % 4:
                    continue
                for t in v["fit"]["ties"]:
                    winners.append(
                        (
                            -v["fit"]["peak"],
                            int(k.startswith("long")),
                            4 * t["index"] + slot,
                            t["days"],
                            t["mask"],
                        )
                    )
            power, band, ix, days, mask = min(winners)
            assert -power == f["peak"]["power"] and days == f["first"]["days"]
            assert band == int(f["first"]["band"] == "long")
            assert ix == f["first"]["quarter_index"] and mask == f["first"]["mask"]
            assert f["ties"] == sum(w[0] == power for w in winners)


def test_later_observations_and_threshold_limits(run):
    rows = run[1]["rows"]
    assert sum(row["n_later"] for row in rows) == 36017
    assert sum(row["n"] for row in rows) == 20879
    for q, n in [(1, 10), (2, 11), (4, 11)]:
        fits = [row["fits"][q] for row in rows]
        assert sum(r["limit"]["possible"] for r in fits) == n
        for f in fits:
            minimum = Fraction(*map(int, f["limit"]["fraction"]))
            phase = f["phase"]
            if phase["centered"] <= 0:
                assert phase["reason"] == "direction" and "fraction" not in phase
            else:
                observed = Fraction(*map(int, phase["fraction"]))
                assert minimum <= observed and observed > Fraction(1, 1980)
            assert f["limit"]["possible"] == (minimum <= Fraction(1, 1980))
            assert not f["supported"]


def test_all_outputs_and_complete_budget(run):
    docs, result = run
    files = charts.artifacts(result, docs)
    for name, text in files.items():
        assert (study.HERE / name).read_bytes() == text.encode(), name
        if name.endswith(".svg"):
            assert ET.fromstring(text).attrib["role"] == "img"
    rows = list(csv.DictReader(io.StringIO(files["visits.csv"])))
    assert len(rows) == 165 and sum(r["validation_only"] == "True" for r in rows) == 33
    assert sum(int(r["calls"]) for r in rows if r["validation_only"] == "True") == 198
    for k in ("cpu", "wall"):
        cost = result["budget"][k]
        assert cost["verdict"] == "Fits" and cost["delta"][1] > 0 and cost["repeat"] > 0
        for key, total in cost["total"].items():
            assert sum(int(r[k + "_total_ns"]) for r in rows if r["arm"] == key) == total
    cpu = result["budget"]["cpu"]
    assert round(cpu["delta"][0], 2) == 135.54
    records = list(csv.DictReader(io.StringIO(files["predictions.csv"])))
    assert len({(r["name"], r["density"]) for r in records}) == len(records) == 99
    text = files["compare.html"].split('<script type="application/json" id="records">')[1]
    interactive = json.loads(text.split("</script>")[0])
    assert len(interactive["rows"]) == 33
    for row, entry in zip(result["rows"], interactive["rows"], strict=True):
        assert row["name"] == entry["name"]
        for q, f in row["fits"].items():
            assert len(entry["early"]["folds"][str(q)]["inside"]) == f["peak"]["in_transit"]
            assert len(entry["later"]["folds"][str(q)]["inside"]) == f["phase"]["inside"]


def test_reject_altered_provenance_or_missing_controls(run):
    docs = run[0]
    with pytest.raises(ValueError, match="record digest"):
        verify.read(0, expected="0" * 64)
    with pytest.raises(ValueError, match="targets"):
        verify.coverage(docs[:-1])
    other = deepcopy(docs[0])
    other["host"]["model"] = "changed"
    with pytest.raises(ValueError, match="different host"):
        verify.coverage([other, *docs[1:]])
    other = deepcopy(docs[0])
    other["visits"][1]["pid"] = other["visits"][0]["pid"]
    with pytest.raises(ValueError, match="fresh processes"):
        study.verify(other, 0)
