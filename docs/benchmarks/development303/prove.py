"""Exact integer search obligations, assuming identical comparison signs."""

import z3 as z

from docs.benchmarks.development281.prove import prove


def main():
    lo, hi, n, boundary = z.Ints("lo hi n boundary")
    domain = [0 <= lo, lo < hi, hi <= n, n < 2**63]
    mid = lo + (hi - lo) / 2
    prove(
        "probe equivalence, bounds and machine arithmetic",
        domain,
        z.And(lo <= mid, mid < hi, mid == (lo + hi) / 2, mid + 1 <= n, 0 < hi - lo),
    )
    # The symbolic comparison sign may be different in every step.
    sign = z.Int("sign")
    right = z.Bool("right")
    advance = z.Or(sign > 0, z.And(sign == 0, right))
    rlo, rhi = z.If(advance, mid + 1, lo), z.If(advance, hi, mid)
    # Astropy first tests >, then <, then the direction for a tie.
    ref_lo = z.If(sign > 0, mid + 1, z.If(sign < 0, lo, z.If(right, mid + 1, lo)))
    ref_hi = z.If(sign > 0, hi, z.If(sign < 0, mid, z.If(right, hi, mid)))
    prove(
        "identical transition and strict progress",
        domain,
        z.And(ref_lo == rlo, ref_hi == rhi, lo <= rlo, rlo <= rhi, rhi <= hi, rhi - rlo < hi - lo),
    )
    prove(
        "partition invariant for ordered comparisons",
        [*domain, lo <= boundary, boundary <= hi, advance == (mid < boundary)],
        z.And(rlo <= boundary, boundary <= rhi),
    )
    a, b, i, label = z.Ints("a b i label")
    prove(
        "duplicate expansion and inclusive row tie breaks",
        [0 <= a, a < b, b <= n, 0 <= i, i < b - a, 0 <= label, label < n],
        z.And(a <= a + i, a + i < b, a + (b - a - 1) == b - 1, z.Not(label < 0), label < n),
    )
    # Real variables denote already-rounded finite parts. The stable tie
    # breaker is the original position, so no distinct input keys are needed.
    x, y, z1, x2, y2, z2 = z.Reals("x y z1 x2 y2 z2")

    def le(p, q, r, s):
        return z.Or(p < r, z.And(p == r, q <= s))

    prove(
        "transitivity of rounded high and residual keys",
        [le(x, x2, y, y2), le(y, y2, z1, z2)],
        le(x, x2, z1, z2),
    )
    prove(
        "identity preserves stable order",
        [le(x, x2, y, y2), lo < hi],
        z.Or(x < y, z.And(x == y, x2 < y2), z.And(x == y, x2 == y2, lo < hi)),
    )


if __name__ == "__main__":
    main()
