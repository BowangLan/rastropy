"""Solver checks for input encoding, clipping and the palette subscript."""

from z3 import (
    FP,
    ULT,
    And,
    BitVec,
    Float64,
    FPVal,
    If,
    Int,
    Not,
    Or,
    Real,
    Solver,
    ToInt,
    ZeroExt,
    fpGT,
    fpIsNaN,
    fpLT,
    fpPlusZero,
    fpToIEEEBV,
    sat,
    unsat,
)


def prove(statement, assumptions, claim):
    solver = Solver()
    solver.set(timeout=20000)
    solver.add(*assumptions)
    if solver.check() != sat:
        raise ValueError("empty assumptions for " + statement)
    solver.add(Not(claim))
    if solver.check() != unsat:
        raise ValueError(statement)
    print("Proved", statement)


for width, fraction, exponent in [(32, 23, 8), (64, 52, 11)]:
    bits = BitVec("sample", width)
    first_special = ((1 << exponent) - 1) << fraction
    magnitude = bits & ((1 << (width - 1)) - 1)
    prove(
        f"{width}-bit magnitude test excludes infinities and NaNs",
        [],
        ULT(bits << 1, first_special << 1) == ULT(magnitude, first_special),
    )
    # Interpret the high bit as a sign before adding the FITS offset.
    if width == 32:
        word = BitVec("word", 16)
        signed = (ZeroExt(1, word) & 32767) - (ZeroExt(1, word) & 32768)
        prove(
            "signed FITS samples plus 32768 equal the unsigned high-bit flip",
            [],
            signed + 32768 == ZeroExt(1, word ^ 32768),
        )

# The input is the result of the binary64 divide, *after* rounding.
x = FP("value", Float64())
zero = fpPlusZero(Float64())
one = FPVal(1.0, Float64())
clamped = If(fpLT(x, zero), zero, If(fpGT(x, one), one, x))
numpy = If(fpGT(x, one), one, If(fpLT(x, zero), zero, x))
prove(
    "clipping preserves equality and signed zero",
    [Not(fpIsNaN(x))],
    And(
        fpToIEEEBV(clamped) == fpToIEEEBV(numpy), Not(fpLT(clamped, zero)), Not(fpGT(clamped, one))
    ),
)

# Model only the *rounded*, finite binary64 product by its exact real value.
# The reference overwrites conversions outside [0,N), so the only required
# conversion is a nonnegative truncation below 65536.
n = Int("size")
y = Real("product")
bad = Int("masked")
adjusted = If(y == n, n - 1, y)
stock = If(bad == 1, n + 2, If(adjusted >= n, n + 1, If(adjusted < 0, n, ToInt(adjusted))))
current = If(bad == 1, n + 2, If(y < 0, n, If(y > n, n + 1, If(ToInt(y) < n, ToInt(y), n - 1))))
assumptions = [n >= 1, n <= 65536, Or(bad == 0, bad == 1)]
prove(
    "regular bins, both extremes, final endpoint and masked pixels",
    assumptions,
    And(stock == current, current >= 0, current < n + 3),
)
