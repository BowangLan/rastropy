"""Balanced comparisons and failure cases for the history benchmark."""

from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

import numpy as np
import pytest

from docs.benchmarks.infrared_alerts import search
from docs.benchmarks.wise_history import audit, study
from examples import wise_history as app


def test_visit_denominators():
    v = search.visits()
    index = list(audit.indices(v))
    assert len(index) == study.UPDATES == 8989
    count = Counter(i for i, _, _ in index)
    for section, total, n in [(0, 5583, 546), (582, 3406, 254)]:
        sizes = np.diff(v.offsets[section : section + 583])
        assert sum(count[i] for i in range(section, section + 582)) == total
        assert [count[i] for i in range(section, section + 582)] == np.maximum(
            sizes - 2, 0
        ).tolist()
        assert sum(k >= 3 for k in sizes) == n


def test_plan_balances_arm_position_and_predecessor():
    plans = study.schedule(False)
    assert plans[:4] == study.schedule(True) == [[-1, a] for a in study.CHECKS]
    assert plans[4:10] == [[0, a] for a in study.ARMS]
    assert len(plans) == 82
    for k in [1, 7]:
        rows = [[a for mark, a in plans if mark == n] for n in range(k, k + 6)]
        assert all(Counter(row) == Counter(study.ARMS) for row in rows)
        assert all(Counter(col) == Counter(study.ARMS) for col in zip(*rows, strict=True))
        assert Counter(x for row in rows for x in pairwise(row)) == Counter(
            permutations(study.ARMS, 2)
        )


def test_layout_and_reconstructed_arrivals(tmp_path):
    v = search.visits(True)
    histories = app.fit(v)
    pairs = [[x.tolist(), y.tolist()] for *_, (x, y) in histories]
    copy = audit.encoded(v, pairs)
    bases, updates = app.compare(v, histories)
    path = tmp_path / "visits.csv"
    app.save(path, updates)
    expected = audit.fingerprint(v, histories, bases, updates, path, detailed=True)
    assert expected == audit.fingerprint(v, copy, bases, updates, path)
    assert len(updates) == 128
    with pytest.raises(ValueError):
        audit.encoded(v, pairs[:-1])
    with pytest.raises(ValueError, match="history order"):
        audit.fingerprint(v, copy[::-1], bases, updates, path)
    with pytest.raises(ValueError, match="decision order"):
        audit.fingerprint(v, copy, bases, updates[::-1], path)
    bad = deepcopy(updates)
    bad[0] = bad[0]._replace(w2=not bad[0].w2)
    with pytest.raises(ValueError, match="five-sigma"):
        audit.fingerprint(v, copy, bases, bad, path, detailed=True)


def test_check_exact_prefix_and_prior_even_when_same_edges():
    v = search.visits(True)
    calls = []

    def spy(t, y, s, **kw):
        calls.append([audit.check.arrays(t, y, s), kw])
        return t[[0, -1]]

    h = app.fit(v, spy)
    assert study.HEX.fullmatch(audit.same_calls(v, h, calls))
    for name in ("ncp_prior", "fitness"):
        wrong = deepcopy(calls)
        wrong[-1][1][name] = 0
        with pytest.raises(ValueError, match="prefix calls"):
            audit.same_calls(v, h, wrong)
    calls[-1][0] = calls[0][0]
    with pytest.raises(ValueError, match="prefix calls"):
        audit.same_calls(v, h, calls)


def fake():
    head = dict(
        host={},
        runtime={},
        input="v",
        package={"example": True},
        practice=False,
        plan=study.schedule(False),
    )
    n = study.UPDATES
    result = dict(
        updates=n,
        sources=3,
        alerts=4,
        boundaries=4 * n + 1,
        edges="0" * 64,
        bases="1" * 64,
        events="2" * 64,
        csv="3" * 64,
    )
    record = dict(
        host={},
        runtime={},
        input="v",
        package=None,
        arm="astropy",
        round=-1,
        pid=1,
        result=result,
        warnings=[],
        prefixes="e" * 64,
        dispatch=[],
        archive="a" * 64,
    )
    ref = {}
    study.validate(head, record, 0, set(), ref)
    other = dict(
        deepcopy(record),
        pid=2,
        arm="direct",
        archive=None,
        package=head["package"],
        dispatch=[["stats.bayesian_blocks", "rust", "measures", 2 * n]],
    )
    return head, other, ref


@pytest.mark.parametrize(
    "name", ["edges", "bases", "csv", "events", "alerts", "updates", "boundaries", "sources"]
)
def test_wrong_output_does_not_count(name):
    h, r, ref = fake()
    study.validate(h, r, 1, {1}, ref)
    v = r["result"][name]
    r["result"][name] = v + 1 if isinstance(v, int) else "f" * 64
    with pytest.raises(ValueError):
        study.validate(h, r, 1, {1}, ref)


@pytest.mark.parametrize(
    "name", ["archive", "dispatch", "prefixes", "warnings", "input", "pid", "package", "round"]
)
def test_wrong_worker_or_missing_path(name):
    h, r, ref = fake()
    r[name] = dict(
        archive="1" * 64,
        dispatch=[],
        prefixes="b" * 64,
        warnings=["test"],
        input="x",
        pid=1,
        package=None,
        round=1,
    )[name]
    with pytest.raises(ValueError):
        study.validate(h, r, 1, {1}, ref)


def test_all_timed_stages_and_fresh_control_are_required():
    h, r, ref = fake()
    for remove in ("archive", "dispatch", "prefixes"):
        del r[remove]
    i = next(i for i, x in enumerate(h["plan"]) if x == [1, "direct_repeat"])
    r.update(
        round=1,
        arm="direct_repeat",
        kib=60,
        timings=dict(
            cpu=6,
            wall=7,
            fit_cpu=1,
            fit_wall=2,
            write_cpu=2,
            write_wall=2,
            review_cpu=3,
            review_wall=3,
        ),
    )
    seen = {1}
    study.validate(h, r, i, seen, ref)
    with pytest.raises(ValueError, match="process"):
        study.validate(h, r, i, seen, ref)
    r["timings"]["wall"] = 8
    with pytest.raises(ValueError, match="stage sum"):
        study.validate(h, r, i, {1}, ref)
    r["timings"]["wall"] = 7
    r["timings"]["fit_cpu"] = True
    with pytest.raises(ValueError, match="positive times"):
        study.validate(h, r, i, {1}, ref)
