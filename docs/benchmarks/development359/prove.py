"""Proof obligations for processing multiple deletions in a SIMD register."""

import z3 as z

from docs.benchmarks.development279.prove import prove
from docs.benchmarks.development309.prove import source


def packet(w):
    m, i, k, j, b, r = z.Ints("shortened packet lane slot block output")
    base = [1 <= m, m < 65536, i >= 0, i <= m, i % w == 0, k >= 0, k < w, j >= 0, j < m]
    active = [*base, i + k <= m]
    pos = source(j, i + k)
    mid = m / 16 * 8
    split = [*base, m > 128]

    def check(name, conditions, claim):
        prove(f"W={w}: {name}", conditions, claim)

    check(
        "each deletion has one packet and lane",
        [*active, r == i + k, b >= 0, b * w <= r, r < (b + 1) * w],
        z.And(i == b * w, k == r % w, r / w == b),
    )
    check(
        "every output is reached",
        [*base, 0 <= r, r <= m],
        z.And(0 <= r / w, r / w <= m / w, r / w * w + r % w == r, r % w < w),
    )
    check(
        "the copied prefix includes all and only live lanes",
        base,
        (k < z.If(m + 1 - i < w, m + 1 - i, w)) == (i + k <= m),
    )
    check("all slot reads fit including padded lanes", base, z.And(0 <= pos, pos <= m))
    check("only omitted source is skipped", active, pos != i + k)
    check("common unshifted prefix", [*base, j < i], pos == j)
    check("common shifted suffix", [*base, j >= i + w - 1], pos == j + 1)
    check(
        "the shortened tree splits at a packet boundary",
        split,
        z.And(mid == (m / 2) / 8 * 8, mid % w == 0, 0 < mid, mid < m),
    )
    check(
        "left packet and fixed right sibling",
        [*split, i < mid],
        z.And(i + k < mid, z.If(j < mid, pos <= mid, pos == j + 1)),
    )
    check(
        "fixed left sibling and reindexed right packet",
        [*split, i >= mid],
        z.And(
            (i - mid) % w == 0,
            0 <= i - mid,
            i - mid <= m - mid,
            z.If(j < mid, pos == j, pos == mid + source(j - mid, i - mid + k)),
        ),
    )
    end = m / 8 * 8
    check(
        "the leaf loop and tail cover each slot once",
        [*base, m <= 128],
        z.And(
            end == m - m % 8,
            z.Xor(z.And(j / 8 < m / 8, j == 8 * (j / 8) + j % 8), z.And(j >= end, j < m)),
        ),
    )


def zero():
    fmt = z.Float64()
    a = z.FP("first_square", fmt)
    positive_zero = z.FPVal(0.0, fmt)
    prove(
        "initializing a running sum with +0 leaves the first square unchanged",
        [z.Not(z.fpIsNaN(a)), z.Not(z.fpIsInf(a)), z.Not(z.fpIsNegative(a))],
        z.fpToIEEEBV(z.fpAdd(z.RNE(), positive_zero, a)) == z.fpToIEEEBV(a),
    )


if __name__ == "__main__":
    for width in (4, 8):
        packet(width)
    zero()
