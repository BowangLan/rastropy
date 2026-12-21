"""External labels, exact WISE calendar totals, and the full follow-up comparison."""

import csv
import json
from fractions import Fraction

import numpy as np
import pytest

from docs.benchmarks.infrared_alerts import analysis, charts, records, search
from docs.benchmarks.infrared_cadence import windows

BASE = search.HERE


def table(name):
    with (BASE / (name + ".csv")).open(newline="") as src:
        return list(csv.DictReader(src))


def test_preserve_every_original_candidate_and_external_date():
    observed = table("observed")
    assert len(observed) == 1164
    original = analysis.previous("infrared_controls/outcomes.csv", analysis.PAIRS)
    names = analysis.previous("infrared_controls/pairs.csv", analysis.NAMES)
    for old, pair, h, f in zip(original, names, observed[::2], observed[1::2], strict=True):
        assert pair["parent"] == h["source"] == h["parent"] == f["parent"] == old["parent"]
        assert pair["control"] == f["source"] == old["control"]
        assert h["name"] == pair["host"] and f["name"] == pair["name"]
        for group, r in (("host", h), ("field", f)):
            assert r["sample"] == group
            assert float(r["ref_mjd"]) == float(old["published"])
            assert r["run"] == old[group + "_flag"]
            assert int(r["run"]) + int(r["review"]) <= 1
            if int(r["run"]):
                assert float(r["alert_mjd"]) == float(old[group + "_peak"])
                assert r["within_90_days"] == old[group + "_near"]
            if r["alert_mjd"]:
                offset = float(r["alert_mjd"]) - float(r["ref_mjd"])
                assert offset == float(r["offset_days"])
                assert int(r["within_90_days"]) == int(abs(offset) <= 90)
            else:
                assert (r["offset_days"], r["score"], r["review_visit"]) == ("", "", "")
    new = [q for q in observed if int(q["review"])]
    assert len(new) == 16 and all(q["sample"] == "host" for q in new)
    assert [q["source"] for q in new if int(q["within_90_days"]) == 0] == ["6433586"]


def test_table_counts_use_exact_all_source_denominator_even_for_empty_curves():
    cases = table("injections")
    assert len({(p["source"], p["index"]) for p in cases}) == len(cases) == 3962
    assert len({p["source"] for p in cases}) == 278
    assert all(p["W2_only"] != "added" for p in cases)
    w1 = [p["source"] for p in cases if p["W1_only"] == "added"]
    assert w1 == ["106676627"] * 18
    rates = table("rates")
    assert len(rates) == 49
    for r in rates:
        days, setting = int(r["days"]), r["setting"]
        denom = 582 * windows.span(days)
        column = f"days{days}_ticks"
        ticks = {k: 0 for k in search.KINDS}
        for p in cases:
            ticks[p[setting]] += int(p[column])
        active = sum(ticks.values())
        assert denom == int(r["denominator_ticks"]) >= active == int(r["eligible_ticks"])
        assert ticks["added"] == int(r["added_ticks"]) and ticks["existing"] == 0
        assert float(r["given_eligible"]) == float(Fraction(ticks["added"], active))
        for label, n in ticks.items():
            assert float(r[label]) == float(Fraction(n, denom))
        if setting.endswith("_only"):
            assert r["two_visit"] == r["combined"] == ""
        else:
            assert float(r["two_visit"]) + float(r["added"]) == float(r["combined"])


@pytest.mark.parametrize("damage", ["negative", "inconsistent", "too long", "wrong type"])
def test_calendar_rejects_invalid_counts(damage):
    ticks = np.zeros((582, 7, 7, 5), dtype=np.int64)
    if damage == "negative":
        ticks[0, 0, :, -1] = -1
    elif damage == "inconsistent":
        ticks[0, 0, 4, 0] = 1
    elif damage == "too long":
        ticks[0, 0, :, 0] = windows.span(30) + 1
    else:
        ticks = ticks.astype(float)
    with pytest.raises(ValueError, match="calendar totals|common eligible dates"):
        analysis.rates(ticks)


def test_public_record_and_preexisting_data_are_bound(tmp_path):
    damaged = tmp_path / "wrong.json.xz"
    damaged.write_bytes(records.PATH.read_bytes()[:-2])
    with pytest.raises(ValueError, match="alert archive"):
        records.read(path=damaged)
    with pytest.raises(ValueError, match="comparison"):
        analysis.previous("infrared_controls/outcomes.csv", analysis.NAMES)


def test_paired_intervals_preserve_constant_columns_and_identical_outcomes():
    x = np.linspace(0, 1, 30)
    a, b, c, d = analysis.resample(np.column_stack((x, x, np.ones_like(x), np.zeros_like(x))))
    assert a == b and a[0] < 0.5 < a[1] and c == [1.0, 1.0] and d == [0.0, 0.0]
    v = json.loads((BASE / "summary.json").read_bytes())["summary"]
    assert v["field"]["interval"] == [0, 0]
    assert 0.00655 < v["field"]["wilson"][1] < 0.00656
    assert v["primary"]["added_ticks"] == 35620393059102044
    assert v["fits"] == 57154 and v["edges"] == 312679


def test_fresh_replay_and_all_public_bytes():
    assert charts.render(check=True) == 13
