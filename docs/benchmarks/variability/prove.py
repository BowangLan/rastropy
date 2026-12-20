"""Check the independent arithmetic and storage obligations for short visit series."""

import z3 as z


def prove(label, facts, claim):
    solver = z.Solver()
    solver.set(timeout=20_000)
    solver.add(*facts)
    if solver.check() != z.sat:
        raise AssertionError(f"vacuous or undecided assumptions for {label}")
    solver.add(z.Not(claim))
    if solver.check() != z.unsat:
        raise AssertionError(f"failed {label}")
    print("proved", label)


def visit_obligations():
    x = z.FP("x", z.Float64())
    pos = z.fpPlusZero(z.Float64())
    raw = z.fpToIEEEBV(x)
    updated = z.fpToIEEEBV(z.fpAdd(z.RNE(), x, pos))
    prove(
        "finite x + 0 preserves every bit except the sign of negative zero",
        [z.Not(z.fpIsNaN(x)), z.Not(z.fpIsInf(x))],
        updated == z.If(z.fpIsZero(x), z.BitVecVal(0, 64), raw),
    )

    n, left, right, i, j, u, v = z.Ints("n left right i j u v")
    prove(
        "accepted byte ranges cannot overlap, even for unrelated owners",
        [
            n >= 2,
            n <= 256,
            left >= 0,
            right >= 0,
            z.Abs(left - right) >= 8 * n,
            i >= 0,
            i < n,
            j >= 0,
            j < n,
            u >= 0,
            u < 8,
            v >= 0,
            v < 8,
        ],
        left + 8 * i + u != right + 8 * j + v,
    )
    prove(
        "every midpoint uses two available neighbors",
        [n >= 2, n <= 256, i > 0, i < n],
        z.And(i - 1 >= 0, i - 1 < n, i >= 0, i < n),
    )
    k = z.Int("k")
    # k internal boundaries plus the two endpoints require k+2 slots.
    # The stock backward fill leaves only N slots, then forces index 0.
    prove(
        "the N-slot truncation loses precisely one boundary for all singletons",
        [n >= 2, k >= 0, k < n],
        z.And(
            z.If(k + 2 <= n, k + 2, n) == 1 + z.If(k + 1 <= n - 1, k + 1, n - 1),
            (k + 2 > n) == (k == n - 1),
        ),
    )

    s, y = z.Reals("s y")
    q = z.RealVal
    prove(
        "real coefficients have margin inside the native numeric bounds",
        [s >= q("1/1000000000000"), s <= 10**12, z.Abs(y) <= 10**12],
        z.And(s * s > 0, s * s < 10**30, s * s * 10**30 > 1, z.Abs(y) < (s * s) * 10**40),
    )


if __name__ == "__main__":
    visit_obligations()
