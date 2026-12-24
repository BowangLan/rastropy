"""Keep every Gaia position and compare all plotted decisions to their original calls."""

import base64
import csv
import io
import json
from copy import deepcopy
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.bls_objective import analysis as a
from docs.benchmarks.bls_objective import fields, study, verify
from docs.benchmarks.eclipse_grid.study import digest


@pytest.fixture(scope="module")
def panel():
    # Refit the winner in each band here. Refitting all 10,570,814 tied maxima takes over
    # half an hour. Use `fields --git --grids --refit --check` for the complete replay.
    rows, counts, _, original = verify.read_group("gaia", verify.inventory("gaia"))
    files = fields.artifacts(rows, original, counts)
    return rows, counts, original, files


def records(files):
    data = files["survey.html"].split('<script id="records" type="application/json">')[1]
    return json.loads(data.split("</script>")[0])


def parse_csv(text):
    return list(csv.DictReader(io.StringIO(text)))


def test_snr_call_matches_its_reference_and_uses_the_same_likelihood_axes(panel):
    rows, totals, original, _ = panel
    assert totals["visits"] == 768 and totals["cases"] == 384
    assert totals["eligible"] == 383 and totals["periods"] == 4_731_207_631
    assert totals["native"] + totals["delegated"] == 766
    assert totals["maxima_checked"] == 766 and totals["maxima"] == 10_570_814
    assert totals["no_fit"] == 14_528
    for row in rows:
        ref = original[row.index, row.case].block["science"]
        assert row.science["inputs"] == ref["inputs"]
        assert row.science["bands"].keys() == ref["bands"].keys()
        for name, band in row.science["bands"].items():
            old = ref["bands"][name]
            assert old["objective"] == "likelihood" and band["objective"] == "snr"
            assert band["sha256"]["period"] == old["sha256"]["period"]
            assert band["no_fit"] == old.get("no_fit", [])
            if not band["no_fit"]:
                assert band["sha256"]["depth_snr"] == band["sha256"]["power"]


def test_all_visits_and_absolute_costs(panel):
    rows, _, _, files = panel
    visits = parse_csv(files["field-visits.csv"])
    assert len(visits) == 768 and len({(r["index"], r["case"], r["arm"]) for r in visits}) == 768
    for row, left, right in zip(rows, visits[::2], visits[1::2], strict=True):
        assert {left["arm"], right["arm"]} == {"stock", "rust"}
        assert left["outcome"] == right["outcome"]
        assert [int(v["pid"]) for v in (left, right)] == [v["pid"] for v in row.visits]
    assert sum(v["arm"] == "stock" and v["order"] == "0" for v in visits) == 192
    view = records(files)
    for case, times in view["times"].items():
        for arm, t in times.items():
            v = [r for r in visits if r["arm"] == arm and case in ("combined", r["case"])]
            assert len(v) == t["visits"]
            assert sum(bool(r["measured_cpu_ns"]) for r in v) == t["eligible"]
            for clock in ("cpu", "wall"):
                ns = sum(int(r[f"measured_{clock}_ns"] or 0) for r in v)
                assert t[clock] == ns / 1e9
            assert t["mib"] == max(int(r["rss_kib"]) for r in v) / 1024


def test_published_outputs_and_complete_plotted_masks(panel):
    files = panel[3]
    for name, body in files.items():
        assert (study.HERE / name).read_bytes() == body.encode()
        if name.endswith(".svg"):
            assert ElementTree.fromstring(body).attrib["role"] == "img"
    for pattern in ("__DATA__", "__PLOTS__", "__STYLE__"):
        assert pattern not in files["survey.html"]
    view = records(files)
    data = view["policies"][0]["rows"]
    outcomes = parse_csv(files["field-outcomes.csv"])
    assert len(outcomes) == 768
    missing = 0
    for left, right in zip(outcomes[::2], outcomes[1::2], strict=True):
        r = data[left["case"]][int(left["index"])]
        assert left["source"] == right["source"] == r["source"]
        assert left["case"] == right["case"] == r["case"]
        if not r["eligible"]:
            assert r["case"] == "limit4" and not r["curve"] and not r["fits"]
            assert left["hit"] == right["hit"] == "False"
            missing += 1
            continue
        raw = base64.b64decode(r["curve"]["points"], validate=True)
        assert len(raw) == 7 * r["n"]
        bits = np.frombuffer(raw, dtype=np.uint8, offset=6 * r["n"])
        assert np.all(bits < 4)
        for j, out in enumerate((left, right)):
            assert out["objective"] == a.SCORES[j]
            assert digest((bits & (1 << j)) != 0) == out["mask"]
            assert str(r["fits"][j]["confirmed"]) == out["confirmed"]
            assert str(r["fits"][j]["hit"]) == out["hit"]
    assert missing == 1


def test_paired_bootstrap_reuses_position_indices_for_every_depth(panel):
    files = panel[3]
    comparisons = parse_csv(files["field-pairs.csv"])
    assert len(comparisons) == 28
    data = records(files)["policies"][0]["rows"]
    indices = np.random.default_rng(3822026).integers(0, 64, (10_000, 64))
    for r in comparisons:
        subset = r["group"]
        rows = data[r["case"]]
        if subset in ("short", "long"):
            assert not r["lower_pp"] and not r["upper_pp"]
            rows = [v for v in rows if v["band"] == subset]
        assert len(rows) == int(r["n"])
        expected = []
        for v in rows:
            eligible = v["eligible"] and (subset != "screen" or v["passes"])
            flag = "hit" if r["metric"] == "counts" else "confirmed"
            expected.append(tuple(eligible and fit[flag] for fit in v["fits"]) or (False, False))
        assert expected.count((False, True)) == int(r["gained"])
        assert expected.count((True, False)) == int(r["lost"])
        assert expected.count((True, True)) == int(r["retained"])
        assert expected.count((False, False)) == int(r["missed"])
        if subset in ("short", "long") or r["metric"] == "supported":
            continue
        differences = np.array([int(y) - int(x) for x, y in expected])
        intervals = 100 * differences[indices].mean(axis=1)
        np.testing.assert_allclose(
            np.percentile(intervals, [2.5, 97.5]), [float(r["lower_pp"]), float(r["upper_pp"])]
        )


def test_map_rejects_reordering_missing_cases_and_a_flipped_control(panel):
    items = records(panel[3])["policies"][0]
    stats = deepcopy(items["stats"])
    for result in stats.values():
        for data in result.values():
            for m in ("counts", "supported"):
                t = data[m]
                t["likelihood"], t["snr"] = t.pop("totals")
    curves = items["rows"]
    fields.policy(curves, stats)
    with pytest.raises(ValueError, match="scenario"):
        fields.policy({k: v for k, v in curves.items() if k != "shuffled"}, stats)
    target = curves["observed"]
    target.reverse()
    with pytest.raises(ValueError, match="Gaia identities"):
        fields.policy(curves, stats)
    target.reverse()
    entry = target[0]["fits"][0]
    entry["hit"] = not entry["hit"]
    with pytest.raises(ValueError, match="paired map"):
        fields.policy(curves, stats)
