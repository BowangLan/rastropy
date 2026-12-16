"""Local obligations for Reproject clipping, addressing and signed zeros."""

import z3 as z

from docs.benchmarks.development285.prove import show


def coordinates():
    x = z.Real("x")
    n = z.Int("n")
    lo, hi = -z.RealVal("0.5"), n - z.RealVal("0.5")
    size = [2 <= n, n <= 2**23]
    # Reproject _clip_coords, then constant mode in SciPy, then the reset.
    left = z.If(z.And(x < 0, x >= lo), 0, x)
    original = z.If(z.And(left < hi, left >= n - 1), n - 1, left)
    reset = z.Or(original < lo, original > hi)
    active = z.And(original >= 0, original <= n - 1, z.Not(reset))
    in_bounds = z.And(lo <= x, x < hi)
    clamped = z.If(x < 0, 0, z.If(x > n - 1, n - 1, x))
    show("Same half-open domain", size, active == in_bounds)
    show("Included lower edge", size + [x == lo], z.And(active, original == 0))
    show("Excluded upper edge", size + [x == hi], z.Not(active))
    show("Same clipped position", size + [active], original == clamped)
    # A single chunk spans the complete detector, with no offset.
    included = z.And(0 <= original, original < n)
    show("Every omitted chunk point reset", size + [z.Not(included)], reset)
    show("Every active point included", size + [active], included)
    i = z.ToInt(clamped)
    j = z.If(i == n - 1, n - 2, i + 1)
    show("Linear taps", size + [active], z.And(0 <= i, i < n, 0 <= j, j < n))
    show("Reflection", size + [active, i == n - 1], z.And(j == n - 2, clamped == i))
    # Rounding to nearest is monotone. Both ends of [0.5,n-0.5]
    # are exactly representable. An arbitrary rounded value in this
    # interval must still index a real pixel.
    r = z.Real("rounded")
    show(
        "Exact nearest argument",
        size + [active],
        z.And(clamped + z.RealVal("0.5") >= -lo, clamped + z.RealVal("0.5") <= hi),
    )
    show(
        "Rounded nearest index", size + [r >= -lo, r <= hi], z.And(0 <= z.ToInt(r), z.ToInt(r) < n)
    )


def addresses():
    width, height, row, column = z.Ints("width height row column")
    plane = [
        width >= 2,
        height >= 2,
        width * height <= 2**24,
        row >= 0,
        row < height,
        column >= 0,
        column < width,
    ]
    index = row * width + column
    show("Image address", plane, z.And(0 <= index, index < width * height))
    for size in (4, 8):
        show(f"{size}-byte load", plane, (index + 1) * size <= 2**27)
    m, k = z.Ints("m k")
    show(
        "Both coordinate planes",
        [1 <= m, m <= 2**24, 0 <= k, k < m],
        z.And(k < m + k, m + k < 2 * m, (m + k + 1) * 8 <= 2**28),
    )


def zeros():
    fp = z.Float64()
    zero = z.fpPlusZero(fp)
    neg = z.fpMinusZero(fp)
    show("Nearest zero sign", [], z.fpAdd(z.RNE(), zero, neg) == zero)
    show("Copy is observably different", [], z.fpToIEEEBV(neg) != z.fpToIEEEBV(zero))
    x = z.FPVal(2.0**-55, fp)
    one = z.FPVal(1.0, fp)
    w1 = z.fpSub(z.RNE(), one, z.fpSub(z.RNE(), one, x))
    show("Second weight cannot be replaced by fraction", [], w1 != x)


if __name__ == "__main__":
    coordinates()
    addresses()
    zeros()
