"""Check a symbolic model of the finite extrema fold, including both zero signs."""

import z3 as z


def prove(name, hypotheses, conclusion):
    solver = z.Solver()
    solver.set(timeout=30000)
    solver.add(*hypotheses)
    if solver.check() != z.sat:
        raise AssertionError((name, "unreachable or unknown"))
    solver.add(z.Not(conclusion))
    status = solver.check()
    if status != z.unsat:
        raise AssertionError((name, status, solver.model() if status == z.sat else "unknown"))
    print(name, "proved")


def check(width, sort):
    words = [z.BitVec(k, width) for k in ("best", "previous", "next")]
    b, p, x = words
    best, prior, new = (z.fpBVToFP(word, sort) for word in words)

    def finite(value):
        return z.And(z.Not(z.fpIsNaN(value)), z.Not(z.fpIsInf(value)))

    prove(
        f"float{width} different words that compare equal",
        [finite(best), finite(new), z.fpEQ(best, new), b != x],
        z.And(z.fpIsZero(best), z.fpIsZero(new), z.fpIsNegative(best) != z.fpIsNegative(new)),
    )
    for name, better, bounds in (("min", z.fpLT, z.fpLEQ), ("max", z.fpGT, z.fpGEQ)):
        # Invariant for every finite earlier observation. A missing observation
        # makes no transition. An all-missing group rejects before this fold.
        def covers(word, sample):
            value, other = z.fpBVToFP(word, sort), z.fpBVToFP(sample, sort)
            return z.And(bounds(value, other), z.Implies(z.fpEQ(value, other), word == sample))

        prove(f"float{width} {name} singleton", [finite(best)], covers(b, b))
        allowed = z.Or(z.Not(z.fpEQ(best, new)), b == x)
        result = z.If(better(new, best), x, b)
        prove(
            f"float{width} {name} prefix induction",
            [finite(best), finite(prior), finite(new), covers(b, p), allowed],
            z.And(z.Or(result == b, result == x), covers(result, x), covers(result, p)),
        )


if __name__ == "__main__":
    check(32, z.Float32())
    check(64, z.Float64())
