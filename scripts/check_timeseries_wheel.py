"""Test an installed wheel in a clean environment with no test dependencies."""

import hashlib
import json
from pathlib import Path

import numpy as np
from astropy.stats import bayesian_blocks as reference_blocks
from astropy.timeseries import BoxLeastSquares

import rastropy
from rastropy.stats import bayesian_blocks as accelerated_blocks

CSV_SHA256 = "bb853c2ed13e8c9339792169587155ec4d94691a09205668322fc47988a6a6ff"


def check_blocks():
    """Inputs are the outputs of the stock script and its accelerated invocation."""
    record = json.loads(Path("profile.json").read_bytes())
    calls = {item["backend"]: item["calls"] for item in record["dispatch"]}
    if len(record["dispatch"]) != 2 or calls != {"astropy": 2, "rust": 82}:
        raise ValueError(f"unexpected ZTF dispatch {record['dispatch']}")
    for name in ("original.csv", "fast.csv"):
        if hashlib.sha256(Path(name).read_bytes()).hexdigest() != CSV_SHA256:
            raise ValueError(f"unexpected boundaries in {name}")
    print("84 light curves, 3,346 identical boundaries, two expected delegations")


def check_long_curves():
    """Exercise the Gaussian solver on both sides of a change in brightness."""

    def describe(a):
        return type(a), a.dtype, a.shape, a.strides, a.flags.num, a.tobytes()

    rng = np.random.default_rng(3872026)
    t = np.cumsum(rng.geometric(0.9, 4096), dtype=float) / 1440
    sigma = rng.uniform(0.65, 1.55, len(t))
    noise = rng.normal(size=len(t)) * sigma
    for depth in (0.0, 0.9):
        x = noise.copy()
        x[1900:2080] -= depth
        before = [describe(a) for a in (t, x, sigma)]
        expected = reference_blocks(t, x, sigma, fitness="measures", p0=0.05)
        with rastropy.capture_dispatch() as calls:
            actual = accelerated_blocks(t, x, sigma, fitness="measures", p0=0.05)
        if calls != {("stats.bayesian_blocks", "rust", "measures"): 1}:
            raise ValueError("unexpected Gaussian dispatch")
        if [describe(a) for a in (t, x, sigma)] != before:
            raise ValueError("Gaussian inputs changed")
        if describe(actual) != describe(expected):
            raise ValueError("different Gaussian boundaries")
    print("Two 4,096-point light curves, identical Gaussian boundaries")


def check_search(time, *, degenerate):
    """One daily trial has no out-of-eclipse data for the regular cadence."""
    model = BoxLeastSquares(time, np.sin(time))
    periods = np.linspace(1, 3, 100_009)
    reference = model.power(periods, [0.2, 0.3])
    invalid = np.flatnonzero(~np.isfinite(reference.power)).tolist()
    if invalid != ([0] if degenerate else []) or (degenerate and reference.power[0] != -np.inf):
        raise ValueError("unexpected phase coverage")
    with rastropy.accelerate_transit_search(workers=1) as scope:
        measured = model.power(periods, [0.2, 0.3])
    if (scope.accepted, scope.declined, scope.restored) != (
        (0, 1, True) if degenerate else (1, 0, True)
    ):
        raise ValueError("unexpected transit dispatch")
    if type(measured) is not type(reference) or list(measured) != list(reference):
        raise ValueError("different result structure")
    for name, value in reference.items():
        actual = measured[name]
        if type(actual) is not type(value):
            raise ValueError(f"different type for {name}")
        if isinstance(value, np.ndarray):
            if (value.shape, value.dtype, value.strides) != (
                actual.shape,
                actual.dtype,
                actual.strides,
            ):
                raise ValueError(f"different layout for {name}")
            # In Astropy's fast kernel only the objective is written at a
            # trial with no fit. Do not read the six unwritten entries.
            start = 1 if degenerate and name not in ("period", "power") else 0
            if value[start:].tobytes() != actual[start:].tobytes():
                raise ValueError(f"different field {name}")
        elif value != actual:
            raise ValueError(f"different value for {name}")
    arm = "delegated" if degenerate else "accelerated"
    print(f"{len(periods):,} periods {arm}, all defined fields matched")


if __name__ == "__main__":
    check_blocks()
    check_long_curves()
    check_search(np.random.default_rng(105).uniform(0, 95, 95), degenerate=False)
    check_search(np.arange(95.0), degenerate=True)
