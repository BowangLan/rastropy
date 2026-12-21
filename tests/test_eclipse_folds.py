"""The diagnostic plot can round coordinates. It must retain exact decisions and IDs."""

import base64
import struct

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.eclipse_selection import analysis, folds, signals, verify
from docs.benchmarks.eclipse_selection.sample import HERE


def test_display_precision_does_not_change_strict_boundary_membership():
    h = 1 / 8
    t = np.array([h - 1e-9, h, h + 1e-9, 1 - h - 1e-9, 1 - h, 1 - h + 1e-9])
    phase, inside = folds.phase(t, 1.0, 0.0, 2 * h)
    q = folds.compact(phase, folds.PHASE)
    assert len(set(q[:3])) == len(set(q[3:])) == 1
    assert inside.tolist() == [True, False, False, False, False, True]
    with pytest.raises(ValueError, match="plot range"):
        folds.compact(np.array([32.768]), 1000)


def test_plot_exposes_original_full_coverage_masks_in_both_windows():
    register = verify.registry()["cohorts"]
    pairs = []
    for batch, position in (("00", 0), ("00", 3), ("09", 5)):
        record = register[batch]
        doc = verify.archive(HERE / f"cohort{batch}.json", record["sha"])
        entry = doc["pairs"][position]
        meta = entry["science"]["inputs"]
        pairs.append(
            verify.Pair(
                meta["index"], meta["case"], record["job"], doc["host"]["model"], False, entry
            )
        )
    rows = analysis.panel(pairs)
    values = folds.display(pairs, rows)
    assert rows[-1]["index"] == 36 and rows[-1]["case"] == "limit4"
    assert rows[-1]["n"] == 97 and rows[-1]["lost"] == 4
    assert not rows[-1]["eligible"] and values[-1] == [None, None]
    assert rows[-1]["stock_cpu_ns"] is rows[-1]["rust_wall_ns"] is None
    assert not rows[-1]["hit"] and rows[-1]["phase_support"] is None
    for window in (0, 1):
        table = signals.load(HERE / "later.csv.xz" if window else signals.EPOCHS)
        for row, curves in zip(rows[:2], values[:2], strict=True):
            source = row["source"]
            assert source == "1334289933338781824"
            obs = table[source]
            t = np.array([float(v["hjd"]) for v in obs]) - row["start_hjd"]
            fit = BoxLeastSquares(t, np.ones(len(t)))
            expected = fit.transit_mask(t, row["days"], row["duration"], row["center"])
            data = base64.b64decode(curves[window], validate=True)
            assert len(data) == len(obs) * 7
            samples = list(struct.iter_unpack("<hhhB", data))
            flags = np.array([s[-1] for s in samples])
            np.testing.assert_array_equal(flags & 4 != 0, expected)
            np.testing.assert_array_equal(flags & 64 != 0, [int(v["catflags"]) != 0 for v in obs])
            assert [int(x & 3) for x in flags] == [folds.FILTER[r["filtercode"]] for r in obs]
            key = "affected_later" if window else "affected"
            assert (flags & 16 != 0).sum() == row[key]
            if row["case"] == "observed":
                assert not (flags & 56).any() and not any(q[1] for q in samples)
            else:
                truth = fit.transit_mask(
                    t, row["injected_days"], row["seconds"] / 86400, row["injected_center"]
                )
                np.testing.assert_array_equal(flags & 8 != 0, truth)
