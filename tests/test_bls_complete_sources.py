"""Only an allocation without measurements can enter the six-source follow-up."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from docs.benchmarks.bls_complete import reference, study, verify
from docs.benchmarks.eclipse_grid.study import canonical, digest


def test_original_runner_cannot_supply_a_timing_or_be_substituted():
    files = verify.folder(study.HERE / "evidence/host4")
    raw = files["hardware.json"]
    assert digest(raw) == "0b6e414d1a47660d8df9e23ba2119e80c996ee5076d551f988f672f1cd9fa39c"
    result = verify.inspect(files, 4)
    assert not result["hardware"]["eligible"] and "visits" not in result
    with pytest.raises(ValueError, match="no measurements"):
        verify.inspect(dict(files, **{"journal.jsonl": b""}), 4)
    with pytest.raises(ValueError, match="measurement job"):
        verify.hardware(canonical(dict(json.loads(raw), attempt="2")) + b"\n")


def test_followup_is_manual_and_only_measures_the_unstarted_systems():
    workflow = Path(".github/workflows/bls-six-systems.yml").read_text()
    assert "workflow_dispatch:" in workflow and "push:" not in workflow
    assert f"ref: {verify.REVISION}" in workflow
    assert workflow.count("measure.sh") == 1 and 'measure.sh "$RUNNER_TEMP/wide" 4' in workflow
    plan = study.schedule(4, False)
    assert len(plan) == 96 and {r[0] for r in plan} == {4, 9, 14, 19, 24, 29}
    total = 0
    for i in range(4, 33, 5):
        data = study.population.read(i, False)
        specs = [study.dimensions(data, k) for k in study.SETTINGS]
        assert all(rec == specs[0] for rec in specs)
        total += sum(n for n, _ in specs[0].values())
    assert total == 78655503


def test_annotations_preserve_earlier_measurement_and_every_tie():
    doc = reference.likelihood.read(0)["science"]
    prior = deepcopy(doc)
    series, info = study.population.prepare(0, False)
    measured = reference.reconcile(doc, series, info, "likelihood")
    assert doc == prior
    study.check_science(measured, 0, "likelihood", False)
    for k, b in measured["bands"].items():
        original = doc["bands"][k]
        assert b["sha256"] == original["sha256"]
        assert b["candidate"] == original["candidate"]
        assert b["ties"] == [
            {k: v for k, v in tie.items() if k != "steps"} for tie in original["ties"]
        ]
    doc["bands"]["long"]["ties"][0]["mask"] = "1" * 64
    with pytest.raises(ValueError, match="mask"):
        reference.reconcile(doc, series, info, "likelihood")
