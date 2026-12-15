"""Conditional induction steps for atomic copying and Fermi identifier packing."""

import z3 as z


def prove(name, assumptions, condition):
    solver = z.Solver()
    solver.set(timeout=10_000)
    solver.add(*assumptions)
    if solver.check() != z.sat:
        raise ValueError(f"{name} has no verified witness")
    solver.add(z.Not(condition))
    if solver.check() != z.unsat:
        raise ValueError(f"{name} has a counterexample or could not be proved")
    print(name, "proved")


def memo():
    # An arbitrary live atomic identity and the keys that the private
    # traversal is allowed to write before a call out to Python.
    ident = z.BitVecSort(64)
    atom, mutable, changed_tuple, keep = z.BitVecs("atom mutable changed_tuple keep", 64)
    empty = z.K(ident, False)
    present = z.Array("present", ident, z.BoolSort())
    prove("Fresh memo excludes atoms", [], z.Not(empty[atom]))
    for key in (mutable, changed_tuple, keep):
        prove(
            f"Memo step for {key}",
            [key != atom, z.Not(present[atom])],
            z.Not(z.Store(present, key, True)[atom]),
        )
    # Neither procedure exposes the intermediate memo to callbacks on
    # this branch. Rewriting an existing dictionary entry keeps its order.
    out = z.BitVec("out", 64)
    mapping = z.Array("memo", ident, ident)
    one = z.Store(mapping, mutable, out)
    prove("List memo final mapping", [], z.Store(one, mutable, out) == one)


def sequence():
    # Prefix invariant projected onto one arbitrary index j. Only indices
    # in [0, i) are constrained in a partial output. The symbolic arrays
    # contain object identities, including when two positions are aliases.
    src, dst = (z.Array(k, z.IntSort(), z.BitVecSort(64)) for k in ("src", "dst"))
    n, i, j = z.Ints("n i j")
    member = z.And(j >= 0, j < i)
    matches = z.Implies(member, dst[j] == src[j])
    prove("Empty prefix", [i == 0], matches)
    prove(
        "Append the original atom",
        [0 <= i, i < n, matches, 0 <= j, j < i + 1],
        z.Store(dst, i, src[i])[j] == src[j],
    )
    prove("Full slice", [i == n, 0 <= j, j < n, matches], dst[j] == src[j])
    changed = z.Bool("changed")
    prove(
        "Unchanged tuple flag",
        [z.Not(changed), 0 <= i, i < n, dst[i] == src[i]],
        z.Not(z.Or(changed, dst[i] != src[i])),
    )


def identifiers():
    run, event = z.BitVecs("run event", 32)
    packed = (z.ZeroExt(32, run) << 32) | z.ZeroExt(32, event)
    prove("RUN_ID round trip", [], z.LShR(packed, 32) == z.ZeroExt(32, run))
    prove("EVENT_ID round trip", [], packed & 0xFFFFFFFF == z.ZeroExt(32, event))


if __name__ == "__main__":
    memo()
    sequence()
    identifiers()
