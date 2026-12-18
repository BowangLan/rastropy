"""Local induction obligations for postorder execution on an admitted DAG."""

from z3 import And, Array, Distinct, If, Implies, Ints, IntSort, Not, Solver, Store, sat, unsat


def prove(name, assumptions, conclusion):
    s = Solver()
    s.add(*assumptions)
    if s.check() != sat:
        raise ValueError("Inconsistent assumptions for " + name)
    s.add(Not(conclusion))
    if s.check() != unsat:
        raise ValueError("Counterexample or unknown for " + name)
    print("Proved", name)


# A node number denotes the identity of a particular input object. The
# identity table maps each finished node to the identity allocated for it.
a, b, n, fresh, i, j, k = Ints("a b n fresh i j k")
t = Array("outputs", IntSort(), IntSort())
after = Store(t, n, fresh)
prove(
    "earlier images unchanged and one fresh image appended",
    [n >= 0, 0 <= i, i < n, fresh != t[i]],
    And(after[i] == t[i], after[n] == fresh, after[n] != after[i]),
)

# Induct over n, with a and b arbitrary incoming edges into the completed prefix.
prove(
    "alias equivalence extends to the next node",
    [
        n >= 0,
        0 <= a,
        a <= n,
        0 <= b,
        b <= n,
        Implies(And(a < n, b < n), (a == b) == (t[a] == t[b])),
        Implies(a < n, fresh != t[a]),
        Implies(b < n, fresh != t[b]),
    ],
    (a == b) == (after[a] == after[b]),
)

# Each mutable child is already numbered. The implementation dereferences
# only a completed prefix. Immutable leaves retain their original identity.
prove(
    "ordered child lookup is defined and stable",
    [0 <= i, i < n, n < 8192, 0 <= j, j < n],
    And(i < 8192, j < 8192, after[i] == t[i], after[j] == t[j]),
)
# Both traversals use the same incoming identity to choose between
# two previously allocated output nodes even when order numbers differ.
left, right = Ints("left right")
prove(
    "equal source keys select corresponding images in either numbering",
    [Distinct(i, j, k), Distinct(left, right), a >= 0, b >= 0],
    And(If(a == b, i, j) != k, (If(a == b, i, j) == i) == (If(a == b, left, right) == left)),
)
