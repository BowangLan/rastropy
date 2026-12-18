"""Model the signed-axis fast path, missing rows and packed addressing."""

from z3 import (
    FP,
    RNE,
    UGE,
    ULE,
    And,
    BitVecs,
    Float64,
    FPVal,
    If,
    Ints,
    Not,
    Or,
    Solver,
    fpAdd,
    fpIsInf,
    fpIsNaN,
    fpMul,
    fpNeg,
    fpToIEEEBV,
    unsat,
)


def prove(claim, *domain):
    solver = Solver()
    solver.set(timeout=30000)
    solver.add(*domain, Not(claim))
    status = solver.check()
    if status != unsat:
        raise ValueError(f"{claim}: {status}")


def check():
    # A packed xyz view uses a stride of three binary64 elements.
    n, i, col, j, k = Ints("n i col j k")
    valid = And(4096 <= n, n <= 2**26, 0 <= i, i < n, 0 <= col, col < 3)
    off = 8 * (3 * i + col)
    prove(And(0 <= off, off + 8 <= 24 * n, 24 * n < 2**31), valid)
    prove(And(i == j, col == k), valid, 0 <= k, k < 3, off == 8 * (3 * j + k))

    # An allowed exceptional component must exist, agree in every bit
    # with the first exceptional one and be a quiet NaN, including sign.
    words = BitVecs("x y z", 64)
    mags = [w & 0x7FFF_FFFF_FFFF_FFFF for w in words]
    good = [ULE(m, (1023 + 400) << 52) for m in mags]
    quiet = [UGE(m, 0x7FF8_0000_0000_0000) for m in mags]
    prior = 0
    tests = []
    for w, normal, nan in zip(words, good, quiet, strict=True):
        tests.append(Or(normal, And(nan, Or(prior == 0, prior == w))))
        prior = If(normal, prior, w)
    first = If(quiet[0], words[0], If(quiet[1], words[1], words[2]))
    accepted = And(*tests, Not(And(*good)))
    prove(And(first == prior, first & 0x7FF8_0000_0000_0000 == 0x7FF8_0000_0000_0000), accepted)
    for w, normal in zip(words, good, strict=True):
        prove(Or(normal, first == w), accepted)

    # ERFA starts with +0. Zero coefficients of either sign produce
    # signed zeros for all finite inputs. Adding +0 to any product
    # normalizes signed zero. Further signed zero terms cannot change it.
    f64 = Float64()
    x = FP("finite", f64)
    finite = And(Not(fpIsInf(x)), Not(fpIsNaN(x)))
    plus = FPVal(0.0, f64)
    normalized = fpAdd(RNE(), plus, x)
    for sign, expected in ((1.0, x), (-1.0, fpNeg(x))):
        product = fpMul(RNE(), FPVal(sign, f64), x)
        prove(fpToIEEEBV(product) == fpToIEEEBV(expected), finite)
    for value in (0.0, -0.0):
        zero = FPVal(value, f64)
        product = fpMul(RNE(), zero, x)
        prove(fpToIEEEBV(fpAdd(RNE(), plus, product)) == 0, finite)
        prove(fpToIEEEBV(fpAdd(RNE(), normalized, zero)) == fpToIEEEBV(normalized), finite)
    print("Proved packed bounds and uniqueness, quiet NaN selection and binary64 zero terms")


if __name__ == "__main__":
    check()
