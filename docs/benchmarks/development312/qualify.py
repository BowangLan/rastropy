"""Deterministic byte-level line checks, including the full public size limit."""

import argparse
import hashlib
import json
import warnings
from contextlib import nullcontext

import numpy as np
from astropy.modeling.models import Gaussian1D

import rastropy
from docs.benchmarks.development275.schedule import require


def compare(x, params, native, derivative):
    def run(enabled):
        with (
            warnings.catch_warnings(record=True) as events,
            rastropy.accelerate_gaussians() if enabled else nullcontext() as scope,
        ):
            warnings.simplefilter("always")
            values = (
                Gaussian1D.fit_deriv(x, *params)
                if derivative
                else [Gaussian1D.evaluate(x, *params)]
            )
        require(not events, "unexpected notice")
        if enabled:
            require(scope.lines + scope.derivatives == int(native) and scope.restored, "route")
            require(scope.fallbacks == int(not native), "delegate")
        require(type(values) is list and len(values) == (3 if derivative else 1), "return type")
        return [
            (
                type(a),
                a.shape,
                a.dtype.str,
                a.strides,
                a.flags.num,
                a.base is None,
                hashlib.sha256(memoryview(a).cast("B")).hexdigest(),
            )
            for a in values
        ]

    before = hashlib.sha256(memoryview(x).cast("B")).digest()
    expected = run(False)
    require(expected == run(True), "array or layout mismatch")
    require(before == hashlib.sha256(memoryview(x).cast("B")).digest(), "input changed")
    return [entry[-1] for entry in expected]


def main(large):
    random = np.random.default_rng(3122026)
    digest = hashlib.sha256()
    for i in range(128):
        n = [4096, 4097, 8192, 16385][i % 4] + int(random.integers(256))
        width = 10.0 ** random.uniform(-9, 9)
        center = width * random.uniform(-3, 3)
        x = random.uniform(-100.0, 100.0, n) * width + center
        # Place probes beside the last nonzero exp and both skip thresholds.
        edges = np.array([38.5, np.sqrt(2 * 1075 * np.log(2.0)), 39.0, 40.0])
        for sign, location in ((-1, 0), (1, n - 12)):
            edge = center + sign * width * edges
            x[location : location + 12] = np.concatenate(
                (np.nextafter(edge, -np.inf), edge, np.nextafter(edge, np.inf))
            )
        x[256:-256] = random.uniform(-0.2, 0.2, n - 512) * width + center
        amp = (-1.0) ** i * 10.0 ** random.uniform(-300, 12)
        params = (amp, center, width)
        for deriv in (False, True):
            digest.update(json.dumps(compare(x, params, True, deriv)).encode())
    records = {}
    for n in [2**24 - 1, 2**24, 2**24 + 1] if large else [4095, 4096, 4097]:
        x = np.linspace(-200.0, 200.0, n)
        x.flags.writeable = False
        native = 4096 <= n <= 2**24
        records[n] = dict(native=native)
        for key, deriv in (("profile", False), ("derivatives", True)):
            records[n][key] = compare(x, (-0.84, -0.0, 0.423), native, deriv)
    print(json.dumps(dict(random_calls=256, digest=digest.hexdigest(), limits=records), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--large", action="store_true")
    main(parser.parse_args().large)
