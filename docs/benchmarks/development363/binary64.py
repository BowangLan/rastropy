"""Optional slower IEEE-754 check of the two longitude passes on the entire turn."""

import z3 as z


def prove(name, premises, claim):
    witness = z.SolverFor("QF_FP")
    witness.set(timeout=30000)
    witness.add(*premises)
    if witness.check() != z.sat:
        raise AssertionError(f"{name} has no checked witness")
    solver = z.SolverFor("QF_FP")
    solver.set(timeout=600000)
    solver.add(*premises, z.Not(claim))
    status = solver.check()
    if status == z.sat:
        raise AssertionError(f"{name} failed with {solver.model()}")
    if status != z.unsat:
        raise AssertionError(f"{name} unresolved, {solver.reason_unknown()}")
    print(name, "proved", flush=True)


def longitude():
    # Model ordinary binary64 operations. The two floor divisions are
    # represented by interval decisions on their rounded numerators.
    # Agreement of a particular NumPy ufunc with this model is an assumption.
    typ = z.Float64()
    x = z.FP("longitude", typ)
    rounding = z.RNE()

    def val(a):
        return z.FPVal(a, typ)

    def plus(a, b):
        return z.fpAdd(rounding, a, b)

    def minus(a, b):
        return z.fpSub(rounding, a, b)

    zero, half, turn = val(0), val(180), val(360)
    west = val(-180)
    neg = z.fpLT(x, zero)
    shifted = plus(x, half)
    delta = z.If(z.fpLT(shifted, zero), val(-360), z.If(z.fpGEQ(shifted, turn), turn, zero))
    first = minus(x, delta)
    first = z.If(z.fpGEQ(first, half), minus(first, turn), first)
    first = z.If(z.fpLT(first, west), plus(first, turn), first)
    needed = z.Or(z.And(z.fpGEQ(x, west), neg), z.And(z.fpGEQ(x, half), z.fpLT(x, turn)))
    negative = z.fpLT(first, zero)
    enabled = z.Bool("another_negative_in_batch")
    run = z.Or(enabled, negative)
    # A -0 numerator gives a -0 quotient in the active second pass.
    quotient = z.If(negative, val(-360), z.If(z.fpIsNegative(first), z.fpMinusZero(typ), zero))
    third = minus(first, quotient)
    wrapped = z.If(z.fpGEQ(third, turn), minus(third, turn), third)
    wrapped = z.If(z.fpLT(wrapped, zero), plus(wrapped, turn), wrapped)
    ref = z.If(run, wrapped, first)
    candidate = z.If(
        neg,
        z.If(z.fpEQ(plus(x, turn), turn), zero, plus(x, turn)),
        z.If(z.Or(z.fpEQ(x, turn), z.And(z.fpIsZero(x), enabled)), zero, x),
    )
    cases = (
        ("western half-turn", z.And(z.fpGEQ(x, val(-360)), z.fpLT(x, west))),
        ("negative", z.And(z.fpGEQ(x, west), neg)),
        ("signed zero", z.fpIsZero(x)),
        ("positive", z.And(z.fpGT(x, zero), z.fpLT(x, half))),
        ("eastern half-turn", z.And(z.fpGEQ(x, half), z.fpLEQ(x, turn))),
    )
    for name, domain in cases:
        prove(
            f"Conditional binary64 wrapping for {name}",
            [domain],
            z.And(needed == negative, z.fpToIEEEBV(candidate) == z.fpToIEEEBV(ref)),
        )


if __name__ == "__main__":
    longitude()
