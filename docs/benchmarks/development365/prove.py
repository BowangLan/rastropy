"""Conditional algebra, byte addressing and ownership lemmas for motion components."""

import z3 as z

from docs.benchmarks.development279.prove import prove


def dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def basis():
    s, c, m, n, p, q = z.Reals("sin_ra cos_ra sin_dec cos_dec pmra pmdec")
    valid = [s * s + c * c == 1, m * m + n * n == 1, n > 0]
    east = (-s, c, 0)
    north = (-m * c, -m * s, n)
    radial = (n * c, n * s, m)
    axes = (east, north, radial)
    prove(
        "Real orthonormal triad",
        valid,
        z.And(*[dot(a, b) == int(i == j) for i, a in enumerate(axes) for j, b in enumerate(axes)]),
    )
    v = [p * a + q * b for a, b in zip(east, north, strict=True)]
    prove("Real longitude rate with cos(dec) removed", valid, dot(v, east) == p)
    prove("Real latitude rate", valid, dot(v, north) == q)
    prove("Real tangential velocity has no radial component", valid, dot(v, radial) == 0)
    x, y, r = z.Reals("lon_rate lat_rate radial_rate")
    vx = [x * n * a + y * b + r * d for a, b, d in zip(*axes, strict=True)]
    # Projection components in an orthonormal basis specify a unique vector.
    prove(
        "Real nonpolar inverse is unique",
        [*valid, x * n == dot(v, east), y == dot(v, north), r == dot(v, radial)],
        z.And(x * n == p, y == q, r == 0, *[a == b for a, b in zip(vx, v, strict=True)]),
    )
    prove(
        "Finite ideal rates in a restricted latitude band",
        [*valid, n >= z.RealVal("0.0001"), -(10**6) <= p, p <= 10**6, x * n == p],
        z.And(-(10**10) <= x, x <= 10**10),
    )


def rounding():
    # The real simplification is unsafe. These two binary64 identities check
    # that it is safe to factor signs and a positive cosine into the *basis*.
    f = z.Float64()
    n = z.FP("n", f)
    zero = z.FPVal(0.0, f)
    prove(
        "Rounded positive zero divided by positive cosine stays positive zero",
        [z.fpGT(n, z.FPVal(0.0001, f)), z.fpLEQ(n, z.FPVal(1.0, f))],
        z.fpToIEEEBV(z.fpDiv(z.RNE(), zero, n)) == z.BitVecVal(0, 64),
    )
    prove(
        "Rounded product with positive one preserves both signs of zero",
        [z.Or(z.fpIsZero(n), z.fpIsNormal(n))],
        z.fpToIEEEBV(z.fpMul(z.RNE(), n, z.FPVal(1.0, f))) == z.fpToIEEEBV(n),
    )


def memory():
    i, j, n, k, m, x, y = z.Ints("i j n k m addr other")
    valid = [1024 <= n, n <= 2**24, 0 <= i, i < n, z.Or(m == 3, m == 6), 0 <= k, k < m]
    # Allocations are disjoint. Use (component, row) -> component*n + row
    # as logical output indices, not addresses of a single allocation.
    idx = k * n + i
    prove(
        "Every source and target access is in range",
        valid,
        z.And(
            0 <= 8 * i,
            8 * i + 8 <= n * 8,
            n * 8 <= 2**27,
            idx >= 0,
            8 * idx + 8 <= m * n * 8,
            m * n * 8 < 2**30,
        ),
    )
    prove(
        "Distinct component or row has a disjoint slot",
        [*valid, 0 <= j, j < n, 0 <= y, y < m, z.Or(y != k, i != j)],
        idx != y * n + j,
    )
    contents = z.Array("mem", z.IntSort(), z.BitVecSort(64))
    word = z.BitVec("word", 64)
    update = z.Store(contents, x, word)
    prove(
        "Private writes preserve observable input words",
        [x != y],
        z.And(update[y] == contents[y], update[x] == word),
    )
    published = z.Bool("published")
    sent = z.If(published, update, contents)
    prove("Rejected batch exposes no partial writes", [z.Not(published)], sent[x] == contents[x])


if __name__ == "__main__":
    basis()
    rounding()
    memory()
