"""Conditional real-arithmetic, stopping, memory and exact-key cache obligations."""

import z3 as z

from docs.benchmarks.development279.prove import prove


def expansion():
    t, m, d, k, r = z.Reals("one_plus_z matter lambda curvature radiation")
    bounds = [
        1 <= t,
        t <= 7,
        100 * m >= 15,
        100 * m <= 50,
        100 * d >= 45,
        100 * d <= 85,
        -15 <= 100 * k,
        100 * k <= 15,
        0 <= r,
        1000 * r <= 1,
    ]
    mix = (r * t + m) * t + k
    square = mix * (t * t) + d
    prove(
        "Nested real polynomial is the FLRW expansion rate squared",
        bounds,
        square == r * t**4 + m * t**3 + k * t**2 + d,
    )
    prove(
        "Positive, finite real denominator even with negative curvature",
        bounds,
        z.And(mix >= 0, 100 * square >= 45, square <= 183),
    )
    e, inv = z.Reals("expansion inverse")
    prove(
        "Three nonnegative real integrands with bounded magnitude",
        [1 <= t, t <= 7, 100 * e**2 >= 45, e**2 <= 183, e > 0, e * inv == 1],
        z.And(
            inv >= z.RealVal("0.07"),
            inv <= z.RealVal("1.5"),
            inv / t >= z.RealVal("0.01"),
            inv / t <= inv,
            t * t * inv >= inv,
            t * t * inv < 74,
        ),
    )
    a, b, x = z.Reals("lower upper abscissa")
    center = (a + b) / 2
    delta = x * (b - a) / 2
    prove(
        "Both real quadrature points lie inside their panel",
        [a >= 0, a < b, b <= 6, x >= 0, x < 1],
        z.And(a < center - delta, center - delta <= center + delta, center + delta < b),
    )


def stopping():
    # Conditional on equal rounded panel estimates and QAGSE's normal
    # control state. Model the comparisons of those estimates, not libm.
    eps = z.RealVal("0.0000000149")
    area, error, spread, next_error, next_area = z.Reals("area error spread updated sum")
    tol = z.If(area > 1, area * eps, eps)
    valid = [area > 0, error >= 0, spread >= 0]
    accept = z.Or(error == 0, z.And(error < z.RealVal("0.999999") * tol, error != spread))
    qagse = z.Or(error == 0, z.And(error <= tol, error != spread))
    prove("Every admitted first panel stops", [*valid, accept], qagse)
    split = z.And(error > z.RealVal("1.000001") * tol, error != spread)
    prove("Every admitted split needs refinement", [*valid, split], z.Not(qagse))
    prove(
        "Admitted two-panel sum satisfies the absolute and combined bounds",
        [next_area > 0, next_error >= 0, next_error < z.RealVal("0.00000001")],
        z.And(next_error < eps, next_error < z.If(next_area > 1, next_area * eps, eps)),
    )


def cache():
    # key 0 means empty. The array of stored words has no other sentinel.
    word = z.BitVecSort(64)
    key, other, old = z.BitVecs("key other old", 64)
    f = z.Function("integral_for_this_call", word, word)
    probe = z.If(key == other, old, f(key))
    prove(
        "An exact hit or recomputation returns the same word",
        [key != 0, z.Implies(other != 0, old == f(other))],
        probe == f(key),
    )
    # A store preserves the invariant at every slot. This also covers
    # eviction when all four probes collide.
    i, j = z.Ints("written observed")
    keys = z.Array("keys", z.IntSort(), word)
    values = z.Array("values", z.IntSort(), word)
    updated = z.Store(keys, i, key)
    payload = z.Store(values, i, f(key))
    prove(
        "A fill or eviction preserves the cache invariant",
        [key != 0, z.Implies(keys[j] != 0, values[j] == f(keys[j]))],
        z.And(updated[i] != 0, z.Implies(updated[j] != 0, payload[j] == f(updated[j]))),
    )
    mask, step = z.BitVecs("mask step", 64)
    first = z.LShR(key * 0x9E3779B97F4A7C15, 48) & mask
    slot = (first + step) & mask
    prove(
        "All four wrapped probes are inside the allocation",
        [z.ULE(mask, 65535), z.ULE(step, 3)],
        z.And(z.ULE(first + step, 65538), z.ULE(slot, mask)),
    )
    n, a, b = z.Ints("length private caller")
    prove(
        "In-place work is bounded inside the private vector",
        [n >= 1, n <= 8_000_000, i >= 0, i < n],
        z.And(0 <= 8 * i, 8 * i + 8 <= n * 8, n * 8 < 2**26),
    )
    memory = z.Array("memory", z.IntSort(), word)
    changed = z.Store(memory, a, key)
    prove("Disjoint private writes preserve caller data", [a != b], changed[b] == memory[b])
    emit = z.Bool("return_result")
    prove(
        "Declining a batch makes no partial result visible",
        [z.Not(emit)],
        z.If(emit, changed, memory) == memory,
    )


if __name__ == "__main__":
    expansion()
    stopping()
    cache()
