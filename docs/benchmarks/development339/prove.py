"""Prove the state updates under the assumptions in PROOF.md, independently of Rust."""

import z3 as z


def prove(name, premises, result):
    s = z.Solver()
    s.set(timeout=10000)
    s.add(*premises)
    if s.check() != z.sat:
        raise RuntimeError(name + " needs satisfiable assumptions")
    s.add(z.Not(result))
    if s.check() != z.unsat:
        raise RuntimeError(name + " could not be proved")
    print(name, "satisfiable premises, no counterexample")


def occurrence():
    # An empty sequence means no positions for this keyword. A lookup at
    # any queried key specifies the filtered list inductively.
    i, key, query = z.Ints("i key query")
    seq = z.SeqSort(z.IntSort())
    index = z.Array("index", z.IntSort(), seq)
    prefix = z.Const("prefix", seq)
    step = z.Store(index, key, z.Concat(index[key], z.Unit(i)))
    prove("empty header", [], z.K(z.IntSort(), z.Empty(seq))[query] == z.Empty(seq))
    assume = [i >= 0, i < 262144, index[query] == prefix, z.Length(prefix) <= i]
    expected = z.If(key == query, z.Concat(prefix, z.Unit(i)), prefix)
    prove("keyword positions", assume, step[query] == expected)
    prove("position count", assume, z.Length(step[query]) <= i + 1)
    prove(
        "duplicate order",
        [*assume, key == query, z.Length(prefix) > 0],
        z.And(z.PrefixOf(prefix, step[query]), step[query][z.Length(prefix)] == i),
    )


def shallow():
    # Objects are represented by identities. A dictionary maps names to
    # references (including an absent sentinel), and an update changes one key.
    src, first, second, field, query, replacement = z.Ints(
        "src first second field query replacement"
    )
    heap = z.Array("heap", z.IntSort(), z.ArraySort(z.IntSort(), z.IntSort()))
    copied = z.Store(z.Store(heap, first, heap[src]), second, heap[src])
    changed = z.Store(copied, first, z.Store(copied[first], field, replacement))
    prove(
        "shallow aliases",
        [z.Distinct(src, first, second)],
        z.And(
            copied[first][query] == heap[src][query],
            changed[src] == heap[src],
            changed[second] == heap[src],
            changed[first][query] == z.If(query == field, replacement, heap[src][query]),
        ),
    )


def materialize():
    # Slots 0..3 denote keyword, value, comment and spelling.
    # Treat the reference parse as an oracle, with 0 denoting missing.
    old, parsed = (z.Array(n, z.IntSort(), z.IntSort()) for n in ("old", "parsed"))
    field = z.Int("field")
    updated = old
    for pos in (0, 3, 1, 2):
        updated = z.If(
            old[1 if pos == 3 else pos] == 0, z.Store(updated, pos, parsed[pos]), updated
        )
    assume = [z.Implies(old[1] == 0, old[3] == 0), *(parsed[n] != 0 for n in range(4))]
    valid = z.And(field >= 0, field < 4)
    expected = z.If(
        z.And(valid, old[field] == 0, z.Or(field != 3, old[1] == 0)), parsed[field], old[field]
    )
    prove("lazy fields and untouched state", assume, updated[field] == expected)
    prove("ready before indexing", [*assume, field >= 0, field <= 2], updated[field] != 0)


if __name__ == "__main__":
    occurrence()
    shallow()
    materialize()
