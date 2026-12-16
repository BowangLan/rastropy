"""Index and arithmetic obligations for distance_scales.rs, not program verification."""

from fractions import Fraction

import z3 as z


def prove(name, domain, claim):
    solver = z.Solver()
    solver.set(timeout=20000)
    solver.add(*domain)
    if solver.check() != z.sat:
        raise AssertionError("empty or unverified domain for " + name)
    solver.add(z.Not(claim))
    if solver.check() != z.unsat:
        raise AssertionError("could not establish " + name)
    print(name, "proved", flush=True)


def lookup():
    # p is the partition point after the last knot <= q. Use a symbolic
    # array and the partition contract for just the adjacent knots.
    i, n, p = z.Ints("i n p")
    x = z.Array("knots", z.IntSort(), z.RealSort())
    q = z.Real("q")
    domain = [
        2 <= n,
        n <= 4096,
        x[0] == 0,
        0 <= q,
        q <= x[n - 1],
        x[n - 1] <= 12,
        0 <= p,
        p <= n,
        z.Implies(p < n, q < x[p]),
        z.Implies(p > 0, x[p - 1] <= q),
    ]
    prove("nonempty prefix and left index", domain, z.And(1 <= p, 0 <= p - 1, p - 1 < n))
    prove("last query is a knot", [*domain, p == n], x[p - 1] == q)
    interior = [*domain, x[p - 1] != q]
    prove("both interpolation indices", interior, z.And(1 <= p, p < n, x[p - 1] < q, q < x[p]))
    # A positive rounded adjacent difference implies a strict comparison
    # on finite inputs. The arithmetic ordering lemma is checked in FP below.
    prove("ordered prefix step", [0 <= i, i + 1 < n, x[i] < x[i + 1], x[i + 1] <= q], x[i] <= q)
    a, b = z.FPs("a b", z.Float64())
    rn = z.RNE()
    zero = z.FPVal(0.0, z.Float64())
    twelve = z.FPVal(12.0, z.Float64())
    prove(
        "positive rounded spacing implies strict order",
        [
            z.fpGEQ(a, zero),
            z.fpLEQ(a, twelve),
            z.fpGEQ(b, zero),
            z.fpLEQ(b, twelve),
            z.fpGEQ(z.fpSub(rn, b, a), z.FPVal(1e-10, z.Float64())),
        ],
        z.fpLT(a, b),
    )
    prove("positive angular divisor", domain, z.And(1 <= 1 + q, 1 + q <= 13))


def ranges():
    # Exact values of the implementation's binary64 unit factors.
    h = z.Real("h0")
    domain = [1 <= h, h <= 200]
    eps = z.RealVal(1) / (2**52)
    for name, raw, scale in (
        ("dimensionless", h / 100, 1.0),
        ("distance", 299792458 / h, 0.001),
        ("time", 1 / h, 977.7922216807891),
    ):
        # Bound the exact value before rounding and then propagate an
        # enclosure wider than the maximum relative error in this range.
        lo = z.RealVal(1) / 10**4
        hi = z.RealVal(10**9)
        prove(name + " division normal", domain, z.And(lo < raw, raw < hi))
        if scale == 1:
            continue
        rounded = z.Real(name)
        units = z.RealVal(str(Fraction.from_float(scale)))
        prove(
            name + " conversion normal",
            [*domain, raw * (1 - eps) <= rounded, rounded <= raw * (1 + eps)],
            z.And(lo < rounded * units, rounded * units < hi),
        )


if __name__ == "__main__":
    lookup()
    ranges()
