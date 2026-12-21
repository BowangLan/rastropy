"""Registered evidence, physical interpretation and reproducible charts for both weights."""

import base64
import csv
import io
import json
from collections import Counter
from copy import deepcopy
from xml.etree import ElementTree as ET

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.weighted_bls import analysis as a
from docs.benchmarks.weighted_bls import charts, crossover, graphic, study, verify


@pytest.fixture(scope="module")
def evidence():
    return a.load(refit=True)


@pytest.fixture(scope="module")
def files(evidence):
    return charts.artifacts(*evidence)


@pytest.mark.parametrize("key,maxima,differences", [("likelihood", 76, 15), ("snr", 78, 9)])
def test_paired_grids_and_all_tied_masks(evidence, key, maxima, differences):
    stars, meta, records = evidence
    assert meta["weighted"][key] == dict(
        native=66,
        delegated=0,
        missing=0,
        targets=33,
        visits=198,
        observations=20879,
        trials=428950215,
        maxima=maxima,
        checked=maxima,
        residual=0,
        mask_difference=differences,
    )
    assert len(records[key]) == len(stars) == 33
    assert {r.job for r in records[key]} == set(verify.JOBS[key])
    for i, (r, record) in enumerate(zip(stars, records[key], strict=True)):
        doc = record.science
        assert r["index"] == record.index == i
        assert r["name"] == doc["inputs"]["name"]
        assert len(record.visits) == 6
        assert len({v["outcome"] for v in record.visits}) == 1
        assert Counter(v["arm"] for v in record.visits) == Counter(study.timing.PLAN[i])
        t, x, e = study.read(i, False)[:3]
        assert digest(e) == doc["inputs"]["dy"]
        for band, entry in doc["bands"].items():
            box = r["windows"][a.MEASURED[key]][band]
            hashes = entry["sha256"]
            assert (
                hashes["power"] == hashes[{"snr": "depth_snr", "likelihood": "log_likelihood"}[key]]
            )
            assert hashes["mask"] == box["mask"]
            assert digest(np.stack([t, x])) == entry["input_sha256"]
            assert box["binned"] - box["bins_only"] == box["in_transit"] - box["mask_only"]
            assert box["inside_weight"] + box["outside_weight"] == pytest.approx(
                box["total_weight"]
            )


def test_photometry_and_model_state_are_enforced(evidence):
    r = evidence[2]["likelihood"][0]
    _, info = study.prepare(r.index, False)
    prior = verify.original(r.index)["science"]
    with pytest.raises(ValueError, match="photometry"):
        a.check_common(r, prior, dict(info, dy="0" * 64))
    for field, reason in [
        ("state", "uncertainties missing"),
        ("period", "same periods"),
        ("input_sha256", "changed input_sha256"),
        ("df", "changed df"),
    ]:
        corrupt = deepcopy(prior)
        part = corrupt["bands"]["short"]
        if field == "state":
            part["state"] = r.science["bands"]["short"]["state"]
        elif field == "period":
            part["sha256"][field] = "0" * 64
        else:
            part[field] = 0
        with pytest.raises(ValueError, match=reason):
            a.check_common(r, corrupt, info)


@pytest.mark.parametrize(
    "kind,message",
    [
        ("source", "revision"),
        ("clock", "elapsed and CPU"),
        ("pid", "interpreter reuse"),
        ("order", "arm and outputs"),
        ("outcome", "arm and outputs"),
        ("build", "loaded native"),
        ("route", "expected dispatch"),
        ("extra", "output drift"),
        ("attempt", "registered attempt"),
    ],
)
def test_modified_journal_with_recomputed_footer_is_rejected(kind, message):
    source = study.HERE / "likelihood00.jsonl"
    events = [json.loads(line) for line in source.read_bytes().splitlines()]
    head, first, second = events[:3]
    v = first["visit"]
    assert v["arm"] == "rust"
    if kind == "source":
        head["sources"]["current"] = "a" * 64
    elif kind == "clock":
        v["clocks"]["short"]["grid"][1] = 0
    elif kind == "pid":
        second["visit"]["pid"] = v["pid"]
    elif kind == "order":
        v["arm"] = second["visit"]["arm"]
    elif kind == "outcome":
        first["science"]["bands"]["long"]["peak"] += 1
    elif kind == "build":
        v["native"] = "0" * 64
    elif kind == "route":
        v["clocks"]["long"]["route"] = None
    elif kind == "extra":
        second["science"] = first["science"]
    elif kind == "attempt":
        head["attempt"] = "2"
    prefix = b"".join(canonical(e) + b"\n" for e in events[:-1])
    raw = prefix + canonical(dict(events[-1], prefix=digest(prefix))) + b"\n"
    with pytest.raises(ValueError, match=message):
        verify.decode(raw, "likelihood", 0)
    with pytest.raises(ValueError, match="registered journal"):
        verify.read("likelihood", 0, digest(raw))


@pytest.mark.parametrize(
    "score,lost,ties,times",
    [
        (
            "likelihood",
            {"J1637+4917", "J1747+5529", "J2219+5628", "J1724+6044"},
            (4, 2),
            (9.003, 1.565),
        ),
        ("snr", {"J1637+4917", "J1747+5529", "J1513+7037"}, (4, 3), (16.227, 1.713)),
    ],
)
def test_scientific_effect_is_separate_from_speedup(evidence, score, lost, ties, times):
    stars = evidence[0]
    st = a.compare(stars)[score]
    k0, k1 = a.pair(score)
    primary = [r for r in stars if r["primary"]]
    assert len(primary) == 15
    assert {r["name"] for r in primary if r[k0]["direct"] and not r[k1]["direct"]} == lost
    assert not any(not r[k0]["direct"] and r[k1]["direct"] for r in primary)
    for i, k in enumerate((k0, k1)):
        assert sum(r[k]["steps"] <= 1 for r in primary) == st["change"][str(i)]
        assert sum(r[k]["closest_steps"] <= 1 < r[k]["steps"] for r in primary) == ties[i]
        for r in primary:
            assert r[k]["direct"] == (abs(1 / r[k]["days"] - 1 / r["period"]) / r[k]["df"] <= 1)
            assert graphic.result(r[k])[0] == (
                "Match" if r[k]["direct"] else "Tie" if r[k]["closest_steps"] <= 1 else "Miss"
            )
    for clock in ("cpu", "wall"):
        metrics = st["timing"][clock]
        for arm, control in a.base.timing.CHECKS.items():
            for visit in (arm, control):
                total = sum(r["measurement"][score]["costs"][clock][visit] for r in stars)
                assert total / 1e9 == metrics["seconds"][visit]
            actual, lo, hi = metrics["sum"]["controls"][arm]
            assert actual == pytest.approx(metrics["seconds"][arm] / metrics["seconds"][control])
            assert 0.95 <= lo <= hi <= 1.05
        for arm, expected in zip(("stock", "preview"), times, strict=True):
            claim = metrics["sum"]["scores"][arm]
            assert claim["decision"] == "Faster" and claim["ratio"][1] > 1
            assert metrics["seconds"][arm] / metrics["seconds"]["rust"] == pytest.approx(
                claim["ratio"][0]
            )
            if clock == "cpu":
                assert round(claim["ratio"][0], 3) == expected


def test_rebuild_all_public_records_and_charts(files):
    for name, txt in files.items():
        assert (study.HERE / name).read_bytes() == txt.encode(), name
        if name.endswith(".svg"):
            root = ET.fromstring(txt)
            assert root.attrib["role"] == "img"
            labels = [t.text for t in root.findall(".//{*}text")]
            if name.startswith("recovery"):
                assert labels.count("Match") == 15
                assert labels.count("Tie") == 13
                assert labels.count("Miss") == 32
                assert labels[-(6 if "mobile" in name else 5)] == "1/15"
            else:
                assert any("428,950,215" in x for x in labels)
    visits = list(csv.DictReader(io.StringIO(files["visits.csv"])))
    assert len({(r["objective"], r["index"], r["arm"]) for r in visits}) == len(visits) == 396
    assert all(x["long_route"] == x["short_route"] for x in visits)
    labels = list(csv.DictReader(io.StringIO(files["periods.csv"])))
    assert sum(r["preferred"] == "True" for r in labels) == 132
    assert sum(r["primary"] == "True" for r in labels) == 60
    boxes = list(csv.DictReader(io.StringIO(files["boxes.csv"])))
    assert sum(r["global_peak"] == "True" for r in boxes) == 132
    assert len(boxes) == 264


def test_rounded_coordinates_keep_each_exact_geometric_mask(files):
    html = files["compare.html"]
    blob = html.split('<script id="records" type="application/json">')[1].split("</script>")[0]
    scene = json.loads(blob)
    assert [p["indices"] for p in scene["pairs"]] == [[0, 2], [1, 3]]
    assert sum(r["n"] for r in scene["stars"]) == 20879
    for r in scene["stars"]:
        t, x, e = study.read(r["index"], False)[:3]
        raw = base64.b64decode(r["curve"]["points"], validate=True)
        assert len(raw) == 11 * len(t)
        flags = np.frombuffer(raw, dtype=np.uint8, offset=10 * len(t))
        assert np.all(flags < 16) and len(r["fits"]) == 4
        for j, f in enumerate(r["fits"]):
            model = BoxLeastSquares(t, x, dy=e if j >= 2 else None)
            mask = model.transit_mask(t, f["days"], f["duration"], f["center"])
            assert np.array_equal((flags & (1 << j)) != 0, mask)
            assert int(mask.sum()) == f["in_transit"]
            box = f["box"]
            assert box["n"] - box["only_bin"] == f["in_transit"] - box["only_mask"]


def test_exploratory_refits_hold_period_fixed_and_reoptimize_the_window(files, evidence):
    rows = list(csv.DictReader(io.StringIO(files["crossover.csv"])))
    assert len(rows) == 132
    seen = set()
    for row in rows:
        r = evidence[0][int(row["index"])]
        weighted = row["weighted"] == "True"
        k = a.pair(row["objective"])[weighted]
        alt = a.pair(row["objective"])[not weighted]
        assert float(row["other_days"]) == r[alt]["days"]
        assert float(row["days"]) == r[k]["days"]
        assert 0 < float(row["relative_power"]) <= 1
        if row["days"] == row["other_days"]:
            assert row["bin_digest"] == row["refit_bin_digest"]
            assert float(row["relative_power"]) == 1
        if row["primary"] == "True" and row["direct"] == "True" and row["other_direct"] == "False":
            assert not weighted
            assert float(row["weight_share"]) < float(row["share"])
            assert float(row["error_in"]) > float(row["error_out"])
            seen.add((row["name"], row["bin_digest"]))
    assert len(seen) == 5
    r = evidence[0][0]
    series = study.read(0, False)
    box = r["windows"]["snr"][r["snr"]["selected"]]
    with pytest.raises(ValueError, match="phase bins"):
        crossover.counts(series, dict(box, bin_digest="0" * 64))
