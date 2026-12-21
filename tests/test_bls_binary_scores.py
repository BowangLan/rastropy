"""The recorded 33-target comparison, paired changes and offline light curves."""

import base64
import csv
import io
import json
from copy import deepcopy
from xml.etree import ElementTree as ET

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.bls_objective import analysis as a
from docs.benchmarks.bls_objective import binaries, fold, study, verify
from docs.benchmarks.eclipse_grid.study import canonical, digest


@pytest.fixture(scope="module")
def data():
    return verify.known_records(refit=True)


def test_same_trials_and_sources_at_both_objectives(data):
    records, evidence = data
    counts = evidence["known"]
    assert counts["visits"] == 198 and counts["cases"] == 33
    assert counts["periods"] == 428950215
    assert counts["native"] + counts["delegated"] == 66
    assert counts["maxima_checked"] == counts["maxima"] >= 66
    assert [r.index for r in records] == list(range(33))
    for r in records:
        old = verify.binary(r.index)["science"]
        for band, v in r.science["bands"].items():
            ref = old["bands"][band]
            assert v["objective"] == "snr" and ref["objective"] == "likelihood"
            assert v["sha256"]["period"] == ref["sha256"]["period"]
            assert v["state"] == ref["state"]
            assert v["sha256"]["depth_snr"] == v["sha256"]["power"]


def test_first_peak_label_and_exact_changes(data):
    stars = a.systems(data[0])
    p = a.compare_known(stars)
    count, deltas = binaries.transitions(stars, a.SCORES)
    assert count["0"] == 5 and count["1"] == 6 and count["n"] == 15
    assert (count["retained"], count["gained"], count["lost"], count["missed"]) == (5, 1, 0, 9)
    gained = [
        r for r in stars if r["primary"] and r["snr"]["direct"] and not r["likelihood"]["direct"]
    ]
    assert [r["name"] for r in gained] == ["J1513+7037"] and not gained[0]["pre"]
    assert [gained[0][k]["in_transit"] for k in a.SCORES] == [346, 10]
    assert sum(t["mask"] for t in deltas) == 12
    assert count["0"] == count["lost"] + count["retained"]
    assert count["1"] == count["gained"] + count["retained"]
    assert count["1"] == p["known"]["snr"]["bounded"]["direct"]
    assert sum(count[k] for k in ("gained", "lost", "retained", "missed")) == 15
    assert p["known"]["likelihood"]["bounded"]["other_tied"] == 4
    for row, delta in zip(stars, deltas, strict=True):
        x, y = (row[k] for k in a.SCORES)
        assert delta["mask"] == (x["mask"] != y["mask"])
        assert delta["period"] == (x["days"] != y["days"])
        assert delta["cuts"] == (x["post"] != y["post"])
        for f in (x, y):
            offset = abs(1 / f["days"] - 1 / row["period"]) / f["df"]
            assert offset == f["steps"]
            assert f["direct"] == (offset <= 1)
            assert f["hit"] == f["direct"]
            assert f["closest_steps"] <= offset


def test_archived_timing_denominators_and_independent_repeats(data):
    rows = a.systems(data[0])
    timings = a.compare_known(rows)["timing"]
    for clock in ("cpu", "wall"):
        doc = timings[clock]
        for arm, rep in a.timing.CHECKS.items():
            for tag in (arm, rep):
                times = [r["costs"][clock][tag] for r in rows]
                assert len(times) == 33
                assert sum(times) / 1.0e9 == doc["seconds"][tag]
                assert sum(doc["components"][tag].values()) == pytest.approx(sum(times) / 1.0e9)
            x = doc["seconds"][arm] / doc["seconds"][rep]
            assert doc["sum"]["controls"][arm][0] == pytest.approx(x)
        for arm, score in doc["sum"]["scores"].items():
            assert score["ratio"][0] == pytest.approx(doc["seconds"][arm] / doc["seconds"]["rust"])
            checks = [doc["sum"]["controls"][k] for k in (arm, "rust")]
            valid = all(low >= 0.95 and high <= 1.05 for _, low, high in checks)
            assert valid == (score["decision"] != "Withheld")


def test_rebuild_includes_each_visit_and_all_exact_masks(data):
    files = binaries.artifacts(*data)
    for name, txt in files.items():
        assert (study.HERE / name).read_bytes() == txt.encode(), name
        if name.endswith(".svg"):
            root = ET.fromstring(txt)
            assert root.attrib["role"] == "img"
            if name.startswith("timing"):
                assert "428,950,215" in "".join(root.itertext())
            else:
                assert len(root.findall(".//{*}circle")) == 2 * 434
                assert "346 inside" in "".join(root.itertext())
                assert "10 inside" in "".join(root.itertext())
    events = list(csv.DictReader(io.StringIO(files["known-visits.csv"])))
    assert len({(j["index"], j["arm"]) for j in events}) == len(events) == 198
    assert all(int(r["measured_cpu_ns"]) > 0 and int(r["measured_wall_ns"]) > 0 for r in events)
    labels = list(csv.DictReader(io.StringIO(files["periods.csv"])))
    assert sum(r["primary"] == "True" for r in labels) == 30
    assert sum(r["preferred"] == "True" for r in labels) == 66
    html = files["compare.html"]
    assert "__DATA__" not in html and "__STYLE__" not in html and "__PLOTS__" not in html
    blob = html.split('<script id="records" type="application/json">')[1].split("</script>")[0]
    curves = json.loads(blob)["stars"]
    assert len(curves) == 33 and sum(c["n"] for c in curves) == 20879
    for idx, r in enumerate(curves):
        t, x, _ = study.prepare(idx, "known")[0][:3]
        raw = base64.b64decode(r["curve"]["points"], validate=True)
        assert len(raw) == 7 * len(t)
        xy = np.frombuffer(raw, dtype="<u2", count=len(t) * 3).reshape(len(t), 3)
        flags = np.frombuffer(raw, dtype=np.uint8, offset=6 * len(t))
        assert set(flags.tolist()) <= {0, 1, 2, 3}
        model = BoxLeastSquares(t, x)
        for j, f in enumerate(r["fits"]):
            period, width, center = f["days"], f["duration"], f["center"]
            mask = model.transit_mask(t, period, width, center)
            assert np.array_equal(mask, (flags & (1 << j)) != 0)
            assert mask.sum() == f["in_transit"]
            expected = ((t - center + period / 2) % period - period / 2) / period
            error = xy[:, j + 1] / 65535 - 0.5 - expected
            assert np.max(abs(error)) <= 0.5 / 65535 + 1.0e-14


def test_rounding_a_plot_coordinate_does_not_reclassify_a_point():
    t = np.array([0.0, 0.125 - 1e-10, 0.125, 0.25, 0.75, 0.875, 1.0])
    x = np.arange(t.size, dtype=float)
    ref = BoxLeastSquares(t, x).transit_mask(t, 1, 0.25, 0.0)
    fit = dict(days=1.0, duration=0.25, center=0.0, mask=digest(ref), in_transit=int(ref.sum()))
    result = fold.pack((t, x, None), [fit, fit])
    b = base64.b64decode(result["points"])
    xy = np.frombuffer(b, dtype="<u2", count=3 * len(t)).reshape(-1, 3)
    assert xy[1, 1] == xy[2, 1] and ref[1] and not ref[2]
    np.testing.assert_array_equal(np.frombuffer(b, dtype=np.uint8, offset=6 * t.size), ref * 3)
    with pytest.raises(ValueError, match="membership"):
        fold.pack((t, x, None), [dict(fit, mask="bad")])
    with pytest.raises(ValueError, match="number of fits"):
        fold.pack((t, x, None), [fit] * 9)


@pytest.mark.parametrize(
    "field,reason",
    [
        ("pid", "interpreter reused"),
        ("outcome", "arm and outputs"),
        ("index", "input order"),
        ("extra", "outputs changed"),
        ("cpu", "elapsed and CPU"),
    ],
)
def test_resealed_timing_log_must_still_reproduce_the_execution(field, reason):
    doc = study.HERE / "known00.jsonl"
    events = [json.loads(b) for b in doc.read_bytes().splitlines()]
    item = events[2]
    if field == "pid":
        item["visit"]["pid"] = events[1]["visit"]["pid"]
    if field == "outcome":
        item["visit"]["outcome"] = "0" * 64
    if field == "index":
        item["index"] += 1
    if field == "extra":
        item["science"] = events[1]["science"]
    if field == "cpu":
        item["visit"]["clocks"]["long"]["search"][1] = 0
    prefix = b"".join(canonical(x) + b"\n" for x in events[:-1])
    raw = prefix + canonical(dict(events[-1], prefix=digest(prefix))) + b"\n"
    with pytest.raises(ValueError, match=reason):
        verify.decode(raw, "known", 0)


def test_input_or_grid_change_cannot_be_attributed_to_the_objective(data):
    item = data[0][0]
    reference = verify.binary(item.index)["science"]
    old = deepcopy(reference)
    old["bands"]["short"]["sha256"]["period"] = "0" * 64
    with pytest.raises(ValueError, match="period order"):
        verify.common(item, old)
    old = deepcopy(reference)
    old["bands"]["long"]["no_fit"] = [1]
    with pytest.raises(ValueError, match="no-fit positions"):
        verify.common(item, old)
    with pytest.raises(ValueError, match="record digest"):
        verify.read("known", 0, "0" * 64)
