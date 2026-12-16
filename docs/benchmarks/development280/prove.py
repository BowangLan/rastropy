"""Check arithmetic obligations for flat_model.rs, independently of the benchmark."""

from fractions import Fraction

import z3 as z


def check(label, conditions, conclusion):
    solver = z.Solver()
    solver.set(timeout=30000)
    solver.add(*conditions)
    if solver.check() != z.sat:
        raise AssertionError(f"{label} lacks a checked witness")
    solver.add(z.Not(conclusion))
    if solver.check() != z.unsat:
        raise AssertionError(f"failed to establish {label}")
    print(label, "proved", flush=True)


def zeros():
    # Work at binary64 precision. Restrict by the encoding to avoid any
    # dependence on conversion of a real solver value to a machine float.
    double = z.Float64()
    zero = z.FPVal(0.0, double)
    one = z.FPVal(1.0, double)
    x = z.FP("omega", double)
    rn = z.RNE()
    added = z.fpAdd(rn, x, zero)
    check(
        "Positive zero additions preserve nonnegative matter bits",
        [z.fpGEQ(x, zero), z.fpLEQ(x, z.FPVal(2.0, double)), z.Not(z.fpIsNegative(x))],
        added == x,
    )
    # For -0, the reference rounds the sum to +0, then computes 1 - (+0).
    negative = z.fpMinusZero(double)
    check(
        "Signed zero gives identical dark energy",
        [x == negative],
        z.And(added == zero, z.fpSub(rn, one, added) == z.fpSub(rn, one, x)),
    )
    check(
        "Einstein-de Sitter subtraction produces positive zero",
        [x == one],
        z.fpSub(rn, one, x) == zero,
    )


def exact(x):
    v = Fraction.from_float(x)
    return z.RealVal(f"{v.numerator}/{v.denominator}")


def bounds():
    # A normal positive binary64 operation rounded to nearest has relative
    # error at most 2^-53. Use a wider rational enclosure for convenience.
    denom = exact(float.fromhex("0x1.cd16f66b0c0c4p-30"))
    scale = exact(float.fromhex("0x1.76bf41375a757p-140"))
    epsilon = z.RealVal(1) / (2**52)
    h, squared, tripled, divided, density = z.Reals("h squared tripled divided density")
    assumptions = [1 <= h, h <= 200]
    for label, raw, rounded in (
        ("Hubble square", h * h, squared),
        ("Numerator", 3 * squared, tripled),
        ("Gravitational quotient", tripled / denom, divided),
        ("CGS product", divided * scale, density),
    ):
        check(
            f"{label} lies strictly in the normal range before rounding",
            assumptions,
            z.And(z.RealVal(1) / (2**1021) < raw, raw < 2**1022),
        )
        assumptions += [(1 - epsilon) * raw <= rounded, rounded <= (1 + epsilon) * raw]
    check(
        "Critical density stays positive and finite",
        assumptions,
        z.And(z.RealVal(1) / (10**33) < density, density < z.RealVal(1) / (10**27)),
    )


def integer_inputs():
    v = z.Int("integer")
    check(
        "The integer admission guard fits the binary64 exact integer range",
        [-(2**8) < v, v < 2**8],
        z.And(-(2**53) < v, v < 2**53),
    )
    before, weight, total = z.Ints("before weight total")
    check(
        "A positive chain prefix increases in the exact integer range",
        [before >= 0, weight >= 1, before + weight <= total, total == 882889],
        z.And(before < before + weight, before + weight <= 2**53),
    )


if __name__ == "__main__":
    zeros()
    bounds()
    integer_inputs()
