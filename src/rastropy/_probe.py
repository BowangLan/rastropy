"""Offline end-to-end checks for the two time-series scopes."""

import warnings

import numpy as np
from astropy.stats import bayesian_blocks
from astropy.stats.bayesian_blocks import Events, PointMeasures
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import methods

import rastropy

# Keep one intentionally small input for each scope. This tests the delegation
# path even on a machine where all the eligible examples run in Rust.
_BLOCKS = "stats.bayesian_blocks"
_BLS = "BoxLeastSquares.power"
_CASES = (
    ("measurements", _BLOCKS, "rust", "measures"),
    ("ten events", _BLOCKS, "astropy", "event fitness requires 32"),
    ("likelihood", _BLS, "rust", "fast likelihood"),
    ("weighted snr", _BLS, "rust", "fast snr"),
    ("seven periods", _BLS, "astropy", "BLS requires at least 8"),
)


def _bindings():
    return Events.fit, PointMeasures.fit, methods.bls_impl


def _describe(a):
    if isinstance(a, np.ndarray):
        return type(a), a.dtype, a.shape, a.strides, a.flags.num, a.tobytes()
    return type(a), a


def _evaluate(name, operation):
    # Binary fractions make the signal and the uncertainties reproducible.
    # Construct independent arrays for the stock and scoped calls.
    t = np.arange(128, dtype=float) * 0.078125
    x = np.zeros_like(t)
    x[t % 2 < 0.25] = -1
    dy = np.where(np.arange(t.size) % 3, 0.25, 0.5)
    if operation == _BLOCKS:
        events = name == "ten events"
        inputs = (t[:10],) if events else (t, x, dy)
        before = tuple(map(_describe, inputs))
        answer = _describe(bayesian_blocks(*inputs, fitness="events" if events else "measures"))
    else:
        weighted = name == "weighted snr"
        sigma = dy if weighted else None
        periods = np.linspace(1.5, 2.5, 7 if name == "seven periods" else 65)
        widths = np.array([0.125, 0.25])
        inputs = (t, x, sigma, periods, widths)
        before = tuple(map(_describe, inputs))
        value = BoxLeastSquares(t, x, sigma).power(
            periods, widths, method="fast", objective="snr" if weighted else "likelihood"
        )
        # The reference leaves other columns unspecified at a no-fit trial.
        # Stop before accessing them, even if a regression creates such a trial.
        if not np.isfinite(value.power).all():
            raise ValueError("undefined period")
        answer = type(value), [(key, _describe(v)) for key, v in value.items()]
    if before != tuple(map(_describe, inputs)):
        raise ValueError("probe input mutated")
    return answer


def _check(name, operation, expected, prefix):
    row = dict(
        name=name,
        operation=operation,
        expected=expected,
        backend=None,
        reason=None,
        matched=False,
        restored=False,
        status="failed",
    )
    original = _bindings()
    stage = "reference"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            reference = _evaluate(name, operation)
            stage = "scope"
            scope = (
                rastropy.accelerate_bayesian_blocks()
                if operation == _BLOCKS
                else rastropy.accelerate_transit_search(workers=1)
            )
            with rastropy.capture_dispatch(details=True) as counts, scope:
                stage = "scoped call"
                answer = _evaluate(name, operation)
            row["matched"] = answer == reference
    except Exception as exc:
        # Do not export exception text, which can include local file paths.
        row["reason"] = f"{stage} raised {type(exc).__name__}"
        return row
    finally:
        row["restored"] = all(a is b for a, b in zip(original, _bindings(), strict=True))
    calls = [key for key in counts if key[0] == operation]
    if not calls:
        calls = [key for key in counts if key[1] == "inactive"]
    if len(calls) != 1 or counts[calls[0]] != 1:
        row["reason"] = "missing or ambiguous dispatch"
        return row
    _, backend, reason = calls[0]
    row.update(backend=backend, reason=reason)
    if row["matched"] and row["restored"]:
        if backend == expected and reason.startswith(prefix):
            row["status"] = "passed"
        elif backend in ("astropy", "inactive"):
            row["status"] = "unavailable"
    return row


def run():
    rows = []
    for case in _CASES:
        row = _check(*case)
        rows.append(row)
        if not row["restored"]:
            break  # An altered binding cannot supply a trustworthy next reference.
    states = {row["status"] for row in rows}
    return rows, 1 if "failed" in states else 3 if "unavailable" in states else 0


def lines(rows):
    yield "Offline checks against Astropy"
    for row in rows:
        route = row["backend"] or "unknown"
        result = "matched" if row["matched"] else "no verified match"
        if not row["restored"]:
            result += ", binding changed"
        yield f"  {row['name']}  {route}  {result}  {row['reason']}"
    if any(r["status"] == "failed" for r in rows):
        yield "Probe failed. Check the reference result, dispatch and scope restoration."
    elif any(r["status"] == "unavailable" for r in rows):
        yield "Results matched. Some expected routes were unavailable."
    else:
        yield "All five checks passed, including two intentional fallbacks."
