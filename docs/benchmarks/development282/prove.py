"""Local binary64 and broadcast obligations for time_scale/arithmetic.rs."""

import z3 as z


def prove(name, domain, claim):
    s = z.Solver()
    s.set(timeout=60000)
    s.add(*domain)
    if s.check() != z.sat:
        raise ValueError(f"{name} has no verified witness")
    s.add(z.Not(claim))
    result = s.check()
    if result != z.unsat:
        raise ValueError(f"{name} failed with {result}")
    print("proved", name, flush=True)


def arithmetic():
    binary = z.Float64()
    x, tail = z.FPs("x tail", binary)
    zero, half, one = [z.FPVal(n, binary) for n in (0, 0.5, 1)]
    rn = z.RNE()
    sign = z.If(z.fpGT(tail, zero), one, z.If(z.fpLT(tail, zero), -one, zero))
    finite = [z.Not(z.fpIsInf(v)) for v in (x, tail)] + [z.Not(z.fpIsNaN(v)) for v in (x, tail)]
    prove(
        "halfway residual correction",
        finite,
        z.fpEQ(z.fpMul(rn, x, sign), half)
        == z.Or(
            z.And(z.fpEQ(x, half), z.fpGT(tail, zero)),
            z.And(z.fpEQ(x, -half), z.fpLT(tail, zero)),
        ),
    )
    bits = z.fpToIEEEBV(x)
    unsigned = bits & z.BitVecVal(2**63 - 1, 64)
    prove(
        "scale classification including signed zero",
        finite,
        z.Or(unsigned == 0, z.And(z.UGE(unsigned, 983 << 52), z.ULT(unsigned, 1063 << 52)))
        == z.Or(
            z.fpIsZero(x),
            z.And(
                z.fpGEQ(z.fpAbs(x), z.FPVal(2.0**-40, binary)),
                z.fpLT(z.fpAbs(x), z.FPVal(2.0**40, binary)),
            ),
        ),
    )
    bias = z.FPVal(2**52, binary)

    def check_rounding(word, region, title):
        rounded = z.fpSub(rn, z.fpAdd(rn, z.fpAbs(word), bias), bias)
        signed = z.If(z.fpIsNegative(word), -rounded, rounded)
        prove("bias rounding " + title, region, signed == z.fpRoundToIntegral(rn, word))

    # Split by exponent to avoid asking the solver for a variable-distance
    # shift and a full significand proof simultaneously.
    check_rounding(x, [z.fpLT(z.fpAbs(x), half)], "below half, including signed zero")
    for exponent in range(-1, 44):
        raw = z.Concat(
            z.BitVec("sign", 1), z.BitVecVal(1023 + exponent, 11), z.BitVec("mantissa", 52)
        )
        word = z.fpBVToFP(raw, binary)
        check_rounding(word, [], "for exponent " + str(exponent))


def broadcast():
    n, i, m, a, b, k, r, offset = z.Ints("n i m a b k r offset")
    domain = [1 <= n, n <= 2**26, 0 <= i, i < n, z.Or(m == n, m == 1)]
    index = i * z.If(m == 1, 0, 1)
    prove("flat index bounds", domain, z.And(index >= 0, index < m))
    prove("flat singleton maps to zero", domain + [m == 1], index == 0)
    prove("flat equal length maps to identity", domain + [m == n], index == i)
    shape = [a > 0, b > 0, z.Or(a == b, a == 1, b == 1)]
    size = z.If(a >= b, a, b)
    prove("compatible axis fold", shape, z.And(z.Or(a == size, a == 1), z.Or(b == size, b == 1)))
    # Induction on trailing axes. A row-major offset is built from the
    # existing prefix offset and the next coordinate of a broadcast input.
    prove(
        "row major offset induction",
        [m > 0, n > 0, k >= 0, k < m, r >= 0, r < n, offset == k * n + r, m * n <= 2**26],
        z.And(offset >= 0, offset < m * n, offset < 2**26),
    )
    prove("checked output byte budget", [1 <= n, n <= 2**26], 2 * n * 8 <= 2**30)


if __name__ == "__main__":
    arithmetic()
    broadcast()
