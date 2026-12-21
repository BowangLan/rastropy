"""Minimum support, fixed visit labels, exposure partitions and the archived WISE fits."""

import csv
import json
from collections import Counter

import numpy as np
import pytest

from docs.benchmarks.wise_split import analysis, charts, inputs, verify
from examples.infrared_search import Visits


def fixture():
    # The middle source is empty. Visit 1 of the first source cannot be split.
    v = Visits(
        np.array([1, 5, 6]),
        np.array([0, 3, 3, 4]),
        np.array([1.0, 90.0, 180.0, 17.0]),
        np.ones((2, 4)),
        np.full((2, 4), 0.1),
        np.array([7, 5, 6, 4]),
    )
    original, reduced = inputs.eligible(v)
    f = np.arange(13, dtype=float) + 10
    t = np.r_[np.arange(7), np.arange(6) + 180].astype(float)
    return inputs.Sample(
        original, reduced, np.arange(13) + 50, t, np.stack((f, 2 * f)), np.full((2, 13), 0.2)
    )


@pytest.mark.parametrize("name", inputs.SPLITS)
def test_paired_indices_and_dates_including_odd_counts(name):
    sample = fixture()
    counts = sample.restricted.data.counts
    assert counts.tolist() == [7, 6]
    a, b = inputs.partition(counts, name)
    inputs.validate(counts, a, b)
    _, left, ids, _ = next(inputs.groups(sample, name))
    assert left.ids.tolist() == [0, 2] and left.data.offsets.tolist() == [0, 2, 2, 2]
    assert ids.tolist() == (a + 50).tolist()
    assert left.data.counts.tolist() == [4, 3]
    for i, index in enumerate([a[a < 7], a[a >= 7]]):
        assert left.data.times[i] == np.median(sample.dates[index])
        assert np.array_equal(left.data.flux[:, i], np.median(sample.flux[:, index], axis=1))
    if name == "alternate":
        assert a.tolist() == [0, 2, 4, 6, 7, 9, 11]
    elif name == "early":
        assert a.tolist() == [0, 1, 2, 3, 7, 8, 9]
    else:
        rng = np.random.default_rng([20261221, int(name[-2:])])
        wanted = sorted(rng.permutation(7)[:4]) + sorted(rng.permutation(6)[:3] + 7)
        assert a.tolist() == wanted
    assert sorted([*a.tolist(), *b.tolist()]) == list(range(13))


def test_reject_missing_repeated_reordered_or_unbalanced_exposures():
    with pytest.raises(ValueError, match="six"):
        inputs.partition(np.array([6, 5]), "early")
    counts = np.array([7, 6])
    a, b = inputs.partition(counts, "early")
    for x, y in ((a[1:], b), (a, np.r_[b, a[0]]), (a[::-1], b), (a[1:], np.r_[a[0], b])):
        with pytest.raises(ValueError, match="partition|order|balanced"):
            inputs.validate(counts, x, y)
    a, b = inputs.partition(np.zeros(0, dtype="i8"), "random01")
    inputs.validate(np.zeros(0, dtype="i8"), a, b)
    assert len(a) == len(b) == 0


def test_original_labels_are_not_adjacent_but_retained_visits_are():
    v = fixture().restricted
    v.data.times[1] = 180.0
    row = [1, 2, False, None, [0, 1.0, 5.0], [[0], [0]]]
    assert verify.inspect_row(v, 0, row) == [0, 1.0, 5.0]
    row[4] = [1, 1.0, 5.0]
    with pytest.raises(ValueError, match="review position"):
        verify.inspect_row(v, 0, row)
    row[4] = [0, 1.0, 5.0]
    row[5] = [[0, 2], [0, 2]]
    with pytest.raises(ValueError, match="mask support"):
        verify.inspect_row(v, 0, row)
    # A valid run can bridge a discarded original label.
    v = inputs.Curve(
        Visits(
            np.array([1]),
            np.array([0, 3]),
            np.array([1.0, 180.0, 290.0]),
            np.ones((2, 3)),
            np.ones((2, 3)),
            np.array([7, 6, 6]),
        ),
        np.array([0, 2, 3]),
    )
    with pytest.raises(ValueError, match="priority run"):
        verify.inspect_row(v, 0, row[:1] + [3] + row[2:])
    row = [1, 3, True, [1.0, 180.0, 1.0, 180.0, 5.0], None, [[0, 2], [0, 2]]]
    assert verify.inspect_row(v, 0, row) is None


def test_outside_review_and_different_ranking_are_not_target_recoveries():
    row = [5, 4, False, None, [3, 11.0, 7.0], [[0, 3], [0, 3]]]
    assert analysis.outcome(row, 1, [0, 2, 3, 4]) == (analysis.MISSING, False)
    assert analysis.outcome(row, 0, [0, 2, 3, 4]) == (analysis.OTHER, True)
    assert analysis.outcome(row, 2, [0, 2, 3, 4]) == (analysis.OTHER, False)
    assert analysis.outcome(row, 3, [0, 2, 3, 4]) == (analysis.SAME, True)
    assert analysis.outcome([5, 1, False, None, None, None], 3, [3]) == (analysis.SHORT, False)
    row[4] = None
    with pytest.raises(ValueError, match="missed"):
        analysis.outcome(row, 0, [0, 2, 3, 4])


def test_joint_counts_and_selections_are_recomputable_from_all_source_statuses():
    with (inputs.HERE / "outcomes.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len({(p["parent"], p["split"]) for p in rows}) == 544
    tally = Counter()
    for row in rows:
        hit = row["left"] == row["right"] == "Same visit"
        assert hit == bool(int(row["both"]))
        assert not hit or (int(row["left_high"]) == int(row["right_high"]) == 1)
        tally[row["split"]] += int(hit)
    assert tally["alternate"] == 5 and tally["early"] == 6
    assert Counter(tally[n] for n in inputs.SPLITS[2:]) == {4: 1, 5: 4, 6: 15, 7: 10, 8: 1, 9: 1}


def test_reject_inconsistent_native_count_and_per_stage_hash():
    stock, rust = [
        json.loads((verify.ARCHIVE / (name + ".json")).read_bytes()) for name in ("stock", "rust")
    ]
    assert verify.compare(stock, rust) == (105876, 569696)
    rust["dispatch"][0][1] -= 1
    with pytest.raises(ValueError, match="native count"):
        verify.compare(stock, rust)
    rust["dispatch"][0][1] += 1
    rust["stages"][-1]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="matching stage"):
        verify.compare(stock, rust)


def test_full_publication_from_frozen_records():
    assert charts.generate(check=True) == 9
