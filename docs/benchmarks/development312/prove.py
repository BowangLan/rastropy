"""Check integer enclosure and conservative rational bounds for skipped tails."""

from z3 import And, If, Ints, Not, Q, Reals, Solver, unsat


def prove(conclusion, *assumptions):
    solver = Solver()
    solver.set(timeout=10000)
    solver.add(*assumptions, Not(conclusion))
    if solver.check() != unsat:
        raise AssertionError(solver)


if __name__ == "__main__":
    n, i, first, last = Ints("n i first last")
    domain = And(4096 <= n, n <= 2**24, 0 <= i, i < n)
    start = 256 * first
    end = If(256 * (last + 1) < n, 256 * (last + 1), n)
    prove(
        And(0 <= start, start <= i, i < end, end <= n),
        domain,
        0 <= first,
        first <= i / 256,
        i / 256 <= last,
        last <= (n - 1) / 256,
    )
    prove(And(start == 0, end == n), domain, first == 0, last == (n - 1) / 256)
    prove(And(256 * (i / 256 + 1) <= 2**24, 8 * n < 2**31), domain)

    # One-sided conservative bound. Each elementary error factor or reciprocal
    # of a denominator error is assumed >= 1 - 2^-40 for normal operations.
    a, b, c, d, e, f = Reals("a b c d e f")
    threshold = 1 - Q(1, 2**40)
    factors = (a, b, c, d, e, f)
    # Monotonicity with one more nonnegative factor, applied six times.
    prove(a * b >= c * d, a >= c, b >= d, c >= 0, d >= 0)
    prove(800 * threshold ** len(factors) > 799)
    # First four positive Taylor terms give exp(.7)>2 and hence ln(2)<.7.
    x = Q(7, 10)
    prove(And(1 + x + x * x / 2 + x * x * x / 6 > 2, 1075 * x < 799))
    print("Verified three span and three conditional tail bounds")
