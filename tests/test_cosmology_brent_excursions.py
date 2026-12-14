"""Finite exact-scalar excursion work shared across batched Brent chunks."""

import warnings

import numpy as np
import pytest

from rastropy.cosmology._brent_excursions import (
    ExcursionLimitError,
    ScalarExcursions,
    scalar_query_budget,
)


@pytest.mark.parametrize(
    "rows,expected", [(32, 16), (4096, 32), (65_536, 512), (105_783, 827), (10**9, 4096)]
)
def test_scalar_budget_scales_with_total_rows_and_has_a_finite_ceiling(rows, expected):
    assert scalar_query_budget(rows) == expected


@pytest.mark.parametrize("rows", (0, -1, True, 32.0, np.int64(32)))
def test_scalar_budget_requires_plain_positive_row_counts(rows):
    with pytest.raises(ValueError):
        scalar_query_budget(rows)


def test_exact_scalar_values_are_reused_across_chunks_without_mutation_or_aliases():
    calls = []

    def original_scalar(point):
        assert type(point) is np.float64
        calls.append(point.tobytes())
        return np.log1p(point) * 7.25

    excursions = ScalarExcursions(original_scalar, max_queries=4)
    first = np.array([12.0, 7.0, 12.0, 7.0])
    first_before = first.tobytes()
    assert excursions.can_evaluate(first)
    assert not calls
    actual = excursions.evaluate(first)
    expected = np.asarray([np.log1p(point) * 7.25 for point in first])
    assert actual.tobytes() == expected.tobytes()
    assert len(calls) == excursions.queries == 2
    assert first.tobytes() == first_before
    assert not np.shares_memory(actual, first)

    # The same memo spans the caller's next solver chunk. Adjacent doubles
    # remain distinct even when numerical tolerance comparisons would merge.
    second = np.array([7.0, np.nextafter(7.0, np.inf), 25.0, 12.0])
    actual = excursions.evaluate(second)
    expected = np.asarray([np.log1p(point) * 7.25 for point in second])
    assert actual.tobytes() == expected.tobytes()
    assert len(calls) == excursions.queries == 4
    assert len(set(calls)) == 4
    assert excursions.can_evaluate(np.array([12.0, 7.0]))
    assert not excursions.can_evaluate(np.array([26.0]))


def test_over_budget_preflight_invokes_none_of_the_new_scalar_queries():
    calls = []

    def scalar(point):
        calls.append(point)
        return point**2

    excursions = ScalarExcursions(scalar, max_queries=3)
    cached = excursions.evaluate(np.array([7.0, 8.0]))
    calls_before = list(calls)
    request = np.array([7.0, 9.0, 10.0])
    assert not excursions.can_evaluate(request)
    assert calls == calls_before
    with pytest.raises(ExcursionLimitError, match="budget exceeded"):
        excursions.evaluate(request)
    assert calls == calls_before
    assert excursions.queries == 2
    assert excursions.evaluate(np.array([7.0, 8.0])).tobytes() == cached.tobytes()


def test_scalar_query_keys_retain_signed_zero_and_adjacent_float64_bits():
    calls = []

    def identity(point):
        calls.append(point.tobytes())
        return point

    points = np.array([0.0, -0.0, 8.0, np.nextafter(8.0, np.inf), 0.0, -0.0])
    excursions = ScalarExcursions(identity, max_queries=4)
    actual = excursions.evaluate(points)
    assert actual.tobytes() == points.tobytes()
    assert len(calls) == excursions.queries == 4
    assert set(calls) == {point.tobytes() for point in points}


def test_memo_is_owned_by_one_public_call_and_is_not_persistent():
    calls = []

    def scalar(point):
        calls.append(point)
        return point

    points = np.array([7.0, 8.0])
    for _ in range(2):
        excursions = ScalarExcursions(scalar, max_queries=2)
        excursions.evaluate(points)
    assert calls == [7.0, 8.0, 7.0, 8.0]


def test_zero_capacity_allows_empty_vectors_and_declines_all_new_queries():
    excursions = ScalarExcursions(lambda point: pytest.fail("unexpected callback"), max_queries=0)
    assert excursions.can_evaluate(np.array([], dtype=np.float64))
    assert excursions.evaluate(np.array([], dtype=np.float64)).shape == (0,)
    assert not excursions.can_evaluate(np.array([7.0]))
    with pytest.raises(ExcursionLimitError):
        excursions.evaluate(np.array([7.0]))


def test_warnings_and_callback_exceptions_reach_the_enclosing_trial():
    def warning(point):
        warnings.warn("canonical trial warning", RuntimeWarning)
        return point

    excursions = ScalarExcursions(warning, max_queries=1)
    with pytest.warns(RuntimeWarning, match="canonical trial warning"):
        assert excursions.evaluate(np.array([7.0]))[0] == 7.0

    def failure(point):
        raise ArithmeticError("scalar reference failed")

    excursions = ScalarExcursions(failure, max_queries=1)
    with pytest.raises(ArithmeticError, match="scalar reference failed"):
        excursions.evaluate(np.array([7.0]))


@pytest.mark.parametrize(
    "points", ([7.0], np.array([7.0], dtype=np.float32), np.array([np.inf]), np.array([np.nan]))
)
def test_invalid_query_arrays_decline_without_scalar_invocation(points):
    excursions = ScalarExcursions(lambda point: pytest.fail("unexpected callback"), max_queries=2)
    with pytest.raises(ValueError, match="finite float64"):
        excursions.can_evaluate(points)
    with pytest.raises(ValueError, match="finite float64"):
        excursions.evaluate(points)
