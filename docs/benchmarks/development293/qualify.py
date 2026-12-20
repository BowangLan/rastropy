"""Check the native cap against an analytic oracle and a small stock Astropy run."""

from hashlib import sha256

import numpy as np
from astropy.stats import PointMeasures

import rastropy
from rastropy.stats import _events

PRIOR = 1 / 64


def check(n, stock):
    t = np.arange(n, dtype=float)
    x = np.zeros(n)
    x[1::2] = 1
    model = PointMeasures(ncp_prior=PRIOR)
    if n > 2_000_000:
        # The fit entry point enforces the size cap before any input scan.
        # Stop at its decline, since a full Astropy fallback is quadratic.
        if _events._point_fit(model, t, x, None) is not None:
            raise AssertionError("admission above cap")
        print(n, "rejected in preflight")
        return
    # Every block has one sample. The N-slot buffer omits the first midpoint.
    expected = t.copy()
    expected[1:-1] += 0.5
    if stock and model.fit(t, x).tobytes() != expected.tobytes():
        raise AssertionError("stock disagrees with analytic oracle")
    with rastropy.accelerate_bayesian_blocks(), rastropy.capture_dispatch() as calls:
        if n > _events.MAX_EVENTS or "fit" not in vars(PointMeasures):
            raise RuntimeError("Need the locked native profile for this boundary exercise")
        edges = model.fit(t, x)
    if edges.dtype != t.dtype or edges.shape != (n,) or edges.tobytes() != expected.tobytes():
        raise AssertionError("edge mismatch")
    if calls != {("stats.bayesian_blocks", "rust", "measures"): 1}:
        raise AssertionError("missing native call")
    print(n, "analytic and stock" if stock else "analytic", sha256(edges.tobytes()).hexdigest())


if __name__ == "__main__":
    for size in (32, 33, 512, 513, 1_999_999, 2_000_000, 2_000_001):
        check(size, size <= 513)
