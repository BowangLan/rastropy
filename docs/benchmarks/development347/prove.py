"""Prove the per-byte address identities in an arbitrary record gather tile."""

from z3 import And, Ints, Not, Solver, unsat


def prove(domain, claim, title):
    solver = Solver()
    solver.set(timeout=20000)
    solver.add(*domain, Not(claim))
    result = solver.check()
    if result != unsat:
        raise AssertionError((title, result, solver.reason_unknown()))
    print("Proved", title)


s, o, w, b, n, count = Ints("s o w b n count")
start, size, first, length, delta, p = Ints("start size first length delta p")
layout = [1 <= s, s <= 4096, 0 < w, 0 <= b, b < w, 0 <= o, o + w <= s]
tile = [*layout, 0 <= start, 1 <= size, start + size <= count, size * s <= 32768]
run = [
    *tile,
    0 <= first,
    first + length <= size,
    0 <= delta,
    delta < length,
    0 <= p,
    p + length <= n,
]
row = first + delta
src = (p + delta) * s + o + b
mid = row * s + o + b
dst = (start + row) * w + b
prove(layout, And(32768 / s > 0, (32768 / s) * s <= 32768), "positive tile capacity")
prove(
    run,
    And(src == p * s + (mid - first * s), p * s <= src, src < (p + length) * s),
    "a consecutive run transfers the byte of the requested source row",
)
prove(
    run,
    And(mid >= 0, mid < size * s, row * s + o + w <= size * s),
    "each shifted tile chunk contains at least one complete field",
)
prove(
    run,
    And(dst == start * w + row * w + b, start * w <= dst, dst < (start + size) * w),
    "tile-local split lands at the global output address",
)
later, k = Ints("later k")
prove([*run, start + row < later, 0 <= k], dst < later * w + k, "distinct output rows")
prove(
    [*layout, n <= 10_000_000, n > 0, count <= 4_000_000, count > 0, count * s <= 512 << 20],
    And(n * s < 2**63, count * w <= 2**29, n + 1 < 2**63),
    "checked sizes fit 64-bit native offsets",
)
