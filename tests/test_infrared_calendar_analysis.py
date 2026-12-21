"""Check denominators, paired uncertainty and the optional visit-count comparison."""

import csv
from fractions import Fraction

import numpy as np
import pytest

from docs.benchmarks.infrared_cadence import analysis as a
from docs.benchmarks.infrared_cadence import balance, search, windows


def comparable():
    n = np.array([3, 3, 4, 4, 4, 22, 3, 4, 4, 12])
    first = np.arange(len(n)) < 6
    eligible = np.array([0, 10, 20, 12, 4, 20, 10, 0, 20, 0])
    found = np.array([0, 6, 19, 3, 2, 20, 2, 0, 18, 0])
    return n, (first, ~first), eligible, found


def test_only_shared_counts_have_weight_and_no_contributors_are_duplicated():
    n, pair, e, r = comparable()
    before = [v.tobytes() for v in (n, *pair, e, r)]
    result = balance.by_count(n, pair, e, r, 20)
    assert [row["visits"] for row in result["rows"]] == [3, 4, 12, 22]
    assert [row["weight"] for row in result["rows"]] == [1, 2, 0, 0]
    assert result["shared"] == 2 and result["weight"] == 3
    low, high = result["groups"]
    assert low["contributors"] == 5 and high["contributors"] == 3
    assert low["eligible"] == (5 + 2 * 12) / 60
    assert high["eligible"] == (10 + 2 * 10) / 60
    assert low["recovered"] == (3 + 2 * 8) / 60
    assert high["recovered"] == (2 + 2 * 9) / 60
    assert low["conditional"] == 19 / 29 and high["conditional"] == 20 / 30
    assert result["difference"] == -1 / 60
    assert [row["difference_without"] for row in result["rows"]] == [-0.05, 0.05, None, None]
    assert [v.tobytes() for v in (n, *pair, e, r)] == before


def test_coverage_and_detection_are_separate_with_zero_eligibility():
    n = np.full(4, 10)
    empty = np.zeros_like(n)
    mask = np.arange(4) == 0
    result = balance.by_count(n, (mask, ~mask), empty, empty, 20)
    assert result["difference"] == 0
    assert result["weight"] == 1 and result["rows"][0]["difference_without"] is None
    assert all(g["conditional"] is None for g in result["groups"])


@pytest.mark.parametrize("case", ["shared", "overlap", "extra", "negative", "impossible", "shape"])
def test_reject_invalid_mix(case):
    n, pair, e, r = comparable()
    if case == "shared":
        n[pair[1]] += 32
    elif case == "overlap":
        pair[0][-1] = True
    elif case == "extra":
        e[0] = 21
    elif case == "negative":
        r[0] = -1
    elif case == "impossible":
        r[0] = 1
    else:
        n = n[:-1]
    with pytest.raises(ValueError):
        balance.by_count(n, pair, e, r, 20)


def test_mix_is_permutation_invariant_and_symmetric():
    n, pair, e, r = comparable()
    original = balance.by_count(n, pair, e, r, 20)
    flipped = balance.by_count(n, pair[::-1], e, r, 20)
    assert flipped["difference"] == -original["difference"]
    for seed in range(5):
        ids = np.random.default_rng(seed).permutation(len(n))
        new = balance.by_count(n[ids], tuple(m[ids] for m in pair), e[ids], r[ids], 20)
        assert new == original


def test_paired_bootstrap_matches_explicit_source_resampling(monkeypatch):
    # Cross the chunk boundary and leave a final partial chunk.
    monkeypatch.setattr(a, "DRAWS", 263)
    scales = np.array([windows.span(d) for d in windows.DAYS], dtype=np.int64)
    n = 7
    eligible = np.arange(n)[:, None] * scales[None, :] // n
    levels = len(search.LEVELS)
    recovered = eligible[:, :, None] * np.arange(1, levels + 1) // levels
    bounds, difference = a.bootstrap(eligible, recovered)
    vals = np.concatenate((eligible[:, :, None], recovered), axis=2)
    draws = np.random.default_rng(a.SEED).integers(n, size=(a.DRAWS, n))
    target = vals[draws].sum(axis=1) / (n * scales[:, None])
    expected = np.percentile(target, [2.5, 97.5], axis=0, method="linear")
    np.testing.assert_array_equal(bounds, expected)
    signal = target[:, :, 1 + search.PRIMARY]
    contrast = signal[:, search.DURATION] - signal[:, search.SHORT]
    np.testing.assert_array_equal(difference, np.percentile(contrast, [2.5, 97.5]))
    assert np.max(np.abs(difference)) < 1e-13


def test_maximum_allowed_span_fits_int64_and_bad_counts_fail(monkeypatch):
    monkeypatch.setattr(a, "DRAWS", 2)
    assert 582 * windows.span(30) < np.iinfo(np.int64).max
    sample = np.tile([windows.span(d) for d in windows.DAYS], (582, 1))
    yes = np.repeat(sample[:, :, None], len(search.LEVELS), axis=2)
    interval, delta = a.bootstrap(sample, yes)
    assert np.all(interval == 1) and np.all(delta == 0)
    yes[-1, -1, -1] += 1
    with pytest.raises(ValueError, match="subset"):
        a.bootstrap(sample, yes)


def test_calendar_csv_uses_full_lengths_and_pooled_conditional_rates():
    visits = search.visits()
    groups, noise, cut = a.strata(visits)
    n = np.diff(visits.offsets)
    assert (len(n), int(n.sum()), int((n < 3).sum())) == (582, 3996, 328)
    assert cut == np.median(noise[n >= 3]) and not np.any(np.isfinite(noise[n < 3]))
    assert [int(mask.sum()) for mask in groups.values()] == [582, 341, 35, 44, 162, 127, 127]
    c = windows.calendar(visits, independent=True)
    counts = np.zeros((*c.coverage.shape[:2], len(search.LEVELS), 3), np.int64)
    counts[:, :, :, 0] = c.coverage[:, :, 3, None]
    # Artificial case for checking the denominator. One source recovers every eligible date.
    i = np.argmax(c.coverage[:, search.DURATION, 3])
    counts[i, :, :, 2] = counts[i, :, :, 0]
    counts[i, :, :, 0] = 0
    row = a.fractions(c, counts, groups["All sources"], n, "all")["rows"][search.DURATION]
    x = row["effects"][search.PRIMARY]
    days = windows.DAYS[search.DURATION]
    records = list(csv.DictReader(a.table(visits, c, counts).splitlines()))
    subset = [r for r in records if int(r["days"]) == days]
    assert len(subset) == 582
    for r in subset:
        assert sum(int(r[k + "_ticks"]) for k in a.CATEGORIES) == int(r["calendar_ticks"])
    hit = sum(int(r["flux50_recovered_ticks"]) for r in subset)
    cal = sum(int(r["calendar_ticks"]) for r in subset)
    elig = sum(int(r["eligible_ticks"]) for r in subset)
    assert hit > 0 and x["sources_recovered"] == 1 and hit < elig < cal
    assert x["conditional"] == float(Fraction(hit, elig))
    assert x["recovered"] == float(Fraction(hit, cal))
