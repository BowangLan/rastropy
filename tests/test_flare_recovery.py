"""Check interval selection, one-to-one scoring and the separation from labels."""

from functools import cache
from itertools import product

import numpy as np
import pytest

from examples import flare_recovery as flares


def intervals(bits):
    transitions = np.nonzero(np.diff(np.r_[False, bits, False]))[0]
    return transitions.reshape(-1, 2)


def optimum(predicted, reference, strict):
    """Enumerate assignments including crossed ones on these small finite inputs."""
    left = [set(range(*pair)) for pair in predicted]
    right = [set(range(*pair)) for pair in reference]

    @cache
    def solve(i, used):
        if i == len(left):
            return 0
        best = solve(i + 1, used)
        for j, truth in enumerate(right):
            shared = len(left[i] & truth)
            if used & (1 << j) or shared < 2 or (strict and shared / len(left[i] | truth) < 0.5):
                continue
            best = max(best, 1 + solve(i + 1, used | (1 << j)))
        return best

    return solve(0, 0)


@pytest.mark.parametrize("strict", [False, True])
def test_all_pairs_of_seven_sample_masks(strict):
    masks = [intervals(bits) for bits in product([False, True], repeat=7)]
    for a, b in product(masks, repeat=2):
        pairs = flares.matches(a, b, strict=strict)
        assert pairs.shape == (optimum(a, b, strict), 2)
        assert (np.diff(pairs, axis=0) > 0).all()


def test_runs_ignore_singletons_and_merge_at_most_one_hole():
    x = [1, 1, 0, 1, 1, 0, 0, 1, 1, 0, 1, 0, 0, 1, 1]
    assert flares.candidates(np.array(x, bool)).tolist() == [[0, 5], [7, 9], [13, 15]]
    assert flares.candidates(np.zeros(14, bool)).shape == (0, 2)
    assert flares.candidates(np.ones(2, bool)).tolist() == [[0, 2]]


def test_common_threshold_and_segment_boundary():
    series = [
        (np.arange(4.0), np.array([2.5, 2.5, 3.0, 3.0]), np.ones(4)),
        (np.arange(3.0), np.array([2.0, 6.0, 1.0]), np.ones(3)),
    ]
    bounds = [np.array([0.0, 1.5, 3.0]), np.array([0.0, 1.5, 2.0])]
    assert flares.locate(series, bounds).tolist() == [[2, 4], [4, 6]]
    assert flares.locate(series, None).tolist() == [[2, 4]]


def test_segmentation_does_not_use_fourth_column_or_labels(tmp_path):
    t = np.r_[np.arange(130.0), 200 + np.arange(8.0)] / 1440
    x = np.full(t.size, 1000.0)
    x[30:33] += 8
    dat = np.array([t, x, np.full(t.size, 2.0), np.ones_like(t)]).T
    np.savetxt(tmp_path / flares.DATA, dat)
    original = flares.segments(tmp_path)
    dat[:, 3] = np.nan
    np.savetxt(tmp_path / flares.DATA, dat)
    (tmp_path / flares.LABELS).write_text("unreadable")
    second = flares.segments(tmp_path)
    assert [len(s[0]) for s in second] == [130, 8]
    for a, b in zip(original, second, strict=True):
        np.testing.assert_array_equal(a, b)
    assert flares.locate(original, None).tolist() == [[30, 33]]
    assert flares.locate(original, flares.fit(original)).tolist() == [[30, 33]]


def test_inclusive_stop_and_invalid_times(tmp_path):
    t = np.arange(10.0)
    rows = np.zeros((2, 15))
    rows[:, :5] = [[0, 1, 0, 1, 1], [3, 6, 3, 6, 8]]
    np.savetxt(tmp_path / flares.LABELS, rows)
    truth, _ = flares.labels(tmp_path, t)
    assert truth.tolist() == [[0, 2], [3, 7]]
    score = flares.score(np.array([[0, 2], [4, 6]]), tmp_path, t)
    assert score["matches"] == score["strict"] == 2 and score["peaks_outside"] == 1
    rows[1, 3] = 7
    np.savetxt(tmp_path / flares.LABELS, rows)
    with pytest.raises(ValueError, match="mismatch"):
        flares.labels(tmp_path, t)
