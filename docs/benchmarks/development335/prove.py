"""Check the order embedding, address bounds and lower-bound interval arithmetic."""

from z3 import ULT, And, BitVec, Concat, Extract, If, Ints, Not, Or, Solver, ZeroExt, unsat


def prove(name, conditions, claim):
    solver = Solver()
    solver.add(*conditions)
    solver.add(Not(claim))
    if solver.check() != unsat:
        raise ValueError(name)
    print("Proved", name)


def precedes(x, y, lt):
    result = False
    for a, b in reversed(list(zip(x, y, strict=True))):
        result = Or(lt(a, b), And(a == b, result))
    return result


x, y = ([BitVec(f"{var}{i}", 8) for i in range(32)] for var in ("x", "y"))
for width in range(1, 5):
    a, b = x[: 8 * width], y[: 8 * width]
    packed_a, packed_b = [
        [Concat(*row[i : i + 8]) for i in range(0, len(row), 8)] for row in (a, b)
    ]
    domain = [Extract(7, 7, byte) == 0 for byte in a + b]
    prove(
        f"byte order and equality for {width * 8} packed bytes",
        domain,
        And(
            precedes(a, b, ULT) == precedes(packed_a, packed_b, lambda u, v: u < v),
            And(*[u == v for u, v in zip(a, b, strict=True)])
            == And(*[u == v for u, v in zip(packed_a, packed_b, strict=True)]),
        ),
    )

code = BitVec("code", 32)
prove(
    "low byte is lossless for an admitted UCS-4 code point",
    [Extract(31, 7, code) == 0],
    code == ZeroExt(24, Extract(7, 0, code)),
)
i, k, n, w = Ints("i k n w")
domain = [0 <= i, i < n, 0 <= k, k < w, w <= 4, n * w <= 32_000_000]
prove("column-major address is in range", domain, And(0 <= k * n + i, k * n + i < n * w))
base, length, bound = Ints("base length bound")
domain = [0 <= base, length > 1, base + length <= n, base <= bound, bound <= base + length]
half = length / 2
probe = base + half
# In sorted keys, keys[probe] < target iff probe lies before the lower bound.
new = If(probe < bound, probe, base)
prove(
    "interleaved probe is valid and preserves the lower bound in a shrinking interval",
    domain,
    And(
        0 <= probe,
        probe < n,
        1 <= length - half,
        length - half < length,
        new <= bound,
        bound <= new + length - half,
        new + length - half <= n,
    ),
)
prove(
    "final lane returns the lower bound including past the end",
    [0 <= base, base < n, base <= bound, bound <= base + 1],
    base + If(base < bound, 1, 0) == bound,
)
