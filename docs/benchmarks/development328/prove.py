"""Discharge index and broadcast obligations of the tiled finite-loop argument."""

import re
from pathlib import Path

from z3 import And, If, Ints, Not, Or, Solver, unsat

ROOT = Path(__file__).resolve().parents[3]


def prove(title, assumptions, failure):
    s = Solver()
    s.add(*assumptions, failure)
    if s.check() != unsat:
        raise AssertionError((title, s))
    print("No counterexample for", title)


def main():
    code = (ROOT / "rust/src/ccd_arithmetic.rs").read_text()
    match = re.search(r"const TILE: usize = (\d+);", code)
    if match is None or int(match[1]) != 384:
        raise AssertionError("review tile size")
    tile = int(match[1])
    n, i, k, j, b = Ints("length index tile offset rhs_length")
    domain = [2 <= n, n <= 16777216, 0 <= i, i < n]
    start = tile * (i / tile)
    end = If(start + tile < n, start + tile, n)
    prove(
        "valid half-open tile",
        domain,
        Not(And(0 <= start, start <= i, i < end, end <= n, end - start <= tile)),
    )
    prove(
        "exactly one tile and offset per output",
        [*domain, k >= 0, j >= 0, j < tile, k * tile + j == i],
        Or(k != i / tile, j != i - start),
    )
    # b is the length of a broadcastable operand or its fourth-power plane.
    # Preserve b==1 before slicing. A last dense block can also have length 1.
    relative = i - start
    sliced_length = If(b == 1, 1, end - start)
    local = If(b == 1, 0, relative)
    physical = If(b == 1, 0, start) + local
    prove(
        "scalar or dense operand",
        [*domain, Or(b == 1, b == n)],
        Or(local < 0, local >= sliced_length, physical != If(b == 1, 0, i)),
    )
    prove(
        "dense tail stays dense", [*domain, b == n, end - start == 1], Or(b == 1, physical != n - 1)
    )
    two_d = [*domain, k >= 1, k <= n]
    prove(
        "safe byte extent even for a 32-bit signed offset",
        two_d,
        Or(8 * end >= 2**31, 8 * i >= 8 * n),
    )


if __name__ == "__main__":
    main()
