"""Audit the four-way benchmark and the compressed paired-round distribution."""

import itertools
from collections import Counter

import numpy as np
import pytest

from benchmarks import index_order as run


def fixture():
    h = "a" * 64
    log = []
    code = run.code()
    for job in run.schedule(["visits"], ["medium"]):
        case, tier, turn, role = job
        n, m, rows, matches = run.sizes(case, tier)
        assert n == 8192
        build = dict(A=2000, B=2000, L=2000, C=5)[role]
        lookup = dict(A=4000, B=4000, L=10, C=10)[role]
        log.append(
            dict(
                job=job,
                code=code,
                input=[run.base.FILES[558][1]],
                runtime=["3.12", "2.5", "7.2", "23", "x86_64", 1],
                native=h if role in "LC" else None,
                package=[h] * 5 if role in "LC" else None,
                rows=rows,
                requests=m,
                matches=matches,
                routes=run.routes(case, turn, role),
                cpu_ns=19,
                peak_kib=2100,
                output=dict(request=h, labels=h, state=h, ordered=h),
                ns=dict(
                    read=3,
                    build=build,
                    lookup=lookup,
                    gather=1,
                    selection=lookup + 1,
                    file_to_selected=lookup + 4 + build,
                    order=3,
                    materialize=2,
                    file_to_ordered=lookup + 10 + build,
                ),
            )
        )
    return log


def test_balanced_order_carryover_and_schedule():
    roles = run.ROLES
    for order in run.ROUNDS:
        assert sorted(order) == sorted(roles)
    for column in zip(*run.ROUNDS, strict=True):
        assert Counter(column) == Counter({r: 2 for r in roles})
    pairs = Counter(pair for order in run.ROUNDS for pair in itertools.pairwise(order))
    assert pairs == Counter({p: 2 for p in itertools.permutations(roles, 2)})
    assert len(list(run.schedule(run.CASES, run.TIERS))) == 210


@pytest.mark.parametrize("n", [2, 3, 4, 5, 6])
def test_weighted_interval_is_equal_to_full_enumeration(n):
    data = np.random.default_rng(7).integers(1, 100, size=(2, n))

    def ratios(index):
        med = np.median(data[:, index], axis=2)
        return med[0] / med[1]

    groups, weights = run.bootstrap_plan(n)
    all_rows = np.array(list(itertools.product(range(n), repeat=n)))
    np.testing.assert_allclose(
        run.interval(ratios(groups), weights),
        np.quantile(ratios(all_rows), [0.025, 0.975]),
        rtol=1e-15,
    )


def test_incremental_gain_is_separate_from_stock_and_gates():
    log = fixture()

    def primary():
        summary = run.summarize(log, ["visits"], ["medium"])
        return next(row for row in summary if row["stage"] == run.PRIMARY)

    r = primary()
    assert r["ratio"] == 6010 / 25 and r["incremental"] == 2020 / 25 and r["qualifies"]
    log[2]["ns"]["file_to_ordered"] = 100_000_000
    assert primary() == r
    for x in [x for x in log if x["job"][-1] == "B"][:3]:
        x["ns"]["file_to_ordered"] *= 2
    assert not primary()["qualifies"]


@pytest.mark.parametrize(
    "field",
    [
        "size",
        "runtime",
        "runner",
        "role",
        "missing",
        "stock",
        "binary",
        "candidate",
        "predecessor",
        "timed",
        "digest",
        "ordered",
        "input",
        "cpu",
        "rss",
        "gather",
        "load",
        "total",
    ],
)
def test_modified_worker_is_rejected(field):
    log = fixture()
    match field:
        case "size":
            log[1]["matches"] -= 1
        case "runtime":
            log[9]["runtime"][1] = "changed"
        case "runner":
            log[0]["code"] = "b" * 64
        case "role":
            log[10]["job"][-1] = "X"
        case "missing":
            log.pop()
        case "stock":
            log[0]["package"] = log[1]["package"]
        case "binary":
            log[2]["native"] = "0" * 64
        case "candidate":
            log[2]["routes"] = log[1]["routes"]
        case "predecessor":
            log[1]["routes"] = log[2]["routes"]
        case "timed":
            log[-1]["routes"] = log[1]["routes"]
        case "digest":
            log[2]["output"]["labels"] = "c" * 64
        case "ordered":
            log[1]["output"]["ordered"] = "d" * 64
        case "input":
            log[1]["input"][0] = "e" * 64
        case "cpu":
            log[4]["cpu_ns"] = True
        case "rss":
            log[17]["peak_kib"] = -3
        case "gather":
            log[22]["ns"]["gather"] += 1
        case "load":
            log[2]["ns"]["read"] += 1
        case "total":
            log[2]["ns"]["materialize"] += 3
    with pytest.raises(ValueError):
        run.check(log, ["visits"], ["medium"])


def test_relabel_extension_requires_original_digest_and_one_accepted_gather():
    from benchmarks import index_materialize as ext

    refs = ext.controls(fixture(), ["visits"], ["medium"])
    assert len(refs) == 1
    ref = refs["visits", "medium"]
    records = []
    for job in ext.schedule(refs):
        role = job[-1]
        before = 100
        materialize = 10 if role == "R" else 100
        scope = None
        if role == "R":
            scope = dict(
                installed=True,
                restored=True,
                active=False,
                fallbacks={},
                issues=[],
                counts={
                    "native_attempts": 1,
                    "accepted": 1,
                    "rows": 77036,
                    "gather_rows": 77036,
                    "column_gathers": 1,
                },
            )
        records.append(
            dict(
                job=job,
                code=ext.code(),
                extra=["1" * 64] * len(ext.EXTRA),
                native=ref["native"],
                package=ref["package"],
                runtime=ref["runtime"],
                output=ref["output"].copy(),
                input=ref["input"],
                routes=run.routes("visits", job[2], "C"),
                scope=scope,
                peak_kib=2000,
                ns=dict(
                    before_gather=before,
                    materialize=materialize,
                    file_to_ordered=before + materialize + 1,
                ),
            )
        )
    assert len(records) == 14
    summary = ext.summarize(records, refs)
    assert summary[1]["ratio"] == 10 and summary[2]["ratio"] == 201 / 111
    for name, bad in [
        ("accepted", 0),
        ("rows", 77035),
        ("column_gathers", 0),
    ]:
        saved = records[1]["scope"]["counts"][name]
        records[1]["scope"]["counts"][name] = bad
        with pytest.raises(ValueError, match="relabel admission"):
            ext.check(records, refs)
        records[1]["scope"]["counts"][name] = saved
    records[-1]["output"]["ordered"] = "2" * 64
    with pytest.raises(ValueError, match="main study mismatch"):
        ext.check(records, refs)
