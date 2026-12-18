"""Arithmetic properties of Unicode conversion, label transport and the SDSS oracle."""

from z3 import ULE, And, BitVec, BV2Int, Extract, Int, Ints, Not, SignExt, Solver, ZeroExt, unsat


def check(given, result, title):
    solver = Solver()
    solver.set(timeout=15000)
    solver.add(*given, Not(result))
    found = solver.check()
    if found != unsat:
        raise AssertionError((title, found, solver.reason_unknown()))
    print("Proved", title)


x, prefix = BitVec("x", 32), BitVec("prefix", 32)
check(
    [],
    ULE(prefix | x, 127) == And(ULE(prefix, 127), ULE(x, 127)),
    "the OR fold accepts exactly the ASCII code units",
)
check(
    [ULE(x, 127)],
    ZeroExt(24, Extract(7, 0, x)) == x,
    "narrowing an accepted code unit loses no bits",
)
label = BitVec("label", 64)
check(
    [ULE(label, 9_999_999)],
    SignExt(32, Extract(31, 0, label)) == label,
    "admitted nonnegative row labels fit native signed storage",
)
check(
    [ULE(label, 9_999_999)],
    BV2Int(label, is_signed=True) == BV2Int(label),
    "nonnegative signed and unsigned label interpretations agree",
)
n, k, b = Ints("n k b")
for bands in (1, 5):
    pos = bands * k + b
    check(
        [n > 0, 0 <= k, k < n, 0 <= b, b < bands],
        And(0 <= pos, pos < bands * n, pos / bands == k, pos % bands == b),
        f"{bands}-band source positions uniquely recover object and band offsets",
    )
j = Int("j")
check(
    [0 <= k, k <= 4_000_000, 0 <= j, j < k, 0 <= n, n < 10_000_000],
    And(8 * j + 7 < 8 * k, 8 * k < 2**63, n < 2**63),
    "position byte offsets and labels fit 64-bit arithmetic",
)
