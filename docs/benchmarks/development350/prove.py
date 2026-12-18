"""Check the insertion and work bounds for the stable byte permutation."""

from z3 import And, If, Implies, Ints, Not, Solver, unsat


def prove(assumptions, claim, name):
    solver = Solver()
    solver.set(timeout=20000)
    solver.add(*assumptions, Not(claim))
    if solver.check() != unsat:
        raise AssertionError(name)
    print("Proved", name)


# The sorted prefix [0,i) is extended by inserting source i at p.
i, p, a, b, j, x, y, z = Ints("i p a b j x y z")
prefix = [0 <= i, i < 32_000_000, 0 <= p, p <= i]


def dest(k):
    return If(k < p, k, k + 1)


def src(k):
    return If(k < p, k, k - 1)


prove(
    prefix + [0 <= a, a < i],
    And(0 <= dest(a), dest(a) <= i, dest(a) != p, src(dest(a)) == a),
    "no old row is lost or collides with the new one",
)
prove(
    prefix + [0 <= j, j <= i, j != p],
    And(0 <= src(j), src(j) < i, dest(src(j)) == j),
    "every output position other than p has an old source",
)
prove(prefix + [0 <= a, a < b, b < i], dest(a) < dest(b), "old rows preserve relative order")
# x and y are ordered prefix ranks. z is the new rank. A shift
# crosses only strictly greater keys. The stop test is non-strict.
prove([x <= y, y <= z], x <= z, "a successful stop leaves all earlier keys at most z")
prove([x <= y, z < x], z < y, "keys beyond a shifted key are strictly greater")
prove(
    prefix + [0 <= a, a < i, If(a < p, x <= z, z < x)],
    And(Implies(x == z, dest(a) < p), Implies(dest(a) > p, x > z)),
    "equal old keys precede the new key",
)
shifts, comparisons, n = Ints("shifts comparisons n")
prove(
    prefix + [i < n, n <= 32_000_000, 0 <= shifts, shifts <= i + 64, comparisons <= shifts + i + 1],
    And(comparisons <= 2 * n + 63, shifts + 1 < 2**31),
    "linear comparison budget including a possible failed shift",
)
stride, width, byte = Ints("stride width byte")
prove(
    prefix
    + [
        i < n,
        n <= 32_000_000,
        1 <= width,
        width <= stride,
        stride <= 4096,
        0 <= byte,
        byte < width,
    ],
    And(i * stride + byte < (n - 1) * stride + width, n * stride < 2**63),
    "every byte falls in the checked span on a 64-bit host",
)
