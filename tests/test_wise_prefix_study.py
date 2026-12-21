"""Validate the independent solver and review choices before any result is scored."""

from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

import pytest

from docs.benchmarks.wise_prefixes import study


def test_two_complete_cycles_and_separate_repeat_processes():
    plan = study.schedule(False)
    assert plan[:4] == study.schedule(True) == [[-1, a] for a in study.PRIMARY]
    assert plan[4:12] == [[0, a] for a in study.ARMS]
    assert len(plan) == 140
    assert {study.strategy(a) for a in study.ARMS} == {
        (solver + extra, review)
        for solver in ("astropy", "direct")
        for review in ("individual", "batch")
        for extra in ("", "_repeat")
    }
    for first in (1, 9):
        group = [[arm for i, arm in plan if i == r] for r in range(first, first + 8)]
        for lineup in (*group, *zip(*group, strict=True)):
            assert Counter(lineup) == Counter(study.ARMS)
        assert Counter(p for r in group for p in pairwise(r)) == Counter(
            permutations(study.ARMS, 2)
        )


@pytest.fixture
def setup():
    head, item = study.previous()
    head.update(plan=study.schedule(False), sources=study.sources())
    item.update(review="individual", solver="astropy")
    answer = study.check_head(head)
    return head, item, answer


@pytest.mark.parametrize(
    "section,key",
    [
        ("host", "cpus"),
        ("host", "schedule"),
        ("runtime", "files"),
        ("package", "native"),
        ("package", "wheel"),
        ("package", "installed"),
        ("root", "input"),
        ("sources", study.JOURNAL),
        ("root", "practice"),
        ("root", "plan"),
    ],
)
def test_the_clock_cannot_hide_input_or_package_changes(setup, section, key):
    head, _, _ = setup
    target = head if section == "root" else head[section]
    target[key] = [1, 2] if key == "cpus" else "0" * 64
    with pytest.raises(ValueError):
        study.check_head(head)


@pytest.mark.parametrize(
    "where",
    [
        "solver",
        "review",
        "round",
        "pid",
        "arm",
        "input",
        "warnings",
        "dispatch",
        "prefixes",
        "archive",
        "csv",
        "edges",
        "bases",
        "events",
        "updates",
        "alerts",
        "sources",
        "boundaries",
    ],
)
def test_reject_changed_reference_before_timing(setup, where):
    head, item, recorded = setup
    study.validate(head, item, 0, set(), {}, recorded)
    if where in item["result"]:
        value = item["result"][where]
        item["result"][where] = value + 1 if type(value) is int else "0" * 64
    elif where in ("pid", "round"):
        item[where] = 0
    elif where in ("warnings", "dispatch"):
        item[where] = [1]
    else:
        item[where] = "0" * 64
    with pytest.raises(ValueError):
        study.validate(head, item, 0, set(), {}, recorded)


def test_all_assignments_and_native_trace(setup):
    head, first, recorded = setup
    seen, reference = set(), {}
    for i, (mark, arm) in enumerate(head["plan"]):
        item = deepcopy(first)
        solver, review = study.strategy(arm)
        rust = solver.startswith("direct")
        item.update(
            round=mark,
            arm=arm,
            review=review,
            solver=solver,
            pid=i + 1,
            package=head["package"] if rust else None,
        )
        if mark < 0:
            if i:
                item.update(archive=None)
            if rust:
                item.update(dispatch=[["stats.bayesian_blocks", "rust", "measures", 17978]])
                with pytest.raises(ValueError, match="all routes"):
                    study.validate(head, dict(item, dispatch=[]), i, set(seen), reference, recorded)
        else:
            for field in ("archive", "dispatch", "prefixes"):
                item.pop(field)
            times = {s + "_" + c: 1 for s in ("fit", "review", "write") for c in ("cpu", "wall")}
            item.update(timings=dict(times, cpu=3, wall=3), kib=1)
            with pytest.raises(ValueError, match="stage sum"):
                study.validate(
                    head,
                    dict(item, timings=dict(item["timings"], cpu=2)),
                    i,
                    set(seen),
                    reference,
                    recorded,
                )
        study.validate(head, item, i, seen, reference, recorded)
        with pytest.raises(ValueError, match="new process"):
            study.validate(head, item, i, seen, reference, recorded)
    assert len(seen) == 140


@pytest.mark.parametrize("lanes", [1, 4, 8])
def test_only_the_cpu_dependent_width_may_change_between_hosts(setup, lanes):
    head, first, recorded = setup
    build = head["package"]["build"]
    build["jackknife_variance_lanes"] = lanes
    assert study.check_head(head) == recorded
    seen, reference = set(), {}
    study.validate(head, first, 0, seen, reference, recorded)
    wrong = deepcopy(head["package"])
    wrong["build"]["jackknife_variance_lanes"] = 4 if lanes != 4 else 8
    altered = dict(
        first,
        arm="direct",
        solver="direct",
        pid=first["pid"] + 1,
        package=wrong,
        dispatch=[["stats.bayesian_blocks", "rust", "measures", 17978]],
        archive=None,
    )
    with pytest.raises(ValueError, match="installed solver"):
        study.validate(head, altered, 1, seen, reference, recorded)
    for key in build.keys() - {"jackknife_variance_lanes"}:
        altered = deepcopy(head)
        altered["package"]["build"][key] = None
        with pytest.raises(ValueError, match="same public wheel"):
            study.check_head(altered)


@pytest.mark.parametrize("lanes", [True, None, 0, 3, 8.0, 16, "4"])
def test_reject_invalid_width(setup, lanes):
    head = setup[0]
    head["package"]["build"]["jackknife_variance_lanes"] = lanes
    with pytest.raises(ValueError, match="runtime variance width"):
        study.check_head(head)
