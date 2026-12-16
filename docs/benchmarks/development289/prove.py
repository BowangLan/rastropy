"""Model local proof obligations for the lens cache and the two-lane reduction."""

import z3 as z

from docs.benchmarks.development285.prove import show


def offsets():
    n, i, j, c, d = z.Ints("n i j c d")
    limits = [128 <= n, n <= 2**22, 0 <= i, i < n, 0 <= c, c < 2]
    for name, index, other in (
        ("sample", c * n + i, d * n + j),
        ("whitened", 2 * i + c, 2 * j + d),
    ):
        show(
            name + " within byte span",
            limits,
            z.And(0 <= 8 * index, 8 * index + 7 < 16 * n, 16 * n <= 2**26),
        )
        show(
            name + " distinct elements",
            [*limits, 0 <= j, j < n, 0 <= d, d < 2],
            (index == other) == z.And(i == j, c == d),
        )
    k, q, w = z.Ints("offset row lane")
    show(
        "Complete pairs in a C-order row",
        [*limits, 0 <= k, k < 2 * n],
        z.And(0 <= k / 2, k / 2 < n, 2 * (k / 2) + k % 2 == k, 0 <= k % 2, k % 2 < 2),
    )
    show(
        "Equal key lengths imply equal shapes",
        [128 <= q, q <= 2**22, *limits, 16 * n == 16 * q],
        q == n,
    )
    show(
        "Every sample byte is within the snapshot",
        [*limits, 0 <= w, w < 8],
        z.And(0 <= 8 * (c * n + i) + w, 8 * (c * n + i) + w < 16 * n),
    )
    offset = z.Int("byte_in_snapshot")
    element = offset / 8
    lane = z.If(element < n, 0, 1)
    row = z.If(element < n, element, element - n)
    show(
        "Every snapshot byte belongs to a sample",
        [*limits, 0 <= offset, offset < 16 * n],
        z.And(0 <= row, row < n, 8 * (lane * n + row) + offset % 8 == offset),
    )


def cache():
    data = z.DeclareSort("Data")
    matrix = z.DeclareSort("Factor")
    result = z.DeclareSort("Solution")
    solve = z.Function("same_runtime_solve", matrix, data, result)
    a, b = z.Consts("a b", matrix)
    x, y = z.Consts("x y", data)
    show("Reuse a deterministic solve", [a == b, x == y], solve(a, x) == solve(b, y))
    show(
        "An edit to either key rules out a hit",
        [z.Or(a != b, x != y)],
        z.Not(z.And(a == b, x == y)),
    )
    sizes = z.Ints("n0 n1 n2 n3")
    n = z.Int("insert")
    cap = 2**22
    for count in range(5):
        rows = sizes[:count]
        domain = [128 <= n, n <= cap, sum(rows) <= cap, *[k >= 128 for k in rows]]
        # pop the reused slot, if any, before applying these obligations
        for dropped in range(count + 1):
            after = count - dropped + 1
            cost = sum(rows[dropped:]) + n
            if after > 4:
                continue
            show(
                f"Admission {count} slots after {dropped} evictions",
                [*domain, cost <= cap],
                z.And(after <= 4, 32 * cost + 32 * after <= 2**27 + 128),
            )
        evict = z.Or(count >= 4, n + sum(rows) > cap)
        if count:
            show(
                f"Eviction makes progress for {count} slots",
                [*domain, evict],
                z.And(0 <= sum(rows[1:]), sum(rows[1:]) < sum(rows), count - 1 < count),
            )
        else:
            show("Empty cache accepts every eligible input", domain, z.Not(evict))


def arithmetic():
    # Products are rounded binary64 values. Adding +0 to a finite,
    # nonnegative square (including positive zero) cannot change its bits.
    t = z.Float64()
    a, b = z.FPs("square0 square1", t)
    domain = [z.Not(z.fpIsNaN(v)) for v in (a, b)]
    domain.extend([z.Not(z.fpIsNegative(a)), z.Not(z.fpIsInf(a))])
    first = z.fpAdd(z.RNE(), z.fpPlusZero(t), a)
    show("First rounded square", domain, first == a)
    show("Same two-lane sum", domain, z.fpAdd(z.RNE(), first, b) == z.fpAdd(z.RNE(), a, b))
    # Treat exp and the common rounded operations as shared functions.
    # This implication requires equal transcendental results.
    exp = z.Function("same_exp", t, t)
    u, v, h, w = z.FPs("current previous norm weight", t)
    r = z.fpAdd(z.RNE(), a, b)
    s = z.fpAdd(z.RNE(), first, b)

    def update(total, r2):
        k = z.fpMul(z.RNE(), exp(z.fpDiv(z.RNE(), z.fpNeg(r2), z.FPVal(2, t))), h)
        return z.fpAdd(z.RNE(), total, z.fpMul(z.RNE(), w, k))

    show(
        "Induction step for an ordered accumulation", [u == v, r == s], update(u, r) == update(v, s)
    )


if __name__ == "__main__":
    offsets()
    cache()
    arithmetic()
