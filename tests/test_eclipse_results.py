"""Regenerate the full-grid comparisons and independently check their controls and folds."""

import json
import re
from copy import deepcopy
from statistics import median
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.eclipse_grid import charts, folds, verify
from docs.benchmarks.eclipse_grid.study import ARMS, HERE


def embedded():
    page = (HERE / "compare.html").read_text()
    assert "<script src=" not in page
    match = re.search(r'<script type="application/json" id="records">(.*?)</script>', page)
    assert match
    return json.loads(match[1])


def test_elapsed_bars_from_raw_times():
    files = charts.files()
    for name, content in files.items():
        assert (HERE / name).read_bytes() == content.encode()
    for size in ("", "-mobile"):
        svg = ElementTree.fromstring(files["elapsed" + size + ".svg"])
        groups = svg.findall("{*}g")
        assert [g.get("id") for g in groups] == list(charts.LABELS)
        for g in groups:
            case = g.get("id")
            frames = verify.read(case)["rounds"][1:]
            clocks = [{s["arm"]: s["wall"] for s in row["visits"]} for row in frames]
            times = {a: median(r[a] for r in clocks) for a in ARMS}
            bars = [r for r in g.findall("{*}rect") if r.get("class") != "track"]
            assert [b.get("class") for b in bars] == ["stock", "current"]
            assert float(bars[1].get("width")) == pytest.approx(
                float(bars[0].get("width")) * times["rust"] / times["stock"], abs=5.1e-7
            )
            assert ("Miss" if case == "j1637" else "Hit") in "".join(g.itertext())


@pytest.mark.parametrize("case", verify.JOBS)
def test_paired_cost_and_independent_control(case):
    raw = verify.read(case)
    assert verify.check_result(case, raw) == []
    stats = embedded()[case]["clocks"]
    assert len(raw["rounds"]) == 9
    rows = [{v["arm"]: v for v in r["visits"]} for r in raw["rounds"][1:]]
    for arm in ARMS:
        assert stats["peak"][arm][1] == max(r[arm]["peak_kib"] for r in rows) / 1024
        assert len({r[arm]["pid"] for r in rows}) == 8
    for clock in ("wall", "cpu"):
        cost = stats[clock]
        samples = {a: np.array([r[a][clock] for r in rows]) for a in ARMS}
        assert cost["median"] == {a: median(v) / 1e9 for a, v in samples.items()}
        stock, control, rust, repeat = (samples[k] for k in ARMS)
        rng = np.random.default_rng(3802026)
        indices = rng.integers(8, size=(10000, 8))
        for value, data in (
            (cost["ratio"], stock / rust),
            (cost["saving"], (stock - rust) / 1e9),
            (cost["checks"]["stock"], stock / control),
            (cost["checks"]["rust"], rust / repeat),
        ):
            distribution = np.median(data[indices], axis=1)
            limits = np.quantile(distribution, [0.025, 0.975])
            np.testing.assert_allclose(value, [median(data), *limits], rtol=1e-15, atol=0)
        assert all(0.95 <= lo <= hi <= 1.05 for _, lo, hi in cost["checks"].values())
        assert cost["decision"] == "Faster" and not cost["hundred"]


@pytest.mark.parametrize("case", verify.JOBS)
def test_phase_windows_and_recovery(case):
    science = verify.read(case)["science"]
    verify.reconstruct(case, science)
    data = embedded()[case]
    t = np.asarray(data["time"])
    peaks = data["peaks"]
    assert len(t) == data["sizes"][0]
    assert np.flatnonzero(data["power"] == np.float64(science["peak"])).tolist() == [
        peak["local"] for peak in peaks
    ]
    assert len(data["power"]) == len(data["frequency"]) == 14
    for peak in peaks:
        p = peak["period"]
        # Independent cyclic distance formulation for these four observed maxima.
        orbit = (t - peak["center"]) / p
        phase = orbit - np.rint(orbit)
        keep = np.abs(phase) < peak["duration"] / (2 * p)
        assert np.flatnonzero(keep).tolist() == peak["inside"]
        assert verify.digest(keep) == science["sha256"]["mask"]
        assert data["frequency"][peak["local"]] == peak["offset"]
        if case != "j1637":
            injected = (t + 0.0005 - 0.002) % science["truth"] < 0.001
            np.testing.assert_array_equal(keep, injected)
    assert data["recovered"] is (abs(peaks[0]["offset"]) <= 1.0)
    if case == "j1637":
        a, b = peaks
        assert not data["recovered"] and abs(b["offset"]) < 1.0
        assert a["inside"] == b["inside"] and len(a["inside"]) == 15
        assert a["index"] + 1 == b["index"]
        assert a["period"] != b["period"] and a["center"] != b["center"]
    else:
        assert data["recovered"] and len(peaks) == 1


def test_corrupted_reference_state_or_order():
    base = verify.read("j1637")
    changes = (
        ("science", "state", "f" * 64),
        ("science", "recovered", True),
        ("science", "ties", base["science"]["ties"][1:]),
        ("science", "true", 15),
        ("science", "inside", 14),
        ("science", "oversample", 1),
        ("science", "peak", 0.0),
        ("rounds", 0, "warmup", False),
        ("rounds", 1, "visits", 1, "pid", base["rounds"][0]["visits"][0]["pid"]),
        ("rounds", 2, "visits", 0, "route", [0, 1, 0]),
        ("rounds", 3, "visits", 1, "cpu", 0),
        ("rounds", 7, "visits", 3, "outcome", "f" * 64),
        ("rounds", 8, "visits", 2, "wall", -1),
        ("build", "fast_math", True),
    )
    for *keys, name, v in changes:
        record = deepcopy(base)
        target = record
        for k in keys:
            target = target[k]
        target[name] = v
        with pytest.raises(ValueError):
            verify.check_result("j1637", record)


def test_corrupted_nearby_results():
    original = verify.read("j1637")["science"]
    for name in ("peak", "tie", "second mask", "offset"):
        science = deepcopy(original)
        if name == "peak":
            science["peak"] += 0.01
        elif name == "tie":
            science["ties"].pop()
        elif name == "second mask":
            science["ties"][1]["mask"] = "0" * 64
        else:
            science["ties"][1]["steps"] += 0.01
        with pytest.raises(ValueError):
            folds.fold("j1637", science)
