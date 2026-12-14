import numpy as np
import pytest

from benchmarks.run import assert_parity
from benchmarks.time_input import CASE, SIZES, estimate, generate
from benchmarks.workloads import build
from rastropy import capture_dispatch


def test_ns_on_both_sides_of_the_leap():
    x = generate("smoke", 13)
    assert np.all(np.diff(x.view("i8")) > 0)
    assert np.array_equal(x, generate("smoke", 13))
    assert not np.array_equal(x, generate("smoke", 42))
    n = len(x) // 2
    assert x[n - 1 : n + 2].astype(str).tolist() == [
        "2016-12-31T23:59:59.999999999",
        "2017-01-01T00:00:00.000000000",
        "2017-01-01T00:00:00.000000001",
    ]
    work = build(CASE, "smoke", seed=13)
    ref = work.reference()
    with capture_dispatch() as seen:
        actual = work.candidate()
    assert seen[("time.datetime64_input", "rust", "two-part Julian dates")] == int(
        np.__version__ == "2.5.5"
    )
    assert_parity(actual, ref, 0, 0)
    assert_parity(work.controls["direct_erfa"](), ref, 0, 0)
    assert np.abs(actual["jd2"]).max() <= 0.5
    # UTC elapsed seconds on the leap day span a longer Julian day.
    assert actual["jd2"][n - 1] == (86340 + (59 + 999999999 / 1e9)) / 86401 - 0.5


def test_invalid_tiers_inputs_and_budgets():
    for tier, n in SIZES.items():
        mib, costly = estimate(tier)
        assert mib * 2**20 >= 300 * n
        assert costly == (tier not in ("smoke", "medium"))
    assert estimate("extreme")[1]
    with pytest.raises(ValueError, match="timestamp"):
        build(CASE, "medium", rows=4)
    with pytest.raises(ValueError, match="through huge"):
        build(CASE, "extreme")
    with pytest.raises(ValueError, match="generated"):
        build(CASE, "medium", sdss_dr7="ignored")
