"""SMT obligations for duration conversion. Python, ERFA and the FFI are assumptions."""

import json

import z3 as z


def prove():
    outcomes = {}

    def check(name, condition, *assumptions):
        solver = z.Solver()
        solver.set(timeout=30000)
        solver.add(*assumptions)
        if solver.check() != z.sat:
            raise ValueError("inconsistent or unresolved premise " + name)
        solver.add(z.Not(condition))
        answer = solver.check()
        if answer != z.unsat:
            raise ValueError((name, str(answer), solver.reason_unknown()))
        outcomes[name] = "unsat"

    million = 1000000
    limit = 999999999
    whole = 86400 * million
    d, us = z.Ints("d us")
    # The model starts at the integral day and rounded microsecond component.
    bounds = [-(2**45) <= d, d <= 2**45, -whole <= us, us <= whole]
    a = d + us / whole
    rem = us % whole
    b, c = rem / million, rem % million
    check("i64_day_addition", z.And(-(2**63) <= a, a < 2**63), *bounds)
    check("canonical_remainder", z.And(0 <= b, b < 86400, 0 <= c, c < million), *bounds)
    units = d * whole + us
    check("conservation", a * whole + b * million + c == units, *bounds)
    check(
        "python_limits",
        z.And(-limit <= a, a <= limit)
        == z.And(-limit * whole <= units, units < (limit + 1) * whole),
        *bounds,
    )
    da, db, dc = z.Ints("da db dc")
    check(
        "unique_tuple",
        z.And(da == a, db == b, dc == c),
        *bounds,
        0 <= db,
        db < 86400,
        0 <= dc,
        dc < million,
        da * whole + db * million + dc == units,
    )
    check("exact_integer_operands", z.And(0 <= rem, rem < 2**53, whole < 2**53), *bounds)
    check("ties_even_parity", units % 2 == us % 2, *bounds)

    # Verify the binary64 addition against exact quotient + remainder
    # rounding. Magnitudes are enough because the code restores the sign.
    f = z.Float64()
    fraction = z.BitVec("fraction", 52)
    small = z.BitVec("small", 11)
    bias = z.FPVal(2**52, f)
    nearest = z.RNE()
    zero = z.BitVecVal(0, 1)

    def float_of(exponent, tail):
        return z.fpBVToFP(z.Concat(zero, exponent, tail), f)

    def biased(integer):
        return float_of(z.BitVecVal(1075, 11), integer)

    x = float_of(small, fraction)
    check("below_half", z.fpAdd(nearest, x, bias) == bias, z.ULT(small, 1022))
    for exp in range(-1, 46):
        x = float_of(z.BitVecVal(1023 + exp, 11), fraction)
        significand = z.Concat(z.BitVecVal(1, 1), fraction)
        shift = 52 - exp
        q = z.LShR(significand, shift)
        r = significand & (2**shift - 1)
        half = 2 ** (shift - 1)
        up = z.Or(z.UGT(r, half), z.And(r == half, (q & 1) == 1))
        rounded = q + z.If(up, z.BitVecVal(1, 53), z.BitVecVal(0, 53))
        expect = biased(z.Extract(51, 0, rounded))
        check(f"binary64_add_exponent_{exp}", z.fpAdd(nearest, x, bias) == expect)
    rounded = z.BitVec("rounded_magnitude", 46)
    check(
        "binary64_subtract",
        z.fpSub(nearest, biased(z.ZeroExt(6, rounded)), bias)
        == z.fpToFPUnsigned(nearest, rounded, f),
    )
    return {"z3": z.get_version_string(), "counterexamples": outcomes}


if __name__ == "__main__":
    print(json.dumps(prove(), indent=2))
