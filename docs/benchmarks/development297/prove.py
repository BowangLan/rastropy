"""Finite partition and conditional arithmetic obligations for independent proposals."""

import z3 as z

from docs.benchmarks.development281.prove import prove


def partition():
    # Check every row of every legal dispatch size, including the truncated tail.
    cases = 0
    for n in range(1, 1025):
        for workers in range(1, 9):
            rows = (n + workers - 1) // workers
            parts = (n + rows - 1) // rows
            if not 1 <= parts <= workers or (parts == 1) != (n <= rows):
                raise AssertionError((workers, n))
            blocks = range(0, n, rows)
            actual = [
                k * rows + j for k, start in enumerate(blocks) for j in range(min(n - start, rows))
            ]
            if actual != list(range(n)) or len(blocks) != parts:
                raise AssertionError((workers, n))
            cases += 1
    print(cases, "finite partitions checked")


def bounds():
    n, rows, m, k, s, i, j = z.Ints("n rows m knots samples i j")
    domain = [
        1 <= n,
        n <= 1024,
        1 <= rows,
        rows <= n,
        1 <= m,
        m <= 32,
        17 <= k,
        k <= 4096,
        128 <= s,
        s <= 2**22,
        0 <= i,
        i < n,
        0 <= j,
        j < m,
    ]
    width = k + 4 * m
    # Product n*s is computed before applying the work cap. The supported
    # platform has 64-bit usize. Slice byte lengths must also fit isize.
    prove(
        "offsets and products",
        domain,
        z.And(
            1 <= width,
            width <= 4224,
            rows * width <= n * width,
            n * width * 8 < 2**63,
            i * width + k + 4 * j + 3 < n * width,
            2 * i + 1 < 2 * n,
            3 * j + 2 < 3 * m,
            n * s <= 2**32,
            2 * s * 8 < 2**63,
            2 * n * m <= 65536,
        ),
    )


def displacement():
    # With unit gamma, unit mass sheet and no external convergence, the
    # only nontrivial operation on distances doubles and halves a value.
    fp = z.Float64()
    e, fraction = z.BitVec("exponent", 11), z.BitVec("fraction", 52)

    # Biased exponents 2..2045 have normal neighbours on both sides.
    def word(exponent):
        return z.Concat(z.BitVecVal(0, 1), exponent, fraction)

    x = z.fpBVToFP(word(e), fp)
    domain = [z.UGE(e, 2), z.ULE(e, 2045)]
    for power in (0, 1):
        factor = z.FPVal(2**power, fp)
        for op, shift in [(z.fpMul, power), (z.fpDiv, -power)]:
            y = op(z.RNE(), x, factor)
            prove(f"{op.__name__} by {2**power}", domain, z.fpToIEEEBV(y) == word(e + shift))
    prove(
        "double then halve",
        [z.UGE(e, 2), z.ULE(e, 2044)],
        z.And(z.ULE(e + 1, 2045), z.UGE(e + 1, 2), word(e + 1 - 1) == word(e)),
    )


def prefix():
    # After i walkers, r accepted in order. Compare the next available
    # draw index and the destination of every term of walker i.
    i, r, m, j, draws = z.Ints("i r m j draws")
    accept = z.Bool("accept")
    domain = [0 <= r, r <= i, i < 1024, 1 <= m, m <= 32, 0 <= j, j < m, draws == 2 * r * m]
    after = z.If(accept, r + 1, r)
    prove(
        "draw index and packed rank induction",
        domain,
        z.And(
            0 <= after,
            after <= i + 1,
            draws + z.If(accept, 2 * m, 0) == 2 * after * m,
            z.Implies(
                accept, z.And(draws + 2 * j == 2 * (r * m + j), draws + 2 * j + 1 < 2 * after * m)
            ),
        ),
    )
    # The density is a pure function of an immutable sample, matrix,
    # *live* weight vector and whitened query. Sum in lens order only.
    bits = z.BitVecSort(64)
    query, packed, acc, partial = (z.Const(k, bits) for k in ("query", "packed", "acc", "partial"))
    score = z.Function("score_at_lens", z.IntSort(), bits, bits)
    add = z.Function("add_binary64", bits, bits, bits)
    prove(
        "ordered sum induction",
        [acc == partial, query == packed],
        add(acc, score(j, query)) == add(partial, score(j, packed)),
    )


if __name__ == "__main__":
    partition()
    bounds()
    displacement()
    prefix()
