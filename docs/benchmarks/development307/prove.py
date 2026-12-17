"""Check rotation algebra, indices and ideal wrap ranges outside the native code."""

import z3 as z

from docs.benchmarks.development279.prove import chunks, prove


def buffers():
    n, k, i, h, j = z.Ints("n k i h j")
    limits = [1 <= n, n <= 2**26]
    prove("two rotation layouts cannot collide", limits, 4 * n != 9)
    point = [*limits, 0 <= i, i < n, 0 <= k, k < 4]
    prove(
        "axis access and byte span",
        point,
        z.And(0 <= n * k + i, 8 * (n * k + i + 1) <= 32 * n, 32 * n <= 2**31),
    )
    prove(
        "four columns keep positions distinct",
        [*point, 0 <= j, j < n, 0 <= h, h < 4, n * k + i == n * h + j],
        z.And(i == j, k == h),
    )
    outer, inner = z.Ints("outer inner")
    for dim, cond in (("singleton", inner == 1), ("ordinary", inner > 1)):
        prove(
            dim + " trailing axis",
            [outer >= 1, cond, 0 <= i, i < outer, 0 <= j, j < inner],
            z.And(i * inner + j >= 0, i * inner + j < outer * inner),
        )


def rotation():
    s, c, t, d, x, y, w = z.Reals("sinlon coslon sinlat coslat x y z")
    yrot = [[d, 0, -t], [0, 1, 0], [t, 0, d]]
    zrot = [[c, s, 0], [-s, c, 0], [0, 0, 1]]
    expected = [[d * c, d * s, -t], [-s, c, 0], [t * c, t * s, d]]
    product = [
        [sum(a * b for a, b in zip(row, col, strict=True)) for col in zip(*zrot, strict=True)]
        for row in yrot
    ]
    unit = [s * s + c * c == 1, t * t + d * d == 1]
    prove(
        "sparse angle matrix",
        [],
        z.And(*[product[i][j] == expected[i][j] for i in range(3) for j in range(3)]),
    )
    prove(
        "origin becomes forward axis",
        unit,
        z.And(
            *[
                sum(a * b for a, b in zip(row, [d * c, d * s, -t], strict=True)) == goal
                for row, goal in zip(expected, (1, 0, 0), strict=True)
            ]
        ),
    )
    p, q, r = [sum(a * b for a, b in zip(row, [x, y, w], strict=True)) for row in expected]
    # Polynomial certificate. The correction vanishes for unit trig pairs.
    correction = (d * d + t * t - 1) * ((c * x + s * y) ** 2 + w * w) + (s * s + c * c - 1) * (
        x * x + y * y
    )
    prove("norm certificate", [], p * p + q * q + r * r == x * x + y * y + w * w + correction)


def angles():
    a, period = z.Reals("longitude period")
    first = z.If(a < 0, a + period, a)
    second = z.If(first >= period / 2, first - period, first)
    domain = [period > 0, -period / 2 <= a, a <= period / 2]
    prove("positive longitude convention", domain, z.And(0 <= first, first < period))
    prove("signed longitude convention", domain, z.And(-period / 2 <= second, second < period / 2))
    prove(
        "antipode maps to lower endpoint", domain, second == z.If(a == period / 2, -period / 2, a)
    )


if __name__ == "__main__":
    chunks()
    buffers()
    rotation()
    angles()
