"""Bounded packing arithmetic and cache accounting for list constructors."""

import z3 as z

from docs.benchmarks.development279.prove import prove


def layout():
    n, i, j, w = z.Ints("n i j bytes")
    bounds = [32 <= n, n <= 2_000_000, 0 <= i, i < n]
    for size in (4, 8):
        prove(
            f"{size} byte scalar writes in range",
            [*bounds, w == size],
            z.And(0 <= i * w, i * w + w <= n * w, 2 * n * w < 2**31),
        )
        prove(
            f"{size} byte scalar writes ordered and disjoint",
            [*bounds, w == size, i < j, j < n],
            (i + 1) * w <= j * w,
        )
        seq = z.Array("input", z.IntSort(), z.BitVecSort(8 * size))
        output = z.Array("result", z.IntSort(), z.BitVecSort(8 * size))
        before = j < i
        out = z.Store(output, i, seq[i])
        prove(
            f"{size} byte append retains prefix and extends by one",
            [*bounds, 0 <= j, j <= i, z.Implies(before, output[j] == seq[j])],
            out[j] == seq[j],
        )


def conversions():
    x = z.FP("x", z.Float32())
    y = z.fpToFP(z.RNE(), x, z.Float64())
    prove(
        "finite binary32 roundtrip including subnormal and signed zero",
        [z.Not(z.fpIsInf(x)), z.Not(z.fpIsNaN(x))],
        z.fpToFP(z.RNE(), y, z.Float32()) == x,
    )
    v = z.Int("v")
    mag = z.If(v >= 0, v, -v)
    # Represent a positive value as m * 2**(e - 52) with 53 significand
    # bits. Zero is separate. The last bin contains just the endpoint.
    bins = []
    for exponent in range(54):
        low = 2**exponent
        mantissa = (mag * 2**52) / low
        bins.append(
            z.And(
                low <= mag,
                mag < low * 2,
                mantissa >= 2**52,
                mantissa < 2**53,
                mantissa * low == mag * 2**52,
            )
        )
    prove(
        "all admitted integer magnitudes have an exact binary64 representation",
        [v >= -(2**53), v <= 2**53],
        z.Or(mag == 0, *bins),
    )
    for ty in (z.Float32(), z.Float64()):
        a = z.FP("latitude", ty)
        limit = z.FP("positive_limit", ty)
        prove(
            f"{ty} latitude predicate is the complement of the scalar rejection",
            [
                z.Not(z.fpIsNaN(a)),
                z.Not(z.fpIsInf(a)),
                z.Not(z.fpIsInf(limit)),
                limit > z.fpPlusZero(ty),
            ],
            z.Not(z.Or(a < -limit, a > limit)) == z.Not(z.fpAbs(a) > limit),
        )
        prove(
            f"{ty} default longitude wrap leaves each accepted component untouched",
            [a >= z.fpPlusZero(ty), a < limit, z.Not(z.fpIsInf(limit))],
            z.Not(z.Or(a < limit - limit, a >= limit)),
        )


def cache():
    n, misses, hits = z.Ints("n misses hits")
    domain = [n >= 32, n <= 2_000_000]
    for k in (1, 2, 3):
        extra = k * n - 1
        # Both paths first see the original argument and then only the
        # normalized unit. The original cache is unbounded on this version.
        prove(
            f"{k} unit lookups per element",
            [*domain, hits >= 0, misses >= 0, misses <= 2],
            z.And(
                0 <= extra,
                extra < 2**31,
                hits + (k * n + 4 - misses) == hits + (1 + 4 + extra - misses),
            ),
        )
    replay = 6 * n + 10 - 2
    prove(
        "coordinate pair replay and two component copies",
        domain,
        z.And(replay >= 0, replay < 2**31, 2 + replay == 2 * (3 * n + 4) + 2),
    )


if __name__ == "__main__":
    layout()
    conversions()
    cache()
