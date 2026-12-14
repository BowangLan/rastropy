"""Bounded, per-call scalar evaluations outside the native forward domain.

This helper is used only after the canonical forward and solver guards admit a
public call. It memoizes exact scalar results at exact float64 query bits; it
does not approximate, clamp, extrapolate, or change Brent's objective. The caller
owns its lifetime and must discard it before any literal reference fallback.
Repeated requests may be skipped only under the audited pure-model assumption.
Warnings and exceptions retain the enclosing trial's ordinary handling.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np


def scalar_query_budget(rows: int) -> int:
    """Cap new scalar excursions per public call, proportional to admitted rows.

    One distinct scalar query per 128 rows amortizes the bounded reference work
    across a vector call. The minimum supports shared small-array bracket probes;
    the hard ceiling bounds reference calls and memo storage for large inputs.
    This is a work limit, not a speed or numerical-accuracy guarantee.
    """
    if type(rows) is not int or rows <= 0:
        raise ValueError("rows must be a positive integer")
    return min(4096, max(16, (rows + 127) // 128))


class ExcursionLimitError(ValueError):
    """A candidate vector would exceed the remaining scalar-query budget."""


class ScalarExcursions:
    """Memoize a finite number of genuine scalar forward evaluations.

    Construct once per admitted public call, outside its solver chunk loop. The
    scalar callback must call the original bound method, including original
    quadrature, followed by the ordinary unit conversion. ``can_evaluate`` has
    no callback or memo side effects. ``evaluate`` preflights every missing key
    before invoking any new scalar callback and never exposes a partial vector.
    It does not retry callback exceptions or silence their warnings.
    """

    def __init__(self, evaluate_scalar: Callable[[np.float64], float], *, max_queries: int):
        if not callable(evaluate_scalar):
            raise TypeError("evaluate_scalar must be callable")
        if type(max_queries) is not int or max_queries < 0:
            raise ValueError("max_queries must be a nonnegative integer")
        self._evaluate_scalar = evaluate_scalar
        self._max_queries = max_queries
        self._values: dict[int, float] = {}

    @property
    def queries(self) -> int:
        """Number of distinct scalar queries already evaluated in this call."""
        return len(self._values)

    @staticmethod
    def _keys(points: np.ndarray, *, inverse: bool = False):
        if (
            type(points) is not np.ndarray
            or points.dtype != np.dtype(np.float64)
            or not np.all(np.isfinite(points))
        ):
            raise ValueError("scalar excursion points must be a finite float64 ndarray")
        # Bit keys retain adjacent doubles and signed zeros exactly. Positive
        # high-z queries are sorted in the same order as np.unique(points).
        return np.unique(points.view(np.uint64), return_inverse=inverse)

    def can_evaluate(self, points: np.ndarray) -> bool:
        keys = self._keys(points)
        missing = sum(int(key) not in self._values for key in keys)
        return self.queries + missing <= self._max_queries

    def evaluate(self, points: np.ndarray) -> np.ndarray:
        keys, inverse = self._keys(points, inverse=True)
        missing = [int(key) for key in keys if int(key) not in self._values]
        if self.queries + len(missing) > self._max_queries:
            raise ExcursionLimitError("scalar excursion query budget exceeded")
        for key in missing:
            point = np.asarray(key, dtype=np.uint64).view(np.float64)[()]
            value = np.asarray(self._evaluate_scalar(point), dtype=np.float64)
            if value.shape != ():
                raise ValueError("scalar excursion callback returned a nonscalar value")
            self._values[key] = value.item()
        values = np.fromiter((self._values[int(key)] for key in keys), dtype=np.float64)
        return values[inverse].reshape(points.shape)
