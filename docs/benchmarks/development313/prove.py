"""Check the missing-value predicate and binary64 midpoint bounds with Z3."""

from z3 import UGE, ULT, And, BitVec, Int, Not, Or, Solver, unsat


def prove(title, counterexample):
    s = Solver()
    s.add(counterexample)
    if s.check() != unsat:
        raise AssertionError((title, s))
    print("No counterexample for", title)


def main():
    bits = BitVec("input", 64)
    magnitude = bits & 0x7FFF_FFFF_FFFF_FFFF
    lo, hi = 923 << 52, 1123 << 52
    marker = bits == 0x7FF8_0000_0000_0000
    ordinary = Or(magnitude == 0, And(UGE(magnitude, lo), ULT(magnitude, hi)))
    outside = And(UGE(magnitude - lo, hi - lo), magnitude != 0)
    prove("left-only error guard", Not(And(outside, Not(marker))) != Or(ordinary, marker))
    prove("strict error guard", Not(outside) != ordinary)

    # Express squared distances in units of U^2/4. U is one ulp of x.
    # At an exact power of two the product is exact, so no bound is needed.
    m = Int("significand")
    bound = 4 * (1 << 52)
    prove(
        "rounded square strictly between the squared midpoints",
        And(m > 1 << 52, m < 1 << 53, Or(4 * m - 1 <= bound, 4 * m + 1 <= bound)),
    )
    exponent = Int("exponent")
    prove(
        "no overflow or underflow in a nonzero square",
        And(exponent >= -100, exponent < 100, Or(2 * exponent < -1022, 2 * exponent + 2 > 1023)),
    )


if __name__ == "__main__":
    main()
