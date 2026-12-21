"""Check complete survey records, the status of each changed prediction and plotted masks."""

import base64
import csv
import json
from collections import Counter
from fractions import Fraction

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.half_orbit import journal, known, panels, study, tables, verify


def read(name):
    with (study.HERE / name).open() as f:
        return list(csv.DictReader(f))


def test_sources_jobs_and_all_systems():
    items, heads = journal.read(journal.KNOWN)
    assert len(heads) == 5
    assert len({job["host"]["revision"] for job in heads}) == 1
    assert set(items) == {(j, "known", key) for j in range(33) for key in known.KEYS}
    assert all(set(item.bands) == set(study.BANDS) for item in items.values())
    assert sum(int(s["n"]) for s in read("changes.csv") if s["setting"] == "snr") == 20879


@pytest.mark.parametrize(
    "alter",
    [
        "revision",
        "environment",
        "stack",
        "slot",
        "reordered",
        "source",
        "cpu",
        "rss",
        "truncated",
        "finish",
        "launch",
        "precision",
        "clock",
        "shard",
        "practice",
        "attempt",
    ],
)
def test_reject_changes_even_after_recomputing_journal_seal(alter):
    raw = (study.HERE / "evidence/known0.jsonl").read_bytes()
    docs = [json.loads(x) for x in raw.splitlines()]
    h, launch, result = docs[:3]
    if alter == "revision":
        h["host"]["revision"] = "9" * 40
    elif alter == "environment":
        h["host"]["environment"]["RAYON_NUM_THREADS"] = "2"
    elif alter == "stack":
        h["stack"]["native"] = "0" * 64
    elif alter == "slot":
        result["position"] = False
    elif alter == "reordered":
        h["plan"].reverse()
    elif alter == "source":
        h["sources"].popitem()
    elif alter == "cpu":
        h["host"]["cpus"] = [1, 2]
    elif alter == "rss":
        docs[-2]["kib"] = result["kib"] - 1
    elif alter == "truncated":
        del docs[1:3]
    elif alter == "finish":
        docs[-1]["finished"] = h["started"]
    elif alter == "launch":
        launch["index"] += 1
    elif alter == "precision":
        result["validation_cpu_ns"] = float(result["validation_cpu_ns"])
    elif alter == "clock":
        result["validation_cpu_ns"] = 10**15
    elif alter == "shard":
        h["shard"] = False
    elif alter == "practice":
        h["practice"] = True
    elif alter == "attempt":
        h["attempt"] = "2"
    prefix = b"".join(canonical(z) + b"\n" for z in docs[:-1])
    docs[-1]["prefix"] = digest(prefix)
    with pytest.raises(ValueError):
        journal.decode(prefix + canonical(docs[-1]) + b"\n", journal.KNOWN, 0)


def test_competitors_and_all_periods_reconcile():
    work = json.loads((study.HERE / "work.json").read_bytes())
    assert set(work) == set(known.KEYS)
    for score, data in work.items():
        assert data["full_periods"] == 170390702
        assert data["full_periods"] + data["reused"] == data["original_periods"] == 428950215
        assert data["kept"] + data["removed"] == data["periods"]
        assert data["subset_rust"] + data.get("subset_astropy", 0) == data["subset_calls"]
        assert data["refit"] == data["subset_periods"] <= data["removed"]
        assert data["full_rust"] == data["full_calls"] == 99
        assert data["original_rust"] == data["original_calls"] == 66
        if score == "weighted_likelihood":
            assert data["removed"] == 64680886 and data["refit"] == 1882556


def test_paired_outcomes_are_counts_of_sources():
    changes = read("changes.csv")
    assert len({(r["name"], r["setting"]) for r in changes}) == len(changes) == 132
    for r in read("transitions.csv"):
        cohort = r["cohort"]
        metric = r["metric"]
        subset = [
            c
            for c in changes
            if c["setting"] == r["setting"]
            and (
                cohort == "all"
                or (cohort == "primary" and c["primary"] == "True")
                or cohort == "table" + c["table"]
            )
        ]
        assert len(subset) == int(r["n"])
        cross = Counter((c["before_" + metric], c["during_" + metric]) for c in subset)
        assert cross["True", "True"] == int(r["retained"])
        assert cross["True", "False"] == int(r["lost"])
        assert cross["False", "True"] == int(r["gained"])
        assert cross["False", "False"] == int(r["missed"])
        assert int(r["during"]) - int(r["before"]) == int(r["gained"]) - int(r["lost"])
    primary = [
        r for r in changes if r["setting"] == "weighted_likelihood" and r["primary"] == "True"
    ]
    assert len(primary) == 15
    gains = {
        r["name"]: r["pre"]
        for r in primary
        if r["before_accepted_direct"] == "False" and r["during_accepted_direct"] == "True"
    }
    assert gains == {"J2219+5628": "True", "J1724+6044": "False"}
    assert all(
        r["before_accepted_direct"] == "False" or r["during_accepted_direct"] == "True"
        for r in primary
    )
    assert sum(r["before_accepted"] == "True" for r in primary) == 8
    assert all(r["during_accepted"] == "True" for r in primary)


def test_unmodified_windows_and_exact_phase_limits():
    before = read("../score_forecast/full.csv")
    after = read("limited.csv")
    assert len(before) == len(after) == 132
    assert len({tuple(r[k] for k in ("name", "center", "days", "duration")) for r in after}) == 71
    possible = 0
    for old, new in zip(before, after, strict=True):
        for field in (
            "index",
            "name",
            "objective",
            "weighted",
            "origin",
            "update",
            "final",
            "time",
            "magnitude",
        ):
            assert old[field] == new[field]
        if float(old["duration"]) <= float(old["days"]) / 2:
            # Some secondary peaks of equal power can disappear with the width restriction.
            for field in set(old) - {"maxima", "closest_steps"}:
                assert old[field] == new[field]
        assert float(new["duration"]) <= float(new["days"]) / 2
        minimum = Fraction(int(new["minimum_numerator"]), int(new["minimum_denominator"]))
        allowed = minimum <= Fraction(1, 2640)
        assert (new["threshold_attainable"] == "True") == allowed
        possible += allowed
        if new["phase_num"]:
            measured = Fraction(int(new["phase_num"]), int(new["phase_den"]))
            assert measured >= minimum and measured > Fraction(1, 2640)
        assert new["supported"] == "False"
    assert possible == 31


def test_decode_all_discovery_and_later_mask_bits():
    markup = (study.HERE / "compare.html").read_text()
    data = json.loads(
        markup.split('<script id="records" type="application/json">')[1].split("</script>")[0]
    )
    assert len(data["stars"]) == 33 and data["indices"] == [[i, i + 4] for i in range(4)]
    groups = known.forecast.sample.observations()
    totals = Counter()
    for star in data["stars"]:
        name = star["name"]
        t0, y0, t, y = known.forecast.dates(*(grp[name] for grp in groups))
        for tag, x, mag in (("discovery", t0, y0), ("later", t, y)):
            z = star[tag]
            raw = base64.b64decode(z["curve"]["points"], validate=True)
            n = z["n"]
            assert n == len(x) and len(raw) == 19 * n and len(z["fits"]) == 8
            flags = np.frombuffer(raw, dtype=np.uint8, offset=18 * n)
            totals[tag] += n
            model = BoxLeastSquares(x, -mag)
            for j, fit in enumerate(z["fits"]):
                mask = model.transit_mask(x, fit["days"], fit["duration"], fit["center"])
                assert digest(mask) == fit["mask"]
                np.testing.assert_array_equal((flags & (1 << j)) != 0, mask)
                state = star["results"][j % 4]["metrics"][j // 4]
                assert fit["hit"] == state["values"][panels.PRIMARY]
                if tag == "later":
                    assert state["inside"] == int(mask.sum())
                    assert not state["passed"]
    assert totals == {"discovery": 20879, "later": 45673}


def test_recompute_all_outputs():
    chosen, refs, stats, _ = verify.read()
    tables.write(study.HERE, tables.assemble(chosen, refs, stats), check=True)
