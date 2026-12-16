"""Z3 obligations for the mathematical palette algorithm, independent of Rust."""

import z3 as z

from docs.benchmarks.development285.prove import show


def compression():
    a, b, lower, shift = z.BitVecs("a b lower shift", 64)
    x, y = [z.fpBVToFP(v, z.Float64()) for v in (a, b)]

    def order(v):
        return v ^ ((v >> 63) | (1 << 63))

    finite = [z.Not(z.fpIsNaN(t)) for t in (x, y)] + [z.Not(z.fpIsInf(t)) for t in (x, y)]
    show("Strict float order", finite + [z.fpLT(x, y)], z.ULT(order(a), order(b)))
    show(
        "Unique equality representation",
        finite + [z.fpEQ(x, y), a != 1 << 63, b != 1 << 63],
        a == b,
    )
    show(
        "Common shift preserves weak order",
        [z.ULE(a, b), z.ULE(shift, 63)],
        z.ULE(z.LShR(a, shift), z.LShR(b, shift)),
    )

    def bucket(value):
        d = z.If(z.ULT(value, lower), z.BitVecVal(0, 64), value - lower)
        return z.If(z.UGT(d, 65535), z.BitVecVal(65535, 64), d)

    show("Saturation preserves weak order", [z.ULE(a, b)], z.ULE(bucket(a), bucket(b)))
    last, gap = z.Bools("last gap")
    code = z.Int("code")
    new = code + z.If(z.And(last, gap), 0, 1)
    show("Ordered gap merge", [code >= 0], z.And(new >= code, (new == code) == z.And(last, gap)))
    count = z.Int("count")
    show("Final cutoff rejects every bucket", [1 <= count, count <= 2**24], count < 2**25)


def selection():
    rank, before, left, inclusive = z.Ints("rank before left inclusive")
    prefix = [0 <= before, before <= rank, rank < 225, 0 <= left, left <= inclusive]
    show("Residual rank", prefix, z.And(0 <= rank - before, rank - before < 225))
    show(
        "Fine selection",
        prefix,
        z.And(left <= rank - before, rank - before < inclusive)
        == z.And(before + left <= rank, rank < before + inclusive),
    )
    # Apply to each pixel, then sum both indicator functions for each cut.
    x, y, cx, cy = z.Ints("x y cx cy")
    show(
        "Unique inverse preserves both rank cuts",
        [z.Implies(x <= y, cx <= cy), z.Implies(y <= x, cy <= cx), z.Implies(cx == cy, x == y)],
        z.And((x < y) == (cx < cy), (x <= y) == (cx <= cy)),
    )
    v, k = z.BitVecs("v k", 8)
    show("Unsigned strict threshold", [], ((v ^ 128) > (k ^ 128)) == z.UGT(v, k))
    # An outgoing column contains at most n entries. The remainder
    # consists of at most n-1 columns, each with at most n entries.
    w, old, entering, n = z.Ints("w old entering n")
    show(
        "Column update",
        [
            3 <= n,
            n <= 15,
            0 <= old,
            old <= n,
            old <= w,
            0 <= entering,
            entering <= n,
            w - old <= (n - 1) * n,
        ],
        z.And(w <= 225, 0 <= w - old, 0 <= w - old + entering, w - old + entering <= 225),
    )
    show("Vertical temporary", [0 <= w, w <= 15, 0 <= entering, entering <= 1], w + entering <= 16)
    g, i = z.Ints("g i")
    show(
        "All groups and lanes",
        [0 <= i, i < 2048, g == i / 32],
        z.And(g >= 0, g < 64, 0 <= i % 32, i % 32 < 32, 32 * g + i % 32 == i),
    )
    show(
        "Two cumulative masks",
        [0 <= i, i < 32, 0 <= g, g < 64],
        z.And(
            (i >= z.If(g > 32, 32, g)) == (i >= g), (i >= z.If(g < 32, 0, g - 32)) == (i + 32 >= g)
        ),
    )


def borders():
    d, u = z.Ints("d u")
    r = z.If(u < 2 * d - 1 - u, u, 2 * d - 1 - u)
    show("Reflected coordinate", [d >= 1, 0 <= u, u < 2 * d], z.And(0 <= r, r < d))
    n, x, width, cols = z.Ints("n x width cols")
    show(
        "Short final stripe",
        [3 <= n, n <= 15, width >= 1, cols == z.If(width < 64, width, 64), 0 <= x, x < cols],
        z.And(x + n <= cols + n - 1, cols + n - 1 <= 78, x + n - 1 < 64 + n - 1),
    )
    y, j, radius = z.Ints("y j radius")
    show(
        "Outgoing row matches prior insertion",
        [1 <= radius, radius <= 7, n == 2 * radius + 1, j == y + n - 1],
        j - n - radius == y - 1 - radius,
    )


if __name__ == "__main__":
    compression()
    selection()
    borders()
