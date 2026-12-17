"""Quantifier-free interval and reduction claims for the declared finite domains."""

import z3 as z

from docs.benchmarks.development281.prove import prove


def geometry():
    length, width, start, p = z.Ints("length width start pixel")
    end = start + width
    # start already includes binary64 subtraction and the rounding command.
    m = 2**30
    domain = [length >= 1, length <= m, width >= 1, width <= m, start >= -2 * m, start <= m]
    lo, hi = z.If(start < 0, 0, start), z.If(end > length, length, end)
    a = z.If(-start > 0, -start, 0)
    b = z.If(length - start < width, length - start, width)
    prove(
        "clipping and disjoint intervals",
        domain,
        z.And(
            (lo >= hi) == z.Or(end <= 0, start >= length),
            end < 2**63,
            length - start < 2**63,
            end > -(2**63),
            length - start > -(2**63),
        ),
    )
    overlap = [*domain, lo < hi]
    prove(
        "equal overlap widths, trim and strict conditions",
        overlap,
        z.And(
            0 <= lo,
            hi <= length,
            0 <= a,
            b <= width,
            a == lo - start,
            b == hi - start,
            b - a == hi - lo,
            hi - lo <= width,
            (hi - lo == width) == z.And(start >= 0, end <= length),
        ),
    )
    prove(
        "exact intersection of integer pixels",
        overlap,
        z.And(
            z.And(lo <= p, p < hi) == z.And(0 <= p, p < length, start <= p, p < end),
            z.And(lo <= p, p < hi) == z.And(a <= p - start, p - start < b),
            z.And(lo <= p, p < hi) == z.And(0 <= p - lo, p - lo < hi - lo),
        ),
    )
    prove(
        "row-major offset within allocated extent",
        [
            width > 0,
            width <= m,
            length > 0,
            length <= m,
            p >= 0,
            p < length,
            start >= 0,
            start < width,
        ],
        z.And(p * width + start >= 0, p * width + start < length * width, length * width <= 2**60),
    )


def lanes():
    side, i, j, k = z.Ints("side i j k")
    for s in (3, 5, 7, 9, 11):
        n = s * s
        prove(
            f"{s} by {s} square has one tail and unique lane assignment",
            [side == s, i >= 0, i < n - 1, 0 <= j, j < 8, k >= 0, 8 * k + j == i],
            z.And(
                side * side % 8 == 1,
                side * side <= 128,
                i % 8 == j,
                i / 8 == k,
                i / s < side,
                i % s < side,
                k < (n - 1) // 8,
            ),
        )
    n = z.Int("n")
    half = 8 * (n / 16)
    prove(
        "splitting a longer NumPy reduction terminates",
        [n >= 129, n <= 4096],
        z.And(half > 0, half < n, half % 8 == 0, half <= n / 2, n / 2 < half + 8),
    )
    prove(
        "scratch regions do not overlap",
        [n >= 1, n <= 4096, i >= 0, i < n, j >= 0, j < n],
        z.And(i < n + j, n + i < 2 * n + j, 2 * n + i < 3 * 4096),
    )


if __name__ == "__main__":
    geometry()
    lanes()
