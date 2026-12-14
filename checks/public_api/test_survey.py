"""Coverage controls independent of any astrophysics outputs."""

from types import SimpleNamespace

import pytest

from .__main__ import Outcomes
from .survey import check_pairs, coverage, ranking, select


def test_recorded_survey():
    result = coverage()
    assert len(result["projects"]) == 10
    assert result["source_names"] == 260
    assert len(set(result["names"])) == result["tested_names"] == 128
    assert (result["tested_sites"], result["source_sites"]) == (2659, 2848)
    assert result["heldout_sites"] == 2003
    assert round(100 * result["heldout_mean_fraction"], 1) == 61.7
    assert all(row["tested_sites"] * 10 >= 9 * row["sites"] for row in result["projects"].values())


def test_reference_and_candidate_both_resolve_every_survey_name():
    from docs.benchmarks.development229.survey import identify

    issues = {}
    for row in ranking():
        relation, problem = identify(row)
        if relation not in ("shared", "distinct"):
            issues[row["target"]] = (relation, problem)
    assert not issues


def test_frequency_sample_and_remaining_names_partition_the_survey():
    from .test_remaining import REMAINING

    original = set(coverage()["names"])
    extra = ["astropy." + key for key in REMAINING]
    assert len(extra) == len(set(extra)) == 132
    assert not original.intersection(extra)
    assert original.union(extra) == {row["target"] for row in ranking()}


def test_complete_ties_and_unseen_names():
    counts = {"first": {"a": 8}, "second": {"a": 1}, "third": {"a": 1}, "novel": {"a": 0}}
    assert select(counts, {"a"}) == {"first", "second", "third"}


@pytest.mark.parametrize("wrong", ["duplicate", "missing", "wrong_backend", "wrong_target"])
def test_pairs_cannot_be_substituted(wrong):
    valid = [("key", "auto"), ("key", "astropy")]
    check_pairs(["key"], valid)
    pairs = {
        "duplicate": valid + valid[:1],
        "missing": valid[:1],
        "wrong_backend": valid[:1] * 2,
        "wrong_target": [("other", "auto"), valid[1]],
    }
    with pytest.raises(ValueError):
        check_pairs(["key"], pairs[wrong])


@pytest.mark.parametrize("phase", ["setup", "call", "teardown", "xfail"])
def test_partial_results_cannot_pass(phase):
    outcomes = Outcomes()
    outcomes.cases = {"a": ("k", "auto"), "b": ("k", "astropy")}
    outcomes.events = {pair: [] for pair in outcomes.cases.values()}
    for nodeid in outcomes.cases:
        outcomes.pytest_runtest_logreport(SimpleNamespace(nodeid=nodeid, passed=True, when="call"))
    outcomes.verify(["k"])
    record = SimpleNamespace(nodeid="a", passed=False, when=phase)
    if phase == "xfail":
        record.passed, record.wasxfail, record.when = True, "expected", "call"
    outcomes.pytest_runtest_logreport(record)
    with pytest.raises(ValueError, match="Incomplete"):
        outcomes.verify(["k"])


def test_missing_observations_and_forced_reference_dispatch():
    outcomes = Outcomes()
    outcomes.cases = {"a": ("k", "auto"), "b": ("k", "astropy")}
    outcomes.passed = list(outcomes.cases.values())
    rust = [["op", "rust", "probe", 1]]
    outcomes.events["k", "auto"] = rust
    with pytest.raises(ValueError, match="Missing"):
        outcomes.observations(["k"])
    outcomes.events["k", "astropy"] = rust
    with pytest.raises(ValueError, match="Rust dispatch"):
        outcomes.observations(["k"])
    outcomes.events["k", "astropy"] = []
    assert outcomes.observations(["k"]) == {"k": {"auto": rust, "astropy": []}}
