"""Require whole matched rounds, rule out denominator tricks and check clock gates exactly."""

import csv
import io
from copy import deepcopy

import pytest

from docs.benchmarks.long_curve import analysis as a
from docs.benchmarks.long_curve import run, verify


def test_exact_five_percent_rule_even_when_binary64_rounds():
    assert a.samples([20, 20, 21])["stable"]
    assert not a.samples([20 * 10**15, 20 * 10**15, 21 * 10**15 + 1])["stable"]
    assert a.relative([105] * 3, [100] * 3)["status"] == "Inconclusive"
    assert a.relative([106] * 3, [100] * 3)["status"] == "Faster"
    assert a.relative([105 * 10**15 + 1] * 3, [100 * 10**15] * 3)["status"] == "Faster"
    assert a.relative([10000, 10100, 10200], [100] * 3)["hundred"]
    assert not a.relative([9999, 10100, 10200], [100] * 3)["hundred"]


@pytest.mark.parametrize("bad", [[0, 0, 0], [1, -1, 1], [True, True, True], [1.5, 2, 3], []])
def test_requires_positive_integer_costs(bad):
    with pytest.raises(ValueError, match="positive times"):
        a.samples(bad)


@pytest.mark.parametrize(
    "baseline,candidate,reason",
    [
        ([100, 100, 106], [10] * 3, ["stock"]),
        ([100] * 3, [10, 10, 11], ["candidate"]),
        ([100, 100, 106], [10, 10, 11], ["stock", "candidate"]),
    ],
)
def test_suppress_all_unstable_ratios(baseline, candidate, reason):
    assert a.relative(baseline, candidate) == dict(
        status="Withheld", reason=reason, ratio=None, hundred=False
    )


def test_individual_times_remain_paired_and_bounds_cover_every_pair():
    stock = [1000, 1005, 1000, 1030, 1010, 1010]
    other = [101, 100, 104, 102, 100, 103]
    estimates = a.relative(stock, other)
    paired = sorted(x / y for x, y in zip(stock, other, strict=True))
    center, lo, hi = estimates["ratio"]
    assert center == pytest.approx((paired[2] + paired[3]) / 2)
    assert center != a.samples(stock)["median"] / a.samples(other)["median"]
    assert min(x / y for x in stock for y in other) == lo
    assert max(x / y for x in stock for y in other) == hi
    for bad in [other[:-1], other[:3], other * 2]:
        with pytest.raises(ValueError, match="matched observations"):
            a.relative(stock, bad)
    with pytest.raises(ValueError, match="matched observations"):
        a.relative(stock * 2, other * 2)


def fixture():
    rows = []
    for j, pos, n, arm in verify.order():
        ns = dict(A=20200, D=200, S=250)[arm] * (n // 100_000)
        v = dict(
            arm=arm,
            full=dict(cpu=ns + 100, wall=ns + 200),
            fit=dict(cpu=ns, wall=ns + 100),
            kib=250 + j,
            pid=3 * j + pos + 1,
            observation=dict(boundaries=[0, n], edges=dict(sha256="test")),
            start="start",
            end="end",
        )
        rows.append(dict(index=j, n=n, position=pos, visit=v))
    return dict(rows=rows, complete=True)


def test_stage_clock_and_method_stability_are_separate():
    data = fixture()
    data["rows"][1]["visit"]["full"]["cpu"] *= 2
    results = a.summarize(data)
    p = results[100000]
    assert p["rounds"] == [0, 1, 3, 4, 6, 7]
    assert p["full"]["cpu"]["comparisons"]["D"]["status"] == "Withheld"
    assert p["fit"]["cpu"]["comparisons"]["D"]["hundred"]
    assert p["full"]["wall"]["comparisons"]["D"]["status"] == "Faster"
    assert p["full"]["cpu"]["comparisons"]["S"]["status"] == "Faster"
    assert results[1000000]["full"]["cpu"]["comparisons"]["D"]["status"] == "Faster"
    assert results[1000000]["rounds"] == [2, 5, 8]
    rows = list(csv.DictReader(io.StringIO(a.visits(data))))
    assert len(rows) == 27 and [r["arm"] for r in rows] == list("".join(x for _, x in run.ORDERS))
    estimates = list(csv.DictReader(io.StringIO(a.estimates(results))))
    assert len(estimates) == 16
    withheld = [r for r in estimates if r["verdict"] == "Withheld"]
    assert len(withheld) == 1 and withheld[0]["unstable"] == "candidate"
    assert all(not withheld[0][k] for k in ("median_ratio", "lower_ratio", "upper_ratio"))


def test_no_dropping_reordering_or_repairing_an_incomplete_visit():
    original = fixture()
    for k in ("index", "position", "n"):
        data = deepcopy(original)
        data["rows"][3][k] += 1
        with pytest.raises(ValueError, match="sequence"):
            a.summarize(data)
    data = deepcopy(original)
    data["rows"][0], data["rows"][2] = data["rows"][2], data["rows"][0]
    with pytest.raises(ValueError, match="sequence"):
        a.summarize(data)
    original["complete"] = False
    with pytest.raises(ValueError, match="complete"):
        a.summarize(original)
    original["complete"] = True
    original["rows"].pop()
    with pytest.raises(ValueError, match="complete"):
        a.summarize(original)


def test_missing_line_and_wrong_study_are_rejected():
    for raw in (b"", b'{"x":1}'):
        with pytest.raises(ValueError, match="line"):
            verify.validate(raw, partial=True)
    with pytest.raises(ValueError, match="identity"):
        verify.validate(run.canonical(dict(revision="other", practice=False)), partial=True)
    with pytest.raises(ValueError, match="encoding"):
        verify.validate(b'{ "revision": "other" }\n')
