"""Differential checks of the private batched SciPy Brent state machine."""

import numpy as np
import pytest
from scipy.optimize import minimize_scalar

from rastropy.cosmology._brent_batch import _minimize_scalar_brent_batch


def _domain(points):
    return np.isfinite(points) & (np.abs(points) < 1e6)


def _objective(points, targets, kind):
    residual = points - targets
    if kind == "absolute":
        return np.abs(residual)
    if kind == "quadratic":
        return residual * residual
    if kind == "quartic":
        square = residual * residual
        return square * square + 0.05 * square
    if kind == "plateau":
        return np.maximum(np.abs(residual) - 0.02, 0.0)
    if kind == "asymmetric":
        return np.where(residual < 0, -2.7 * residual, residual * residual)
    raise AssertionError(kind)


@pytest.mark.parametrize("kind", ["absolute", "quadratic", "quartic", "plateau", "asymmetric"])
@pytest.mark.parametrize("bracket", [None, (-1.0, 2.0), (8.0, 3.0)])
@pytest.mark.parametrize("xtol", [1e-8, 1e-4])
def test_independent_brackets_iterations_and_values_match_scalar_scipy(kind, bracket, xtol):
    targets = np.array([-12.0, -3.1, -0.4, 0.0, 0.01, 0.5, 1.0, 1.9, 3.8, 5.0, 19.0])
    seen_sizes = []

    def evaluate(points):
        seen_sizes.append(points.size)
        return _objective(points, targets, kind)

    result = _minimize_scalar_brent_batch(
        evaluate, targets.size, domain=_domain, bracket=bracket, xtol=xtol
    )
    assert result is not None
    assert seen_sizes and set(seen_sizes) == {targets.size}
    reference = [
        minimize_scalar(
            lambda point: _objective(point, target, kind),
            method="Brent",
            bracket=bracket,
            options={"xtol": xtol},
        )
        for target in targets
    ]
    for field in ("x", "fun", "nit", "nfev", "success"):
        np.testing.assert_array_equal(getattr(result, field), [item[field] for item in reference])


def test_initial_and_expanded_bracket_evaluation_trace_matches_each_scalar_lane():
    targets = np.array([-11.3, -0.17, 0.13, 1.7, 3.3, 9.7, 50.0])
    vector_trace = []

    def evaluate(points):
        vector_trace.append(points.copy())
        return np.abs(points - targets)

    result = _minimize_scalar_brent_batch(evaluate, targets.size, domain=_domain)
    assert result is not None
    for lane, target in enumerate(targets):
        scalar_trace = []

        def scalar(point):
            scalar_trace.append(point)
            return np.abs(point - target)

        expected = minimize_scalar(scalar, method="Brent")
        # Padding repeats the last accepted candidate of inactive lanes. The
        # scalar trace remains an exact subsequence of the vector trace.
        next_scalar = 0
        for batch in vector_trace:
            if next_scalar < len(scalar_trace) and batch[lane] == scalar_trace[next_scalar]:
                next_scalar += 1
        assert next_scalar == len(scalar_trace)
        assert result.nfev[lane] == expected.nfev
        assert result.x[lane] == expected.x


@pytest.mark.parametrize("bracket", [(-3.0, 0.5, 4.0), (4.0, 0.5, -3.0)])
def test_explicit_valid_three_point_bracket(bracket):
    targets = np.array([-0.2, 0.01, 0.4, 1.0])
    result = _minimize_scalar_brent_batch(
        lambda points: np.abs(points - targets), targets.size, domain=_domain, bracket=bracket
    )
    assert result is not None
    for lane, target in enumerate(targets):
        expected = minimize_scalar(
            lambda point: abs(point - target), method="Brent", bracket=bracket
        )
        assert result.x[lane] == expected.x
        assert result.nit[lane] == expected.nit
        assert result.nfev[lane] == expected.nfev


@pytest.mark.parametrize("maxiter", [0, 1, 5])
def test_iteration_limit_keeps_scipy_state_for_reference_fallback(maxiter):
    targets = np.array([-0.2, 0.01, 0.4, 1.0, 4.0])
    result = _minimize_scalar_brent_batch(
        lambda points: np.abs(points - targets), targets.size, domain=_domain, maxiter=maxiter
    )
    assert result is not None
    for field in ("x", "fun", "nit", "nfev", "success"):
        expected = [
            minimize_scalar(
                lambda point: abs(point - target), method="Brent", options={"maxiter": maxiter}
            )[field]
            for target in targets
        ]
        np.testing.assert_array_equal(getattr(result, field), expected)


def test_astropy_outside_bounds_penalty_and_fixed_size_padding():
    targets = np.array([0.02, 0.3, 0.9, 1.0, 2.2, 3.9])
    zmin, zmax = 1e-8, 4.0
    calls = []

    def objective(points, target):
        return np.where(
            points > zmax,
            1e300 * (1.0 + points - zmax),
            np.where(points < zmin, 1e300 * (1.0 + zmin - points), np.abs(points - target)),
        )

    def evaluate(points):
        calls.append(points.copy())
        return objective(points, targets)

    result = _minimize_scalar_brent_batch(evaluate, targets.size, domain=_domain, xtol=1e-8)
    assert result is not None
    assert np.any(np.array(calls) < zmin)
    reference = [
        minimize_scalar(
            lambda point: objective(point, target), method="Brent", options={"xtol": 1e-8}
        )
        for target in targets
    ]
    for field in ("x", "fun", "nit", "nfev", "success"):
        np.testing.assert_array_equal(getattr(result, field), [item[field] for item in reference])


@pytest.mark.parametrize(
    "kwargs",
    [
        {"size": 0},
        {"size": True},
        {"maxiter": -1},
        {"maxiter": 1.0},
        {"xtol": -1.0},
        {"xtol": np.nan},
        {"xtol": np.inf},
        {"bracket": [0.0, 1.0]},
        {"bracket": (0.0,)},
        {"bracket": (0.0, np.inf)},
        {"bracket": (0.0, 2.0, 1.0)},
    ],
)
def test_invalid_controls_fail_closed(kwargs):
    controls = {"size": 4, "domain": _domain, **kwargs}
    assert _minimize_scalar_brent_batch(lambda points: points * points, **controls) is None


def test_domain_rejection_occurs_before_forward_call():
    calls = []

    def evaluate(points):
        calls.append(points.copy())
        return np.abs(points - 0.4)

    result = _minimize_scalar_brent_batch(
        evaluate, 4, domain=lambda points: (points >= 0.0) & (points <= 1.0)
    )
    assert result is None
    assert len(calls) == 2  # The initial 0 and 1 are admitted; expansion is not.


@pytest.mark.parametrize(
    "evaluate",
    [
        lambda points: np.full(points.shape, np.nan),
        lambda points: np.full(points.shape, np.inf),
        lambda points: points.astype(np.float32),
        lambda points: points[0],
        lambda points: points[:, None],
        lambda points: np.ones_like(points),  # Flat objective has no valid bracket.
    ],
)
def test_nonfinite_malformed_or_unbracketable_objective_fails_closed(evaluate):
    assert _minimize_scalar_brent_batch(evaluate, 4, domain=_domain) is None


@pytest.mark.parametrize("domain", [lambda points: 1, lambda points: [True], lambda points: points])
def test_domain_must_explicitly_return_booleans(domain):
    assert _minimize_scalar_brent_batch(lambda points: points * points, 4, domain=domain) is None


def test_callback_errors_are_not_hidden():
    def evaluate(points):
        raise ValueError("incorrect objective implementation")

    with pytest.raises(ValueError, match="incorrect objective implementation"):
        _minimize_scalar_brent_batch(evaluate, 4, domain=_domain)


def test_callbacks_observe_callers_numpy_error_policy():
    policies = []

    def domain(points):
        policies.append(np.geterr())
        return True

    def evaluate(points):
        policies.append(np.geterr())
        return np.abs(points - 0.4)

    with np.errstate(divide="raise", over="warn", under="warn", invalid="raise"):
        expected = np.geterr()
        result = _minimize_scalar_brent_batch(evaluate, 4, domain=domain)
        assert result is not None
        assert policies and all(policy == expected for policy in policies)
        assert np.geterr() == expected


@pytest.mark.parametrize("kind", ["absolute", "quadratic", "quartic", "plateau", "asymmetric"])
def test_seeded_mixed_lane_states_match_scalar_scipy(kind):
    rng = np.random.default_rng(195)
    targets = rng.uniform(-50.0, 100.0, 64)
    result = _minimize_scalar_brent_batch(
        lambda points: _objective(points, targets, kind), targets.size, domain=_domain, xtol=1e-8
    )
    assert result is not None
    reference = [
        minimize_scalar(
            lambda point: _objective(point, target, kind),
            method="Brent",
            options={"xtol": 1e-8},
        )
        for target in targets
    ]
    for field in ("x", "fun", "nit", "nfev", "success"):
        np.testing.assert_array_equal(getattr(result, field), [item[field] for item in reference])
