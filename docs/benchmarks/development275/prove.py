"""Branch implications conditional on matching panel values and thresholds."""

import z3 as z


def check(name, assumptions, claim):
    solver = z.Solver()
    solver.set(timeout=20_000)
    solver.add(*assumptions)
    if solver.check() != z.sat:
        raise AssertionError(f"{name} has no verified witness")
    solver.add(z.Not(claim))
    if solver.check() != z.unsat:
        raise AssertionError(f"{name} counterexample or unknown")
    print(name, "proved")


def prove():
    # These are *already rounded* binary64 values. No solver model of libm.
    fmt = z.Float64()
    err, spread, lo, tol, hi, floor, rem, end = [
        z.FP(name, fmt) for name in "err spread lo tol hi floor remaining end".split()
    ]
    zero, cutoff, absolute = [z.FPVal(t, fmt) for t in (0.0, 1e-8, 1.49e-8)]
    common = [
        z.fpGEQ(err, zero),
        z.fpGEQ(spread, zero),
        z.fpLEQ(lo, tol),
        z.fpGEQ(hi, tol),
        z.fpGEQ(tol, absolute),
        z.fpLT(floor, tol),
    ]
    same = z.fpEQ(err, spread)
    direct = z.Or(z.fpEQ(err, zero), z.And(z.fpLT(err, lo), z.Not(same)))
    accepted = z.Or(z.fpEQ(err, zero), z.And(z.fpLEQ(err, tol), z.Not(same)))
    roundoff = z.And(z.fpLEQ(err, floor), z.fpGT(err, tol))
    check("Return initial panel", common + [direct], z.And(accepted, z.Not(roundoff)))
    split = common + [z.fpGT(err, hi), z.Not(same)]
    check("First bisection", split, z.And(z.Not(accepted), z.Not(roundoff)))
    check(
        "Stop at two panels",
        split + [z.fpGEQ(end, absolute), z.fpLT(rem, cutoff)],
        z.fpLEQ(rem, end),
    )

    # One direct-mapped step. The key and result are bit strings. The
    # interpretation of the integral is arbitrary but deterministic per model.
    word = z.BitVecSort(64)
    f = z.Function("integral", word, word)
    k, x, v = z.BitVecs("key input value", 64)
    slot = z.Extract(63, 48, x * 0x9E3779B97F4A7C15)
    check("Bounded index", [], z.ULT(z.ZeroExt(1, slot), 65536))
    invariant = z.Or(k == 0, v == f(k))
    stored = z.If(x == k, v, f(x))
    key = z.If(x == k, k, x)
    check(
        "Reuse or replace", [x != 0, invariant], z.And(stored == f(x), key == x, stored == f(key))
    )


if __name__ == "__main__":
    prove()
