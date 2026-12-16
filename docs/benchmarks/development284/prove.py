"""Small machine-checked lemmas. See PROOF.md for the implementation assumptions."""

import z3 as z


def prove(name, assumptions, conclusion):
    solver = z.Solver()
    solver.set(timeout=15000)
    solver.add(*assumptions)
    if solver.check() != z.sat:
        raise AssertionError(f"empty domain or timeout in {name}")
    solver.add(z.Not(conclusion))
    if solver.check() != z.unsat:
        raise AssertionError(f"counterexample or timeout in {name}")
    print(name, "proved")


def tile():
    a, b, i, j = z.BitVecs("a b i j", 64)
    sign = 1 << 63

    def key(x, p):
        return ((x ^ ((x >> 63) | sign)) & ~1023) | p

    def mag(x):
        return x & (sign - 1)

    def pixel(x):
        exponent = z.Extract(62, 52, x)
        return z.Or(x == 0, z.And(exponent != 0, exponent != 2047))

    domain = [pixel(a), pixel(b), z.ULT(i, 1024), z.ULT(j, 1024)]
    prove("Decode padded position", domain, (key(a, i) & 1023) == i)
    prove("Distinct positions retain multiplicity", [*domain, i != j], key(a, i) != key(b, j))
    # Numerical order on the admitted binary64 encodings.
    lt = z.If(a < 0, z.Or(b >= 0, z.UGT(mag(a), mag(b))), z.And(b >= 0, z.ULT(mag(a), mag(b))))
    prove(
        "Only a common prefix can invert",
        [*domain, lt, z.UGT(key(a, i), key(b, j))],
        z.LShR(key(a, i), 10) == z.LShR(key(b, j), 10),
    )
    prove(
        "Distinct prefixes keep order",
        [*domain, lt, z.LShR(key(a, i), 10) != z.LShR(key(b, j), 10)],
        z.ULT(key(a, i), key(b, j)),
    )
    # An induction step over a sorted prefix, and the per-word window invariant.
    x, prev, nxt = z.Reals("x prev nxt")
    prove("Sorted prefix extends", [x <= prev, prev <= nxt], x <= nxt)
    leave, common, enter = z.BitVecs("leave common enter", 64)
    prove(
        "Disjoint strip update",
        [(leave & common) == 0, (enter & common) == 0, (enter & leave) == 0],
        ((leave | common) ^ leave ^ enter) == (common | enter),
    )


def arithmetic():
    raw = z.BitVec("raw", 64)
    mag = raw & ((1 << 63) - 1)
    for bound, strict in [(100, False), (100, True), (201, False), (401, True)]:
        lo, hi = (1023 - bound) << 52, (1023 + bound) << 52
        bad = z.And(z.UGE(mag - lo, hi - lo), z.Or(strict, mag != 0))
        allowed = z.Or(z.And(z.UGE(mag, lo), z.ULT(mag, hi)), z.And(not strict, mag == 0))
        prove(f"Wrapping guard {bound}, nonzero={strict}", [], z.Not(bad) == allowed)
    term = z.FP("term", z.Float64())
    domain = [z.Not(z.fpIsNaN(term)), z.Not(z.fpIsInf(term)), z.Not(z.fpIsNegative(term))]
    prove("Absolute value", domain, z.fpAbs(term) == term)
    prove("Trailing zero", domain, z.fpAdd(z.RNE(), term, z.fpPlusZero(z.Float64())) == term)
    # Liberal bounds incorporate both scalar gates even if the producer rounds.
    # A nonzero sigma square has closed bounds [2^-200, 2^200].
    a, b, d = z.Reals("term_a term_b pow4")
    lo, hi = z.RealVal(1) / 2**401, z.RealVal(2**401)
    prove(
        "Normal nonzero rounded-sum envelope",
        [lo <= a, a <= hi, 0 <= b, b <= hi],
        z.And(lo <= a + b, a + b <= 2**402),
    )
    prove(
        "Normal nonzero quotient envelope",
        [lo <= a, a <= 2**402, lo <= d, d <= hi],
        z.And(a >= (z.RealVal(1) / 2**802) * d, a <= (2**803) * d),
    )


if __name__ == "__main__":
    tile()
    arithmetic()
