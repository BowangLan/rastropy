"""Check the displayed measurements independently of the return-test implementation."""

import json
from collections import Counter
from fractions import Fraction
from itertools import combinations_with_replacement
from math import factorial, prod
from statistics import median

import pytest

from docs.benchmarks.development352.analysis import decide, exact_interval
from docs.benchmarks.development352.run import HERE


def resamples():
    """Enumerate all 6435 unordered samples, weighting by distinct permutations."""
    masses = Counter()
    for draw in combinations_with_replacement(range(8), 8):
        repeats = Counter(draw)
        weight = factorial(8) // prod(factorial(n) for n in repeats.values())
        masses[draw[3:5]] += weight
    assert sum(masses.values()) == 8**8
    return masses


MASSES = resamples()


def independent_interval(values):
    ordered = sorted(values)
    distribution = Counter()
    for (i, j), mass in MASSES.items():
        distribution[(ordered[i] + ordered[j]) / 2] += mass

    def quantile(p):
        total = 0
        for value, count in sorted(distribution.items()):
            total += count
            if total >= p * 8**8:
                return float(value)
        pytest.fail("missing quantile")

    return float(median(values)), quantile(Fraction(1, 40)), quantile(Fraction(39, 40))


@pytest.mark.parametrize(
    "values", [[1] * 8, [1, 1, 1, 4, 11, 11, 4, 4], [4, 5, 6, 7, 8, 9, 33, 99]]
)
def test_tied_ranks(values):
    ratios = [Fraction(i, 17) for i in values]
    assert exact_interval(ratios) == independent_interval(ratios)


def test_displayed_pairs():
    page = (HERE / "compare.html").read_text()
    assert "<script src=" not in page and "<link " not in page
    data = json.loads(
        page.split('<script id="measurements" type="application/json">', 1)[1].split("</script>")[0]
    )
    assert len(data) == 9
    for i, row in enumerate(data):
        tier = ["medium", "large", "super"][i % 3]
        source = json.loads((HERE / (tier + ".json")).read_bytes())
        rounds = source["rounds"][1:]
        assert len(rounds) == 8
        assert row["title"].startswith(f"{2 << (i % 3)} tiles")
        assert row["stable"]

        def times(arm):
            clocks = [r["entries"][arm]["clocks"] for r in rounds]
            if i < 3:
                return [c["wall"] for c in clocks]
            return [c["stages"][0 if i < 6 else -1] for c in clocks]

        arms = ("stock", "control", "previous", "current")
        assert row["times"] == [median(times(arm)) / 1e9 for arm in arms]
        for top, bottom, name in (
            ("stock", "control", None),
            ("stock", "current", "stock"),
            ("previous", "current", "extra"),
        ):
            ratios = [Fraction(a, b) for a, b in zip(times(top), times(bottom), strict=True)]
            exact = independent_interval(ratios)
            assert exact_interval(ratios) == exact
            if name is None:
                control = exact
                assert 0.95 <= exact[1] <= exact[2] <= 1.05
                continue
            assert row[name][0] == pytest.approx(exact[0], rel=1e-14)
            assert row["decision" if name == "stock" else "incremental"] == decide(control, exact)


def test_decision_boundaries():
    stable = (1, 0.95, 1.05)
    assert decide(stable, (1.05, 1.01, 1.06)) == "Inconclusive"
    assert decide(stable, (1.06, 1, 1.07)) == "Inconclusive"
    assert decide(stable, (100, 99.999, 101)) == "Faster"
    assert decide(stable, (100, 100, 101)) == "At least 100×"
    assert decide((1, 0.949, 1), (110, 108, 115)) == "Unstable repeat"
    assert decide((1, 1, 1.051), (0.8, 0.7, 0.9)) == "Unstable repeat"
    assert decide(stable, (0.8, 0.7, 0.9)) == "Slower"
