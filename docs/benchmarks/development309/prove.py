"""Integer invariants for implicit deletion rows and median selection."""

import z3 as z

from docs.benchmarks.development279.prove import prove


def source(slot, skip):
    return z.If(slot < skip, slot, slot + 1)


def tree():
    m, i, j = z.Ints("m deleted slot")
    base = [1 <= m, m < 2**24, 0 <= i, i <= m, 0 <= j, j < m]
    pos = source(j, i)
    prove(
        "mapped slot fits the source and avoids the omission",
        base,
        z.And(0 <= pos, pos <= m, pos != i, 8 * pos + 8 <= 2**27),
    )
    prove("the final deletion is an unshifted prefix", [*base, i == m], pos == j)
    prove("the first deletion is the shifted suffix", [*base, i == 0], pos == j + 1)
    prove(
        "advancing the omission overwrites one slot",
        [*base, i < m],
        source(j, i + 1) == z.If(j == i, i, pos),
    )
    prove("leaf workspace", [*base, m <= 128, i < m], z.And(j < 128, i < 128))
    mid = (m / 2) / 8 * 8
    split = [*base, m > 128]
    prove(
        "split is positive and each subproblem shrinks",
        split,
        z.And(0 < mid, mid < m, mid % 8 == 0, mid <= m / 2, m / 2 - mid < 8),
    )
    prove(
        "left deletion keeps shortened left and shifted right",
        [*split, i < mid],
        z.If(j < mid, z.And(pos == source(j, i), pos <= mid), pos == j + 1),
    )
    prove(
        "right deletion keeps unshifted left and shortened right",
        [*split, i >= mid, i < m],
        z.If(j < mid, pos == j, z.And(pos == mid + source(j - mid, i - mid), pos <= m)),
    )
    prove(
        "two child outputs cover every requested deletion once",
        [*split, i < m],
        z.Xor(z.And(0 <= i, i < mid), z.And(0 <= i - mid, i - mid < m - mid)),
    )
    prove("working allocation is linear", base, (m + 1) * 8 + 2 * m * 8 <= 3 * 2**27)
    prove(
        "all variance rows have a positive denominator",
        [*base, m < 65536],
        z.And(m > 0, m * (m + 1) < 2**32),
    )


def ranks():
    # A deletion of a tied value can be assigned any rank in its run.
    # For equality choose rank k, so the argument never requires stable sort.
    k, i = z.Ints("k deleted_rank")
    for odd in (False, True):
        n = 2 * k + int(odd)
        base = [k >= 1, n <= 2**24, 0 <= i, i < n]
        median_slots = [k - 1, k] if odd else [k - 1]
        for j, slot in enumerate(median_slots):
            index = source(slot, i)
            expected = z.If(i < k, slot + 1, z.If(i > k, slot, 2 * slot - k + 1 if odd else k - 1))
            prove(
                f"central rank {j} after deletion from {'odd' if odd else 'even'} sample",
                base,
                z.And(index == expected, 0 <= index, index < n, index != i),
            )
    a, b = z.Reals("removed center")
    base = [k >= 1, i >= 0, i < 2 * k + 1, z.Implies(i <= k, a <= b), z.Implies(i >= k, a >= b)]
    prove("strictly smaller element has lower rank", [*base, a < b], i < k)
    prove("strictly larger element has higher rank", [*base, a > b], i > k)


if __name__ == "__main__":
    tree()
    ranks()
