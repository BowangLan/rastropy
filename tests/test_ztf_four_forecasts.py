"""Independently recover all fixed predictions from the published period table."""

import base64
import csv
import io
import json
from collections import Counter
from fractions import Fraction
from xml.etree import ElementTree as ET

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.score_forecast import analysis as a
from docs.benchmarks.score_forecast import combined, report


def fixed_fits(groups):
    """The CSV is the independent handoff between the two analyses."""
    stars = {}
    path = a.HERE.parent / "weighted_bls" / "periods.csv"
    with path.open() as f:
        for r in csv.DictReader(f):
            if r["preferred"] != "True":
                continue
            name = r["name"]
            period = float(r["published_days"])
            meta = dict(
                name=name,
                index=int(r["target"]),
                n=len(groups[0][name]),
                period=period,
                periods=int(r["periods"]),
                pre=r["pre"] == "True",
                ref=r["label"],
                primary=r["table"] == "1" and 0.004 <= period <= 0.1,
            )
            star = stars.setdefault(name, meta.copy())
            assert all(star[k] == v for k, v in meta.items())
            key = ("weighted_" if r["weighted"] == "True" else "") + r["objective"]
            assert key not in star
            times = {k: float(r[k]) for k in ("days", "duration", "center")}
            post = r["accepted"] == "True"
            star[key] = dict(
                **times,
                candidate=dict(**times, accepted=post),
                post=post,
                in_transit=int(r["in_transit"]),
                mask=r["mask"],
                maxima=int(r["maxima"]),
                selected=r["band"],
                rejected=r["rejected"],
                direct=r["direct"] == "True",
                steps=float(r["steps"]),
                closest_steps=float(r["closest_steps"]),
                labels={r["label"]: dict(period=period)},
            )
    assert len(stars) == 33 and all(set(a.KEYS) <= s.keys() for s in stars.values())
    return list(stars.values())


@pytest.fixture(scope="module")
def study():
    groups = a.sample.observations()
    rows = a.evaluate(fixed_fits(groups), groups)
    files = combined.artifacts(rows, groups)
    return groups, rows, files


def test_four_way_records_rebuild_and_preserve_originals(study):
    _, rows, files = study
    for name, raw in files.items():
        assert raw == (a.HERE / name).read_bytes(), name
        if name.endswith(".svg"):
            root = ET.fromstring(raw.decode())
            assert root.attrib["role"] == "img"
            texts = [t.text for t in root.findall(".//{*}text")]
            assert all(x in texts for x in ["0.451", "0.510", "0.349", "0.498"])
    full = list(csv.DictReader(io.StringIO(files["full.csv"].decode())))
    assert Counter(r["name"] for r in full) == {s["name"]: 4 for s in rows}
    assert sum(r["weighted"] == "True" for r in full) == 66
    with (a.HERE / "equal.csv").open() as f:
        assert [r for r in full if r["weighted"] == "False"] == list(csv.DictReader(f))
    assert len(files["changes.csv"].splitlines()) == 133
    assert sum(int(r["later"]) for r in full) == 45673 * 4


@pytest.mark.parametrize(
    "i,counts,means",
    [
        (0, (8, 4, 21, 12, 12, 12), 0.05932376552739957),
        (1, (11, 6, 16, 17, 16, 17), 0.14847725996722735),
        (2, (10, 13, 10, 23, 20, 23), -0.10133309391385165),
        (3, (10, 10, 13, 20, 16, 20), -0.012179599474023861),
    ],
)
def test_recover_all_paired_changes_from_integer_counts(study, i, counts, means):
    _, rows, files = study
    s = json.loads(files["summary.json"])["changes"][i]
    assert (
        tuple(
            s[k]
            for k in (
                "higher",
                "lower",
                "same",
                "changed_peak",
                "changed_discovery",
                "changed_later",
            )
        )
        == counts
    )
    deltas = []
    for r in rows:
        values = []
        for key in (s["first"], s["second"]):
            p = r["fits"][key]["phase"]
            assert p["n"] == r["update"] + r["final"]
            n_in = p["inside"]
            n_out = p["n"] - n_in
            assert min(n_in, n_out) >= 5 and p["pairs"] == n_in * n_out
            assert p["brighter"] + p["fainter"] + p["equal"] == p["pairs"]
            values.append(Fraction(p["fainter"] - p["brighter"], n_in * n_out))
        delta = values[1] - values[0]
        assert delta == Fraction(*map(int, a.difference(r, *a.PAIRS[i])["fraction"]))
        deltas.append(delta)
    mean = sum(deltas) / len(rows)
    assert mean == Fraction(*map(int, s["fraction"]))
    assert float(mean) == means
    assert (sum(d > 0 for d in deltas), sum(d < 0 for d in deltas), deltas.count(0)) == counts[:3]


def test_observing_limits_do_not_shrink_the_denominator(study):
    _, rows, files = study
    summary = json.loads(files["summary.json"])
    assert summary["predictions"] == 132 and summary["divisor"] == 2640
    overlap = report.overlap(rows)
    assert overlap == summary["overlap"]
    assert overlap["masks"] == overlap["solutions"] == 77
    assert overlap["positions"] == [17, 7, 4, 3, 2]
    assert overlap["smallest"]["name"] == "NZ_Boo"
    for k, expected in zip(a.KEYS, [8, 7, 7, 10], strict=True):
        m = summary["methods"][k]
        assert m["limits"] == dict(timing=33 - expected, possible=expected)
        assert m["passes"] == []
        for cut, counts in m["selected"].items():
            subset = [
                s["fits"][k]
                for s in rows
                if (cut not in ("both", "initial") or s["pre"])
                and (cut not in ("post", "both") or s["fits"][k]["post"])
            ]
            assert counts["count"] == counts["eligible"] == len(subset)
            assert counts["possible"] == sum(f["limit"]["possible"] for f in subset)
            assert counts["supported"] == 0
        for r in rows:
            p = r["fits"][k]["phase"]
            limit = r["fits"][k]["limit"]
            ideal = Fraction(*map(int, limit["fraction"]))
            assert (ideal <= Fraction(1, 2640)) == limit["possible"]
            if p["centered"] > 0:
                observed = Fraction(*map(int, p["fraction"]))
                assert observed >= ideal and observed > Fraction(1, 2640)
            else:
                assert p["tail"] is None and p["reason"] == "direction"


def test_chart_preserves_the_original_fit_and_all_membership_bits(study):
    groups, rows, files = study
    text = files["compare.html"].decode()
    scene = json.loads(
        text.split('<script id="records" type="application/json">')[1].split("</script>")[0]
    )
    assert scene["divisor"] == 2640 and len(scene["stars"]) == 33
    assert [s["indices"] for s in scene["settings"]] == [list(ij) for ij in a.PAIRS]
    for r, s in zip(rows, scene["stars"], strict=True):
        name = s["name"]
        assert r["name"] == name
        t0, y0, t, y = a.dates(*(g[name] for g in groups))
        for tag, times, mags in (("discovery", t0, y0), ("later", t, y)):
            z = s[tag]
            raw = base64.b64decode(z["curve"]["points"], validate=True)
            assert len(raw) == 11 * len(times) and z["n"] == len(times)
            flags = np.frombuffer(raw, dtype=np.uint8, offset=10 * len(times))
            assert np.all(flags < 16)
            for j, k in enumerate(a.KEYS):
                fit = r["fits"][k]
                p, w, c = [fit[k] for k in ("days", "duration", "center")]
                shown = z["fits"][j]
                assert (shown["days"], shown["duration"], shown["center"]) == (p, w, c)
                expected = BoxLeastSquares(times, -mags).transit_mask(times, p, w, c)
                assert digest(expected) == shown["mask"]
                assert np.array_equal(expected, (flags & (1 << j)) != 0)
                if tag == "later":
                    assert int(expected.sum()) == s["metrics"][j]["inside"]
                    assert s["metrics"][j]["contrast"] == fit["phase"]["contrast"]
    initial = scene["stars"][scene["start"]]
    assert initial["name"] == "J1513+7037"
    assert [c["inside"] for c in initial["metrics"]] == [1215, 41, 1228, 1232]
    assert [c["possible"] for c in initial["metrics"]] == [False, False, True, True]
    assert [c["direct"] for c in initial["later"]["fits"]] == [False, True, False, False]
