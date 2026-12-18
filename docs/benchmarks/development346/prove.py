"""Byte offsets in an admitted output tile and the final short chunk."""

from z3 import And, If, Ints, Not, Solver, unsat


def prove(domain, claim, title):
    s = Solver()
    s.set(timeout=20000)
    s.add(*domain, Not(claim))
    result = s.check()
    if result != unsat:
        raise AssertionError((title, result, s.reason_unknown()))
    print("Proved", title)


stride, offset, w, b, n, rows, r, start = Ints("stride offset w b n rows r start")
fields = [0 < w, 0 <= b, b < w, 0 <= offset, offset + w <= stride]
domain = [*fields, 1 <= rows, 0 <= r, r < rows, start >= 0, start + rows <= n]
prove(
    fields,
    And(0 <= w - 1 - b, w - 1 - b < w, w - 1 - (w - 1 - b) == b),
    "reversing byte order is a permutation and an involution",
)
prove(
    domain,
    And(
        0 <= (start + r) * w + b, (start + r) * w + b < n * w, (start + r) * w + (w - 1 - b) < n * w
    ),
    "both source addresses are in bounds",
)
pos = r * stride + offset + b
prove(
    domain,
    And(
        0 <= pos,
        pos < rows * stride,
        pos < (r + 1) * stride,
        r * stride + offset + w <= rows * stride,
    ),
    "a shifted destination chunk has at least one field width, including the last row",
)
next_row, other, j = Ints("next_row other j")
prove(
    [*domain, r < next_row, other >= 0, j >= 0],
    pos < next_row * stride + other + j,
    "different rows cannot alias",
)
prove(
    [*domain, offset + w <= other, j >= 0],
    pos < r * stride + other + j,
    "ordered fields cannot alias in a row",
)
prove(
    [n > 0, stride > 0, stride <= 256 * 4096, n * stride <= 512 * 2**20, 1 <= rows, rows <= n],
    And(rows * stride <= 2**29, n * stride < 2**32),
    "admitted tile and record offsets fit the native counters",
)
prove(
    [stride >= 1, stride <= 256 * 4096],
    And(
        If(stride <= 32768, 32768 / stride, 1) > 0, If(stride <= 32768, 32768 / stride, 1) <= 32768
    ),
    "a tile makes progress even for rows wider than 32 KiB",
)
