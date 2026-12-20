"""Prove order balance and exercise both policies and both public calls on small grids."""

import csv
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

import numpy as np
import pytest

from docs.benchmarks.eclipse_budget import study, worker
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_selection import signals
from examples import ztf_eclipses as app


def test_balanced_visit_order_and_disjoint_panels():
    assert study.PLAN == study.schedule()
    for row, column in zip(study.PLAN, zip(*study.PLAN, strict=True), strict=True):
        assert Counter(row) == Counter(column) == Counter(study.ARMS)
    assert Counter(e for row in study.PLAN for e in pairwise(row)) == Counter(
        permutations(study.ARMS, 2)
    )
    ids = [study.indices(i) for i in range(8)]
    assert sorted(k for row in ids for k in row) == list(range(64))
    assert [len(set(row) & set(study.PASSES)) for row in ids] == [1] * 7 + [0]
    for bad in (-1, 8, 1.2, True):
        with pytest.raises(ValueError, match="batch number"):
            study.indices(bad)


def test_exact_survey_schedule_even_if_no_fit_is_evaluated(tmp_path, monkeypatch):
    def forbidden(*args):
        raise AssertionError("no grid in planning mode")

    monkeypatch.setattr(app.bls, "prepare", forbidden)
    full = app.run(signals.EPOCHS, tmp_path / "plan.csv", plan=True)
    screened = app.run(signals.EPOCHS, tmp_path / "screen.csv", plan=True, screen=True)
    assert [r["Source"] for r in full] == list(signals.sources())
    assert sum(x["epochs"] for x in full) == 23462
    assert sum(x["periods"] for x in full) == 790775640
    assert sum(x["periods"] for x in screened) == 81684671
    assert [i for i, r in enumerate(screened) if r["status"] == "planned"] == list(study.PASSES)
    assert all(r["periods"] == 0 for r in screened if r["status"] == "skipped")
    assert (
        app.run(signals.EPOCHS, tmp_path / "one.csv", plan=True, sources=[full[0]["Source"]])
        == full[:1]
    )
    with pytest.raises(ValueError, match="missing source"):
        app.read(signals.EPOCHS, ["1"])
    with pytest.raises(ValueError, match="planning pass"):
        app.run(signals.EPOCHS, tmp_path / "plan2.csv", rust=True, plan=True)


def test_input_validation_protects_time_units_and_quality(tmp_path):
    rows = study.fixture()["1000"]
    for field, value in [
        ("hjd", rows[1]["hjd"]),
        ("expid", 1),
        ("hjd", np.inf),
        ("mag", np.nan),
        ("filtercode", "zq"),
        ("magerr", 0),
    ]:
        with pytest.raises(ValueError):
            app.series([dict(rows[0], **{field: value}), *rows[1:]])
    with pytest.raises(ValueError, match="100 ordered"):
        app.series(rows[:99])
    with pytest.raises(ValueError, match="some r"):
        app.series([dict(r, filtercode="zg") for r in rows])
    p = tmp_path / "bad.csv"
    p.write_text("Source,hjd\n1,123\n")
    with pytest.raises(ValueError, match="expected columns"):
        app.read(p)
    p.write_bytes(study.data({"invalid": rows}))
    with pytest.raises(ValueError, match="decimal Gaia"):
        app.read(p)


@pytest.fixture(scope="module")
def measured(tmp_path_factory):
    folder = tmp_path_factory.mktemp("budget")
    curves = study.fixture()
    source = folder / "photometry.csv"
    source.write_bytes(study.data(curves))
    records = {}
    for arm in study.POLICIES:
        screen = arm.endswith("screen")
        target = folder / f"{arm}.csv"
        hooks = worker.Audit()
        rows = app.run(source, target, screen=screen, rust=arm.startswith("rust"), audit=hooks)
        with target.open() as handle:
            saved = list(csv.DictReader(handle))
            assert [v["Source"] for v in saved] == list(curves)
        assert target.read_bytes() == study.table(rows, app.SUMMARY)
        assert hooks.wall > 0 and hooks.cpu > 0 and hooks.prior is None
        out = dict(rows=rows, file=digest(target.read_bytes()), bands=hooks.bands)
        visit = dict(
            kib=1,
            pid=1,
            digest=digest(canonical(out)),
            routes=hooks.routes,
            arm=arm,
            wall=worker.timings(100, 15),
            cpu=worker.timings(85, 8),
        )
        study.verify_visit(visit, arm, out)
        study.check_outcome(out, study.known(0, True, curves), screen)
        records[arm] = out, visit
    assert source.read_bytes() == study.data(curves)
    return records


def test_end_to_end_agreement_and_rejection_retention(measured):
    for mode in ("all", "screen"):
        assert canonical(measured["rust_" + mode][0]) == canonical(measured["stock_" + mode][0])
    screened = measured["stock_screen"][0]
    complete = measured["rust_all"][0]
    assert set(screened["bands"]) == {"1003"}
    assert sum(r["status"] == "skipped" for r in screened["rows"]) == 7
    assert len(complete["bands"]) == len(complete["rows"]) == 8
    assert complete["rows"][3] == screened["rows"][3]
    assert complete["bands"]["1003"] == screened["bands"]["1003"]


def test_never_replace_outputs(tmp_path):
    src = tmp_path / "input.csv"
    src.write_bytes(study.data(study.fixture()))
    out = tmp_path / "output.csv"
    out.write_text("do not replace")
    with pytest.raises(FileExistsError):
        app.run(src, out, plan=True)
    assert out.read_text() == "do not replace"


def test_empty_screen_is_a_timed_file_workflow(tmp_path):
    src = tmp_path / "input.csv"
    curves = study.fixture()
    del curves["1003"]
    src.write_bytes(study.data(curves))
    hooks = worker.Audit()
    rows = app.run(src, tmp_path / "result.csv", screen=True, rust=True, audit=hooks)
    assert len(rows) == 7 and all(r["status"] == "skipped" for r in rows)
    assert hooks.bands == hooks.routes == {}
    assert hooks.cpu == hooks.wall == 0


@pytest.mark.parametrize(
    "target", ["digest", "clock", "scope", "mask", "row", "skip", "file", "index"]
)
def test_tampered_record_is_not_valid(target, measured):
    outcome, visit = deepcopy(measured["rust_all"])
    first = outcome["bands"]["1000"]["short"]
    if target == "digest":
        first["arrays"]["depth"] = "a" * 64
    elif target == "clock":
        visit["wall"]["work"] += 1
    elif target == "scope":
        visit["routes"]["1000"]["short"][3] = False
    elif target == "mask":
        first["mask"] = "c" * 64
    elif target == "row":
        outcome["rows"][1]["days"] *= 2
    elif target == "skip":
        del outcome["bands"]["1000"]
    elif target == "file":
        outcome["file"] = "a" * 64
    elif target == "index":
        first["candidate"]["index"] += 1
    if target in ("row", "mask", "index", "skip"):
        outcome["file"] = digest(study.table(outcome["rows"], app.SUMMARY))
        visit["digest"] = digest(canonical(outcome))
    with pytest.raises(ValueError):
        study.verify_visit(visit, "rust_all", outcome)
        study.check_outcome(outcome, study.known(0, True, study.fixture()), False)
