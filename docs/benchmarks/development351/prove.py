"""Conditional transition lemmas for borrowed callbacks and WStat prediction caches."""

from z3 import (
    And,
    Array,
    BitVec,
    BitVecSort,
    Bool,
    If,
    Implies,
    Ints,
    IntSort,
    Not,
    Or,
    Select,
    Store,
)

from docs.benchmarks.development337.prove import prove

# Heap slots encode identities. Install exactly once, then model a single
# unwind for both successful returns and exceptions. Intervening edits to
# other slots must survive. A third-party replacement must also survive.
slot, other, edit, original, replacement, new = Ints("slot other edit original replacement new")
heap = Array("heap", IntSort(), IntSort())
inside = Store(heap, slot, replacement)
during = Store(inside, edit, new)
after = If(Select(during, slot) == replacement, Store(during, slot, original), during)
prove(
    "conditional binding restoration and preservation of unrelated edits",
    [Select(heap, slot) == original, replacement != original, replacement != new],
    And(
        after == Store(heap, edit, new),
        Implies(other != slot, Select(after, other) == Select(during, other)),
    ),
)

# The external observer has an old prediction and the template. A changed
# trial writes only to a fresh or already-private map. If unchanged we may
# still be pointing at the template or old map. Model one pixel as 64 bits.
old, template, current, fresh = Ints("old template current fresh")
private = Bool("private")
changed = Bool("changed")
pixels = Array("pixels", IntSort(), BitVecSort(64))
target = If(changed, If(private, current, fresh), current)
next_private = Or(changed, private)
expected = BitVec("new_prediction", 64)
updated = If(changed, Store(pixels, target, expected), pixels)
disjoint = And(current != old, current != template)
prove(
    "prediction publication preserves the initial map and response template",
    [
        Implies(private, disjoint),
        fresh != old,
        fresh != template,
        Implies(Not(changed), Select(pixels, current) == expected),
    ],
    And(
        Select(updated, old) == Select(pixels, old),
        Select(updated, template) == Select(pixels, template),
        Select(updated, target) == expected,
        Implies(next_private, And(target != old, target != template)),
    ),
)
