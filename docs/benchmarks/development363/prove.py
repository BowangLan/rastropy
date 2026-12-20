"""Layout, wrapping and geodetic normal lemmas, separate from the native build."""

import z3 as z

from docs.benchmarks.development279.prove import prove


def broadcast():
    n, size, i, k, j, t = z.Ints("n size i k j t")
    bounds = [1 <= n, n <= 2**24, 0 <= i, i < n, 0 <= k, k < 3]
    address = 3 * i + k
    source = z.If(size == 1, 0, i)
    prove(
        "A scalar or singleton can serve any row of the output",
        [*bounds, z.Or(size == 1, size == n)],
        z.And(0 <= source, source < size),
    )
    prove(
        "Every component fits within the owned buffer",
        bounds,
        z.And(0 <= 8 * address, 8 * address + 8 <= 24 * n, 24 * n < 2**31),
    )
    prove(
        "The three-component write and the structured view agree",
        bounds,
        8 * address == i * 24 + 8 * k,
    )
    prove(
        "No two components overlap",
        [*bounds, 0 <= j, j < n, 0 <= t, t < 3, 3 * j + t == address],
        z.And(i == j, k == t),
    )
    prove(
        "Each slot is covered",
        [1 <= n, n <= 2**24, 0 <= t, t < 3 * n],
        z.And(0 <= t / 3, t / 3 < n, 0 <= t % 3, t % 3 < 3, 3 * (t / 3) + t % 3 == t),
    )


def real_geometry():
    q, c, s = z.Reals("q c s")
    # Actual symbols are q=(1-f)^2, c=cos(latitude), s=sin(latitude).
    domain = [0 < q, q <= 1, c * c + s * s == 1]
    d = c * c + q * s * s
    prove("The squared denominator is positive", domain, z.And(q <= d, d <= 1))
    prove("Normal-radius identities agree over the reals", domain, d == 1 - (1 - q) * s * s)
    # At zero height use N² d = a². Scaling z by q gives a point
    # on the ellipsoid with squared polar radius q a².
    u, v, r, a = z.Reals("u v r a")
    prove(
        "Zero-height coordinates lie on the reference ellipsoid",
        [*domain, u * u + v * v == 1, r > 0, a > 0, r * r * d == a * a],
        (r * c * u) ** 2 + (r * c * v) ** 2 + r**2 * q * s**2 == a**2,
    )


def grid():
    # From 180 through 360 degrees binary64 values have exponents 7
    # or 8 and are multiples of 2^-45 degrees. An exact difference
    # with 360 fits the 53-bit significand even at the exponent change.
    i = z.Int("unsigned_longitude_on_grid")
    scale = 2**45
    half = 180 * scale
    turn = 360 * scale
    interval = [half <= i, i <= turn, z.Implies(i >= 256 * scale, i % 2 == 0)]
    prove(
        "Subtracting a turn leaves an exactly representable magnitude",
        interval,
        z.And(0 <= turn - i, turn - i < 2**53, turn - (turn - i) == i),
    )
    # In the positive inner quadrant the only nonzero rounding tie
    # that can cross the wrap boundary is 180 - 2^-45. At 360 the
    # grid spacing below the boundary is 2^-44.
    j = z.Int("below_half")
    prove(
        "Only the predecessor can round up to the outer threshold",
        [128 * scale <= j, j < half],
        (j + half >= turn - 1) == (j == half - 1),
    )


def longitude():
    # Model the two quotient choices on the above grid. In (-180,0),
    # the shared binary64 sum x+360 may round to 360. Model the sum
    # nondeterministically in [180,360], using the SAME value in both paths.
    x, rounded = z.Reals("longitude rounded")
    base = [-360 <= x, x <= 360, 180 <= rounded, rounded <= 360]
    tie = x == 180 - z.RealVal(1) / 2**45
    raw = z.If(x < -180, x + 360, z.If(z.Or(x >= 180, tie), x - 360, x))
    upper = z.If(raw >= 180, raw - 360, raw)
    first = z.If(upper < -180, upper + 360, upper)
    second_pass = z.Or(z.And(x >= -180, x < 0), z.And(x >= 180, x < 360))
    prove(
        "The batch predicate detects exactly the negative intermediate values",
        base,
        (first < 0) == second_pass,
    )
    ref_sum = z.If(z.And(x >= -180, x < 0), rounded, first + 360)
    second = z.If(first < 0, ref_sum, first)
    ref = z.If(second >= 360, second - 360, second)
    one_sum = z.If(x < -180, x + 360, rounded)
    combined = z.If(x < 0, z.If(one_sum == 360, 0, one_sum), z.If(x == 360, 0, x))
    prove(
        "The shortened wrap computes the same magnitude",
        base,
        z.And(combined == ref, 0 <= combined, combined < 360),
    )


def binary64():
    # Explicit IEEE arithmetic at the half-turn tie and both zeroes.
    # Away from the tie, use monotonicity and the preceding grid result.
    fp = z.Float64()
    rnd = z.RNE()
    half = z.FPVal(180, fp)
    turn = z.FPVal(360, fp)
    previous = z.FPVal(float.fromhex("0x1.67fffffffffffp+7"), fp)
    prior = z.FPVal(float.fromhex("0x1.67ffffffffffep+7"), fp)
    first = z.fpSub(rnd, previous, turn)
    prove(
        "Nearest-even at 180 degrees and correction in the first pass",
        [],
        z.And(
            z.fpEQ(z.fpAdd(rnd, previous, half), turn),
            z.fpLT(z.fpAdd(rnd, prior, half), turn),
            z.fpLT(first, z.fpNeg(half)),
            z.fpEQ(z.fpAdd(rnd, first, turn), previous),
        ),
    )
    negative, wrap = z.Bools("negative_zero second_pass")
    plus = z.fpPlusZero(fp)
    x = z.If(negative, z.fpMinusZero(fp), plus)
    # The first quotient at zero is +0. For an active second pass
    # assume floor division of signed zero by +360 keeps the sign.
    after_first = z.fpSub(rnd, x, plus)
    out = z.If(wrap, z.fpSub(rnd, after_first, after_first), after_first)
    candidate = z.If(wrap, plus, x)
    prove(
        "The two zero signs match even when another value triggers wrapping",
        [],
        z.fpToIEEEBV(out) == z.fpToIEEEBV(candidate),
    )


if __name__ == "__main__":
    broadcast()
    real_geometry()
    grid()
    longitude()
    binary64()
