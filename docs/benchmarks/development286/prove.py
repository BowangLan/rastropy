"""Machine-checked obligations for tiling and the reverse-check predicate."""

import z3 as z

from docs.benchmarks.development285.prove import show

BLOCK = 32768


def coverage():
    n, k, j, i = z.Ints("n k j i")
    domain = [65536 <= n, n <= 2**24, 0 <= i, i < n]
    last = (n - 1) / BLOCK
    count = last + 1
    start = k * BLOCK
    size = z.If(n - start >= BLOCK, BLOCK, n - start)
    in_block = [0 <= k, k < count]
    show("Block count", domain, z.And(count >= 2, count <= 512))
    show(
        "Nonempty final block",
        domain + in_block,
        z.And(1 <= size, size <= BLOCK, start + size <= n),
    )
    show("Last block ends at N", domain + [k == last], start + size == n)
    show("Interior blocks are full", domain + in_block + [k < last], size == BLOCK)
    show("Coverage", domain + [k == i / BLOCK], z.And(*in_block, start <= i, i < start + size))
    show(
        "Unique block",
        domain + in_block + [start <= i, i < start + size, j * BLOCK <= i, i < (j + 1) * BLOCK],
        j == k,
    )
    show("No overlap between rows", domain + [i < j, j < n], 2 * i + 1 < 2 * j)
    show(
        "Block and output offsets",
        domain + in_block + [start <= i, i < start + size],
        z.And((i - start) * 16 + 15 < BLOCK * 16, i * 16 + 15 < 2**28),
    )
    show("Single-row tail reachable", domain + [n == 65537, k == last], size == 1)


def reverse_check():
    dx, dy = z.FPs("dx dy", z.Float64())
    one = z.FPVal(1, z.Float64())
    finite = [z.Not(z.fpIsNaN(d)) for d in [dx, dy]] + [z.Not(z.fpIsInf(d)) for d in [dx, dy]]
    reset = z.Or(z.fpGT(z.fpAbs(dx), one), z.fpGT(z.fpAbs(dy), one))
    stay = z.And(*(z.And(z.fpGEQ(d, -one), z.fpLEQ(d, one)) for d in [dx, dy]))
    show("Finite reset predicate", finite, z.Not(reset) == stay)
    show("Strict threshold", finite + [z.fpEQ(dx, -one), z.fpEQ(dy, one)], z.Not(reset))
    first, rest = z.Bools("first rest")
    show("Two-block reduction", [], z.And(z.Not(first), z.Not(rest)) == z.Not(z.Or(first, rest)))


if __name__ == "__main__":
    coverage()
    reverse_check()
