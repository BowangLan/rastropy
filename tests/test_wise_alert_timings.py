"""Bind paired time and memory to unchanged decisions, dispatch, and the local WISE archive."""

import csv
import json
from statistics import median

import pytest

from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_alerts import records, search, study, timing, verify

SOURCE = verify.EVIDENCE / "journal.jsonl"


def test_public_benchmark_agrees_with_local_archive_and_online_record():
    doc = verify.publication()
    assert doc["run"] == 50784935351 and doc["job"] == 156720537652
    assert doc["files"]["stock.json.xz"] == doc["files"]["rust.json.xz"] == records.ARCHIVE
    assert digest(SOURCE.read_bytes()) == doc["journal"]
    head, expected, visits, rounds = verify.journal(SOURCE.read_bytes(), practice=False)
    assert head["host"]["revision"] == doc["revision"]
    verify.sources(head, False)
    assert expected["raw"] == records.RAW and expected["archive"] == records.ARCHIVE
    assert expected["result"] == json.loads((search.HERE / "summary.json").read_bytes())["result"]
    with (search.HERE / "visits.csv").open() as f:
        table = list(csv.DictReader(f))
    assert table == [{k: str(v) for k, v in row.items()} for row in visits]
    assert [v["round"] for v in visits] == [r for r in range(9) for _ in range(4)]
    assert len({v["pid"] for v in visits}) == 36 and len(rounds) == 8
    for r in rounds:
        assert set(r) == set(study.prior.ARMS)


def test_forged_pin_and_missing_records(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="journal digest"):
        verify.read(revision="0" * 40, checksum="0" * 64)
    forged = verify.publication()
    forged["files"]["stock.json.xz"] = "0" * 64
    (tmp_path / "record.json").write_bytes(canonical(forged))
    monkeypatch.setattr(search, "HERE", tmp_path)
    with pytest.raises(ValueError, match="publication record"):
        verify.publication()
    with pytest.raises(ValueError, match="complete journal"):
        verify.journal(SOURCE.read_bytes().rsplit(b"\n", 2)[0], practice=False)


@pytest.mark.parametrize(
    "damage",
    [
        "serial",
        "clock",
        "counts",
        "stock hash",
        "input",
        "process",
        "fallback",
        "mode",
        "revision",
        "control",
        "warning",
        "nonpositive",
        "wheel",
        "affinity",
        "tail",
        "overlap",
    ],
)
def test_structural_validation_after_recomputing_the_seal(damage):
    raw = SOURCE.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines()]
    launch, outcome = rows[13:15]
    v = outcome["record"]
    if damage == "serial":
        launch["index"] += 1
    elif damage == "clock":
        v["timings"]["finish_wall"] += 1
    elif damage == "counts":
        v["result"]["fits"] += 1
    elif damage == "stock hash":
        rows[2]["record"]["raw"] = "0" * 64
    elif damage == "input":
        v["input"] = "other"
    elif damage == "process":
        v["pid"] = rows[2]["record"]["pid"]
    elif damage == "fallback":
        rows[4]["record"]["dispatch"][0][1] = "astropy"
    elif damage == "mode":
        rows[0]["practice"] = True
    elif damage == "revision":
        v["host"]["revision"] = "0" * 40
    elif damage == "control":
        launch["arm"] = "repeat" if launch["arm"] != "repeat" else "control"
    elif damage == "warning":
        v["warnings"].append("warning")
    elif damage == "nonpositive":
        v["kib"] = 0
    elif damage == "wheel":
        rows[0]["package"]["wheel"] = "0" * 64
    elif damage == "affinity":
        rows[0]["runtime"]["cpus"] = [0, 1]
    elif damage == "tail":
        rows[-1]["finished"] = rows[0]["started"]
    elif damage == "overlap":
        launch["start"] = rows[1]["start"]
    prefix = b"".join(canonical(r) + b"\n" for r in rows[:-1])
    rows[-1]["prefix"] = digest(prefix)
    forged = prefix + canonical(rows[-1]) + b"\n"
    assert forged != raw
    with pytest.raises(ValueError):
        verify.journal(forged, practice=False)


@pytest.mark.parametrize("clock", ["cpu", "wall"])
def test_stages_and_estimates_use_eight_scored_rounds_without_warmup(clock):
    data = json.loads((search.HERE / "costs.json").read_bytes())
    _, _, visits, rounds = verify.journal(SOURCE.read_bytes(), practice=False)
    assert data["shares"] == timing.stages(visits)
    for arm in ("stock", "rust"):
        for stage in ("prepare", "fit", "finish"):
            share = sum(r[arm][stage + "_" + clock] for r in rounds) / sum(
                r[arm][clock] for r in rounds
            )
            assert data["shares"][clock][arm][stage] == share
    for metric in (clock, "fit_" + clock):
        stat = data["costs"][metric]
        assert stat["decision"] == "Faster" and stat["hundred"] == metric.startswith("fit")
        assert stat["ratio"][0] == pytest.approx(
            median(r["stock"][metric] / r["rust"][metric] for r in rounds)
        )
        assert stat["saving"][0] == pytest.approx(
            median((r["stock"][metric] - r["rust"][metric]) / 1e9 for r in rounds)
        )
        for arm in study.prior.ARMS:
            assert stat["median"][arm] == median(r[arm][metric] for r in rounds) / 1e9
            assert data["costs"]["mib"][arm] == median(r[arm]["kib"] for r in rounds) / 1024
    for w in visits:
        if w["round"] == 0:
            w["fit_" + clock] += 1
    assert data["shares"] == timing.stages(visits)
    with pytest.raises(ValueError, match="primary rounds"):
        timing.stages([w for w in visits if w["round"] != 1])
    with pytest.raises(ValueError, match="complete stages"):
        timing.stages([dict(w, **{"fit_" + clock: w["fit_" + clock] + 1}) for w in visits])
