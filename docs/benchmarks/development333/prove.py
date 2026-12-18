"""Small arithmetic and alias-independent obligations for a shared spectrum."""

import z3 as z

from docs.benchmarks.development285.prove import show


def main():
    obs, m, n, i, j, k = z.Ints("obs m n i j k")
    domain = [
        obs >= 2,
        obs <= 1024,
        m >= 1,
        m <= 2**20,
        n >= 1,
        n <= 2**20,
        i >= 0,
        i < obs,
        j >= 0,
        j < m,
        k >= 0,
        k < n,
    ]
    show(
        "Observation, exposure and matrix offsets",
        domain,
        z.And(i * m + j < obs * m, j * n + k < m * n, m * n <= 2**40, i * n + k < obs * n),
    )
    # An induction step for the ordered matrix product. Input equality and
    # the previous accumulator equality are the inductive hypotheses.
    a, b, c, d = z.Reals("a b c d")
    expose, weight = z.Reals("expose weight")
    show(
        "The same integral preserves each ordered response term",
        [a == b, c == d],
        c + a * expose * weight == d + b * expose * weight,
    )
    # Cache entry either comes from the previous matching complete key or
    # is computed at the current key. Treat the pure integral as uninterpreted.
    integral = z.Function("integral", z.IntSort(), z.IntSort())
    key, previous, stored = z.Ints("key previous stored")
    show(
        "Last-key reuse for a fixed grid and pure spectral integral",
        [stored == integral(previous)],
        z.If(key == previous, stored, integral(key)) == integral(key),
    )
    # One off-diagonal covariance entry is cleared iff a non-close diagonal
    # belongs to either of its two indices. Other rows cannot affect it.
    row, col, index = z.Ints("row col index")
    dirty_r, dirty_c, changed = z.Bools("dirty_r dirty_c changed")
    lost = z.Or(dirty_r, dirty_c)
    cleared = z.And(changed, z.Or(index == row, index == col))
    now = z.If(cleared, 0, z.If(lost, 0, a))
    next_r = z.Or(dirty_r, z.And(changed, index == row))
    next_c = z.Or(dirty_c, z.And(changed, index == col))
    show(
        "Covariance correlations after one diagonal update",
        [row != col],
        now == z.If(z.Or(next_r, next_c), 0, a),
    )
    # With the same order, adding identical terms preserves the sum.
    plus = z.Function("plus", z.IntSort(), z.IntSort(), z.IntSort())
    lhs, rhs, u, v = z.Ints("lhs rhs u v")
    show(
        "Step of the ordered joint statistic reduction",
        [lhs == rhs, u == v],
        plus(lhs, u) == plus(rhs, v),
    )


if __name__ == "__main__":
    main()
