"""Interleaving, uncertainty and cost accounting for the nested eclipse search."""

import numpy as np
import pytest

from docs.benchmarks.bls_resolution import analysis as a
from docs.benchmarks.bls_resolution import study
from docs.benchmarks.eclipse_grid.study import ARMS


def sample():
    # The three short-band maxima interleave across disjoint calls. One
    # long-band maximum would win by index alone. It loses band precedence.
    data = {}
    for band in ("short", "long"):
        for slot in range(4):
            pos = (3, 2, 2, 1)[slot] if band == "short" else 0
            power = 1.0 if band == "short" or slot == 0 else 0.5
            period = 1.0 / (100.0 + pos + slot / 4) if band == "short" else 0.1
            mark = f"{band}{slot}"
            row = dict(index=pos, days=period, mask=mark)
            ties = [row]
            if band == "short" and slot == 1:
                ties.append(dict(index=4, days=1 / 104.25, mask=mark))
            data[mark] = {
                "fit": dict(
                    peak=power,
                    ties=ties,
                    df=1,
                    sizes=[89, 10, 8],
                    sha256=dict(mask=mark),
                    candidate=dict(index=pos, days=period, power=power),
                )
            }
    return data


@pytest.mark.parametrize("density,quarter,ties,masks", [(1, 12, 2, 2), (2, 10, 3, 3), (4, 7, 6, 5)])
def test_merged_first_peak_orders_by_band_and_frequency(density, quarter, ties, masks):
    fit = a.peaks(sample(), density, 1 / 104.25)
    assert fit["first"]["band"] == "short"
    assert fit["first"]["quarter_index"] == quarter
    assert fit["first"]["frequency_index"] == quarter * density // 4
    assert fit["ties"] == ties and fit["masks"] == masks
    assert fit["trials"] == 20 * density
    assert not fit["match"] and not fit["strict"]
    assert fit["any_match"] == (density == 4)
    assert fit["any_strict"] == (density == 4)
    if density == 4:
        assert fit["closest"]["quarter_index"] == 17


def test_tolerance_and_mask_are_independent_of_recovery_at_grid_step():
    saved = sample()
    fit = a.peaks(saved, 4, 1 / 102.5)
    assert fit["match"] and not fit["strict"]
    assert fit["any_strict"]
    saved["short3"]["fit"]["sha256"]["mask"] = "wrong"
    with pytest.raises(ValueError, match="merge order"):
        a.peaks(saved, 4, 1 / 102.5)


def test_require_consistent_first_maximum():
    saved = sample()
    saved["long0"]["fit"]["candidate"]["power"] = 2
    with pytest.raises(ValueError, match="first candidate"):
        a.peaks(saved, 4, 0.1)


def costs(stock=40, fine=30):
    return [
        dict(
            index=i,
            methods={
                arm: {"cpu": {"total": value * a.MINUTE}}
                for arm, value in zip(ARMS, [stock, stock, fine, fine], strict=True)
            },
        )
        for i in range(33)
    ]


def test_cost_uses_difference_and_rejects_incomplete_or_invalid_batches():
    rows = costs()
    r = a.budget(rows, "cpu")
    assert r["delta"] == [330] * 3 and r["repeat"] == 330
    assert all(v == [1] * 3 for v in r["controls"].values())
    assert r["verdict"] == "Fits" and "ratio" not in r
    assert a.budget(costs(20), "cpu")["verdict"] == "Exceeds"
    assert a.budget(costs(30), "cpu")["verdict"] == "Inconclusive"
    with pytest.raises(ValueError, match="all 33"):
        a.budget(rows[:-1], "cpu")
    with pytest.raises(ValueError, match="positive costs"):
        a.budget(costs(0), "cpu")


def test_sampling_keeps_all_three_stars_on_each_runner_and_all_arms_together():
    rows = costs()
    for i, r in enumerate(rows):
        for arm, f in r["methods"].items():
            # Over each runner group the added cost is exactly 60 minutes
            # for stock, 30 for Rust. Star-wise resampling would not cancel.
            j, k = divmod(i, 11)
            x = 20 if arm in ("stock", "control") else 10
            f["cpu"]["total"] += (x + (j - 1) * k) * a.MINUTE
    fit = a.budget(rows, "cpu")
    assert fit["delta"] == [660] * 3
    assert fit["controls"] == {"stock": [1] * 3, "rust": [1] * 3}
    rows[0]["methods"]["control"]["cpu"]["total"] *= 4
    assert a.budget(rows, "cpu")["verdict"] == "Withheld"


@pytest.mark.parametrize(
    "delta,repeat,verdict",
    [
        ([2, 1, 3], 0, "Fits"),
        ([2, 0, 3], 1, "Inconclusive"),
        ([-2, -3, -1], -1, "Exceeds"),
        ([-2, -3, 0], -1, "Inconclusive"),
        ([-2, -3, -1], 0, "Inconclusive"),
        ([2, 1, 3], -1, "Inconclusive"),
    ],
)
def test_boundaries(delta, repeat, verdict):
    assert a.verdict(delta, repeat, {"stock": [1, 0.95, 1.05]}) == verdict
    assert a.verdict(delta, repeat, {"rust": [1, np.nextafter(0.95, 0), 1]}) == "Withheld"


def test_exclude_reference_validation_work_from_speed_comparison():
    def subset(n):
        return dict(grid=(n, n * 2), search=(n * 3, n * 4))

    visits = [
        dict(
            arm=k,
            pid=i + 1,
            peak_kib=150,
            read=(1, 2),
            select=(3, 4),
            subsets={"short0": subset(10), "long0": subset(100 if k != "extra" else 1000)},
        )
        for i, k in enumerate(study.ALL)
    ]
    timing = a.timings(dict(visits=visits))
    assert timing["stock"]["wall"] == dict(
        read=1, select=3, grid=110, short=30, long=300, total=444
    )
    assert timing["rust"]["cpu"]["total"] == 666
    assert timing["extra"]["wall"]["total"] == 4044
    with pytest.raises(ValueError, match="validation"):
        a.timings(dict(visits=visits[:-1]))
