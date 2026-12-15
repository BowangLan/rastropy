"""Verify the recorded Astroplan control experiment without network access."""

import json
import runpy
from collections import Counter
from itertools import pairwise, permutations
from statistics import median

import pytest

from benchmarks import schedule_grids as grid

AUDIT = runpy.run_path(str(grid.STUDY / "report.py"))


@pytest.fixture
def archive():
    return json.loads((grid.STUDY / "measurements.json").read_bytes())


@pytest.mark.parametrize("case", grid.CASES)
def test_order_and_control_balance(case):
    names = grid.arms(case)
    jobs = grid.schedule(case)
    n = len(names)
    assert jobs[:n] == [(0, name) for name in names]
    if case == "original":
        assert len(jobs) == n
        return
    assert len(jobs) == n * (1 + 2 * n)
    rounds = [[arm for rnd, arm in jobs if rnd == r] for r in range(1, 2 * n + 1)]
    for row in rounds:
        assert Counter(row) == Counter(names)
    for col in zip(*rounds, strict=True):
        assert Counter(col) == Counter(names * 2)
    edges = [edge for row in rounds for edge in pairwise(row)]
    assert Counter(edges) == Counter(list(permutations(names, 2)) * 2)


def test_audit_all_records(archive):
    records = AUDIT["audit"](archive)
    assert sum(map(len, records.values())) == 205
    assert sum(r["job"][1] == 0 for rows in records.values() for r in rows) == 23
    assert all(r["output"]["failure"][:2] == [322, "NameError"] for r in records["original"])
    assert all(
        r["output"]["steps"] == 84 and not r["output"]["failure"] for r in records["adapted"]
    )
    data = AUDIT["summarize"](records)
    assert "rows" not in data["original"]
    for case in ("adapted", *grid.SIZES):
        times = {
            name: [r["elapsed_ns"] for r in records[case] if r["job"][1] and r["job"][2] == name]
            for name in grid.arms(case)
        }
        for arm in data[case]["rows"]:
            assert arm["samples"] == times[arm["arm"]]
            assert arm["ratio"][0] == median(times["stock"]) / median(arm["samples"])
        assert data[case]["previous"][0] == median(times["previous"]) / median(times["scope"])
        for name in ("epv00", "pnm06a"):
            trace = data[case]["trace"]
            assert trace["scope"][name]["evaluated"] < trace["previous"][name]["evaluated"]
    assert (grid.STUDY / "REPORT.md").read_text() == AUDIT["markdown"](data, archive["revision"])
    page = (grid.STUDY / "results.html").read_text().split('id="data">')[1].split("</script>", 1)[0]
    assert json.loads(page) == data


@pytest.mark.parametrize(
    "path,value",
    [
        (("revision",), "b" * 40),
        (("environment", "runtime", -1), [8]),
        (("environment", "source"), "a" * 64),
        (("environment", "lock"), "a" * 64),
        (("cases", "original", "output", "failure", 0), 321),
        (("cases", "adapted", "output", "steps"), 83),
        (("cases", "adapted", "output", "constraints", 0), 1807),
        (("cases", "adapted", "output", "schedules", 0, -1), "0" * 64),
        (("cases", "adapted", "figures", 0, 1), "0" * 64),
        (("cases", "adapted", "samples", 0, "plots", 0), 9999),
        (("cases", "adapted", "samples", 3, "trace", "epv00", "evaluated"), 1),
        (("cases", "medium", "samples", 2, "native"), "d" * 64),
        (("cases", "medium", "output", "center", 3), [32]),
        (("cases", "large", "output", "azimuth", -1), "f" * 64),
        (("cases", "super", "output", "usable", -1), "e" * 64),
        (("cases", "super", "samples", -1, "elapsed_ns"), 1),
        (("cases", "super", "samples", 4, "peak_kib"), 77),
        (("cases", "super", "samples", 0, "sha256"), "0" * 64),
    ],
)
def test_archive_drift(archive, path, value):
    obj = archive
    for key in path[:-1]:
        obj = obj[key]
    assert obj[path[-1]] != value
    obj[path[-1]] = value
    with pytest.raises(ValueError):
        AUDIT["audit"](archive)


def test_raw_trial_and_incomplete_recovery(tmp_path, archive):
    checked = AUDIT["audit"](archive)
    case = "adapted"
    folder = tmp_path / case
    folder.mkdir()
    for i, row in enumerate(checked[case], 1):
        _, rnd, arm = row["job"]
        path = folder / f"{i:03d}-{rnd:02d}-{arm}.json"
        path.write_text(json.dumps(dict(worker=row, revision="c" * 40, sha256=grid.signature(row))))
    data = AUDIT["collect"](tmp_path)
    assert AUDIT["audit"](data, archive=False) == {case: checked[case]}
    with pytest.raises(ValueError, match="published series"):
        AUDIT["audit"](data)
    pending = path.with_suffix(".pending")
    pending.touch()
    with pytest.raises(ValueError, match="pending worker"):
        AUDIT["collect"](tmp_path)
    pending.unlink()
    path.unlink()
    with pytest.raises(ValueError, match="missing or extra"):
        AUDIT["collect"](tmp_path)


def test_predeclared_intervals():
    verdict = AUDIT["verdict"]
    assert verdict([101, 100, 105], [1, 0.95, 1.05]) == "clears 100×"
    assert verdict([101, 99, 105], [1, 0.95, 1.05]) == "faster"
    assert verdict([101, 100, 105], [1, 0.95, 1.051]) == "inconclusive"
    assert verdict([1.06, 1.01, 1.19], [1.04, 1, 1.05]) == "no gain established"
    assert verdict([1.05, 1.01, 1.16], [1, 0.95, 1.05]) == "no gain established"
    assert verdict([1.15, 1, 1.2], [1, 0.95, 1.05]) == "no gain established"
    # The common multiplier is exact in every resampled paired round.
    values = [100, 30, 50, 200, 80, 600, 20, 10]
    assert AUDIT["compare"]([4 * x for x in values], values) == [4, 4, 4]


def test_actual_astroplan_tracks(monkeypatch, tmp_path):
    from contextlib import nullcontext

    import numpy as np
    from astropy.utils import iers

    pytest.importorskip("astroplan")
    import rastropy

    def positions(path, n, seed):
        return np.linspace(0, 360, n, endpoint=False), np.linspace(-85, 85, n)

    monkeypatch.setattr(grid, "_positions", positions)
    path = tmp_path / "fixture"
    with iers.conf.set_temp("auto_download", False):
        iers.IERS_Auto.open()
        _, reference = grid.catalog(path, 64, nullcontext, False)
        _, batched = grid.catalog(path, 64, nullcontext, True)
        counts = {}
        with rastropy.capture_dispatch() as calls, grid.trace_evaluations(counts):
            _, accelerated = grid.catalog(path, 64, rastropy.accelerate_observing, False)
    assert reference == accelerated == batched
    assert 0 < reference["accepted"] < 64
    assert reference["warnings"] == []
    for name in ["epv00", "pnm06a"]:
        assert calls["observing." + name, "rust", "reuse"] > 0
        assert counts[name]["requested"] == 2 * (4320 + 3 * 32)
        assert counts[name]["evaluated"] <= 4320 + 2 * (3 * 32) + 1
