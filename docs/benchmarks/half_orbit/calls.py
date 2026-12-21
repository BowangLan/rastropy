"""Inspect a single Astropy call, including undefined cells, dispatch and memory ownership."""

import warnings
from contextlib import nullcontext
from itertools import combinations

import numpy as np
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls.core import BoxLeastSquaresResults

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.eclipse_grid.worker import snapshot
from docs.benchmarks.keller_sample.worker import bindings
from examples.keller_population import candidate


def inspect(fit, inputs, objective):
    """Copy only defined companion values when the power sentinel is present."""
    t, x, p, w, dy = inputs
    require(
        type(fit) is BoxLeastSquaresResults and list(fit) == ["objective", *SCIENCE],
        "periodogram fields",
    )
    require(type(fit.objective) is str and fit.objective == objective, "score")
    arrays = [fit[k] for k in SCIENCE]
    require(not any(np.shares_memory(a, b) for a, b in combinations(arrays, 2)), "aliased outputs")
    for a in arrays:
        require(
            type(a) is np.ndarray
            and a.shape == p.shape
            and a.dtype == np.dtype("<f8")
            and a.strides == (8,)
            and a.flags.num == 1287
            and a.base is None,
            "periodogram layout",
        )
        require(not any(np.shares_memory(a, b) for b in inputs if b is not None), "input alias")
    require(digest(fit.period) == digest(p), "unchanged period order")
    missing = np.isneginf(fit.power)
    valid = ~missing
    require(np.array_equal(np.isfinite(fit.power), valid), "invalid power")
    indices = np.flatnonzero(missing)
    if len(indices):
        values = arrays[:2]
        for arr in arrays[2:]:
            v = np.full_like(arr, -np.inf)
            np.copyto(v, arr, where=valid)
            values.append(v)
        fit = BoxLeastSquaresResults(objective, *values)
    for name in SCIENCE[2:]:
        require(np.all(np.isfinite(fit[name]) | missing), "undefined fit fields")
    fingerprints = {name: digest(fit[name]) for name in SCIENCE}
    key = "depth_snr" if objective == "snr" else "log_likelihood"
    require(fingerprints["power"] == fingerprints[key], "score agreement")
    return fit, dict(n=len(p), widths=len(w), no_fit=indices.tolist(), hashes=fingerprints)


class Fitter:
    def __init__(self, t, x, dy, objective):
        self.model = BoxLeastSquares(t, x, dy)
        self.t, self.x, self.dy, self.objective = t, x, dy, objective
        require(self.model.dy is None if dy is None else digest(self.model.dy) == digest(dy), "dy")

    def state(self, periods, widths):
        snap = snapshot(self.model, self.t, self.x, periods, widths)
        return snap, None if self.dy is None else digest(self.dy), bindings(), np.geterr()

    def call(self, p, w, api=None):
        original = self.state(p, w)
        context = api.accelerate_transit_search(workers=1) if api else nullcontext()
        with warnings.catch_warnings(record=True) as notices:
            warnings.simplefilter("always")
            with api.capture_dispatch(details=True) if api else nullcontext() as trace:
                with context:
                    fit = self.model.power(
                        p, w, method="fast", objective=self.objective, oversample=10
                    )
        require(not notices, "unexpected warning")
        require(self.state(p, w) == original, "mutated inputs, bindings or arithmetic policy")
        fit, info = inspect(fit, (self.t, self.x, p, w, self.dy), self.objective)
        if api:
            require(len(trace) == 1 and sum(trace.values()) == 1, "one dispatch")
            op, backend, reason = next(iter(trace))
            require(op == "BoxLeastSquares.power" and backend in ("rust", "astropy"), "BLS route")
            require(context.restored, "binding restoration")
            actual = (context.accepted, context.declined, context.last_workers)
            require(actual == ((1, 0, 1) if backend == "rust" else (0, 1, 0)), "scope state")
            if backend == "rust":
                require(reason == f"fast {self.objective} grid" and not info["no_fit"], "native")
            info["route"] = [backend, reason]
        return fit, info

    def pair(self, p, w, api):
        """Return the reference and require every defined accelerated byte to match."""
        stock, record = self.call(p, w)
        fast, observed = self.call(p, w, api)
        route = observed.pop("route")
        require(canonical(record) == canonical(observed), "Astropy and Rastropy")
        require(not any(np.shares_memory(stock[k], fast[k]) for k in SCIENCE), "new outputs")
        return stock, dict(record, route=route)

    def solution(self, fit, index, offset=0):
        require(np.isfinite(fit.power[index]), "finite winner")
        p, w, c = (fit[key][index] for key in ("period", "duration", "transit_time"))
        mask = self.model.transit_mask(self.t, p, w, c)
        expected = np.abs((self.t - c + p / 2) % p - p / 2) < w / 2
        require(type(mask) is np.ndarray and mask.dtype == np.bool_, "boolean mask")
        require(
            mask.flags.num == 1287 and mask.base is None and mask.strides == (1,), "mask layout"
        )
        require(np.array_equal(mask, expected), "geometric mask")
        row = candidate((fit, index, mask))
        row["index"] += int(offset)
        return dict(
            candidate=row,
            mask=digest(mask),
            values={key: float(fit[key][index]) for key in SCIENCE},
        )
