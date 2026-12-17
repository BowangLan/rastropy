"""Check native probes against independent full-vector Time comparisons."""

import itertools

import numpy as np
from astropy.time import Time

from rastropy import _native


def main():
    if not __debug__ or not _native.short_stack_fp_supported():
        raise RuntimeError("requires assertions and the supported floating-point environment")
    jd = 2454833.0
    tiny = np.nextafter(0.0, 1.0)
    frac = np.array([-0.5, -1.0e-13, -tiny, -0.0, 0.0, tiny, 1.0e-13, 0.5])
    q = np.column_stack((np.full(len(frac), jd), frac))
    count = 0
    for n in range(1, 7):
        days = np.full(n, jd)
        for picks in itertools.combinations_with_replacement(range(len(frac)), n):
            parts = frac[list(picks)]
            # The fractions are monotone with an identical day, so this
            # oracle also tests ties at the smallest subnormal displacement.
            bounds = np.column_stack(
                [np.searchsorted(parts, frac, side=s) for s in ("left", "right")]
            )
            result = _native.time_index_bounds(days, parts, q)
            np.testing.assert_array_equal(result, bounds.ravel())
            assert _native.time_index_ordered(days, parts)
            count += len(frac)
    print(count, "endpoint queries on exhaustive small multisets")

    rng = np.random.default_rng(3032026)
    compared = 0
    checked = 0
    for n in (1, 2, 3, 7, 8, 15, 16, 31, 128, 4095, 4096, 8193):
        for scale in ("tai", "utc", "tdb"):
            for offset in (0.0, jd):
                days = offset + rng.integers(-4, 5, n).astype(float)
                parts = rng.uniform(-0.5, 0.5, n)
                parts[::2] = rng.choice(frac, len(parts[::2]))
                raw = Time(days, parts, format="jd", scale=scale)
                ordered = raw[raw.argsort()]
                for t in (raw, ordered, ordered[::-1].copy()):
                    a, b = np.ascontiguousarray(t.jd1), np.ascontiguousarray(t.jd2)
                    assert _native.time_index_ordered(a, b) == np.array_equal(
                        t.argsort(), np.arange(n)
                    )
                    checked += 1
                queries = Time(
                    np.r_[ordered.jd1[:6], offset + np.arange(-5.0, 6.0)],
                    np.r_[ordered.jd2[:6], rng.choice(frac, 11)],
                    format="jd",
                    scale=scale,
                )
                bounds = _native.time_index_bounds(
                    ordered.jd1, ordered.jd2, np.column_stack((queries.jd1, queries.jd2))
                )
                for v, (lo, hi) in zip(queries, bounds.reshape(-1, 2), strict=True):
                    assert lo == np.count_nonzero(ordered < v)
                    assert hi == np.count_nonzero(ordered <= v)
                    np.testing.assert_array_equal(np.flatnonzero(ordered == v), np.arange(lo, hi))
                    np.testing.assert_array_equal(ordered < v, v > ordered)
                    compared += n
    print(checked, "order checks and", compared, "query/row pairs against Astropy")


if __name__ == "__main__":
    main()
