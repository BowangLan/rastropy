"""Finite IEEE fields, text witnesses and offsets in the packed FITS mask check."""

from z3 import UGE, ULE, And, BitVec, Extract, Ints, Not, Or, Solver, unsat


def prove(assumptions, claim, name):
    s = Solver()
    s.set(timeout=20000)
    s.add(*assumptions, Not(claim))
    if s.check() != unsat:
        raise AssertionError(name)
    print("Proved", name)


for bits, fraction, mask in [(32, 23, 0x7F80), (64, 52, 0x7FF0)]:
    raw = BitVec(f"raw{bits}", bits)
    header = Extract(bits - 1, bits - 16, raw)
    exponent = Extract(bits - 2, fraction, raw)
    max_exponent = (1 << (bits - 1 - fraction)) - 1
    prove(
        [],
        (header & mask == mask) == (exponent == max_exponent),
        f"binary{bits} high two bytes detect all exponent bits",
    )
    nan = And(exponent == max_exponent, Extract(fraction - 1, 0, raw) != 0)
    prove([header & mask != mask], Not(nan), f"admitted binary{bits} component cannot be NaN")

first = BitVec("first", 8)
prove(
    [UGE(first, 33), ULE(first, 126)],
    Not(Or(*[first == x for x in (0, 9, 10, 11, 12, 13, 32)])),
    "a text witness cannot be NUL or ASCII whitespace",
)

stride, offset, width, component, index, rows, r = Ints(
    "stride offset width component index rows r"
)
layout = [stride > 0, offset >= 0, width > 0, offset + width <= stride, rows > 0, 0 <= r, r < rows]
pos = r * stride + offset
prove(
    layout,
    And(pos >= 0, pos + width <= (r + 1) * stride, pos + width <= rows * stride),
    "each shifted chunk contains its entire field including the last row",
)
prove(
    [*layout, Or(component == 4, component == 8), index >= 0, (index + 1) * component <= width],
    And(pos + index * component >= pos, pos + index * component + 1 < pos + width),
    "both high bytes lie inside the current field",
)
prove(
    layout,
    And(pos + (rows - r) * stride >= rows * stride, pos < rows * stride),
    "the text walk reads a witness for each row and never an extra one",
)
