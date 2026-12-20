"""Check naming, row tiling, byte ranges and the interval sweep model."""

import z3 as z

from docs.benchmarks.development279.prove import prove


def names():
    # One arbitrary string. With unique keys per table, a new occurrence
    # differs from *every* earlier owner because tables are visited in order.
    count, table, last = z.Ints("count table last")
    shared = z.Bool("shared")
    domain = [
        0 <= count,
        count <= table,
        table < 512,
        z.If(count == 0, last == -1, z.And(last >= 0, last < table)),
        shared == (count >= 2),
    ]
    prove(
        "A newly encountered name is shared exactly from occurrence two",
        domain,
        z.Or(shared, last != -1) == (count + 1 >= 2),
    )
    prove("Different tables never look like a duplicate in one group", domain, last != table)
    keys = z.Array("keys", z.StringSort(), z.BoolSort())
    name = z.String("name")
    earlier = z.String("earlier")
    prove(
        "Inserting a new result name marks it without removing earlier names",
        [z.Not(keys[name]), keys[earlier]],
        z.And(
            z.Store(keys, name, True)[name],
            z.Store(keys, name, True)[earlier],
        ),
    )


def intervals():
    # Prior intervals are nonempty and the next start is at least each
    # prior start. Summarize the previous prefix by two maximum ends.
    start, lo, hi, stop = z.Ints("start lo hi stop")
    write, prior = z.Bools("write prior")
    prove(
        "Collision for bytes in start order",
        [0 <= lo, lo < hi, start >= lo, stop > start],
        z.And(z.Or(write, prior), lo < stop, start < hi)
        == z.Or(z.And(write, start < hi), z.And(prior, start < hi)),
    )
    end, wend = z.Ints("end wend")
    bounds = [0 <= wend, wend <= end, 0 <= lo, lo < hi, start >= lo]
    updated = z.If(hi > end, hi, end)
    updated_write = z.If(prior, hi, wend)
    # The previous interval at [lo, hi) has passed the conflict test.
    previous = [lo >= wend, z.Implies(prior, lo >= end)]
    prove(
        "New largest ends summarize all earlier read and write conflicts",
        [*bounds, *previous],
        z.Or(start < updated_write, z.And(write, start < updated))
        == z.Or(start < wend, z.And(write, start < end), z.And(z.Or(write, prior), start < hi)),
    )
    prove(
        "Largest write end remains bounded by largest end",
        [*bounds, *previous],
        z.And(updated_write >= wend, updated >= updated_write, updated >= end),
    )


def copying():
    n, w, s, i, j, b, d = z.Ints("rows width stride row other byte other_byte")
    domain = [
        2 <= n,
        n <= 2**24,
        1 <= w,
        w <= 256,
        w <= s,
        s <= 65536,
        0 <= i,
        i < n,
        0 <= b,
        b < w,
    ]
    src = i * s + b
    dst = i * w + b
    extent = (n - 1) * s + w
    prove("Read a byte inside the source span", domain, z.And(0 <= src, src < extent))
    prove("Write a byte in a packed column", domain, z.And(0 <= dst, dst < n * w))
    prove("Packed bytes require no more than the input span", domain, n * w <= extent)
    prove("Even a last padded byte stays below 2^40", domain, extent <= 2**40)
    prove("One dense copy has the same byte mapping", [*domain, s == w], src == dst)
    before = [0 <= j, j < n, 0 <= d, d < w, z.Or(j < i, z.And(j == i, d < b))]
    earlier = j * w + d
    prove("Distinct bytes written in increasing order", [*domain, *before], earlier < dst)
    arrivals = z.Array("arrivals", z.IntSort(), z.BitVecSort(8))
    packed = z.Array("packed", z.IntSort(), z.BitVecSort(8))
    after = z.Store(packed, dst, arrivals[src])
    prove(
        "One byte extends an equal prefix",
        [*domain, *before, earlier < dst, packed[earlier] == arrivals[j * s + d]],
        z.And(after[dst] == arrivals[src], after[earlier] == arrivals[j * s + d]),
    )
    tile = (i / 64) * 64
    prove(
        "Each row lies in its full tile or short final tile",
        domain,
        z.And(0 <= tile, tile <= i, i < z.If(tile + 64 < n, tile + 64, n)),
    )
    prove(
        "No other tile visits the same row",
        [*domain, j >= 0, j * 64 <= i, i < (j + 1) * 64],
        j * 64 == tile,
    )


if __name__ == "__main__":
    names()
    intervals()
    copying()
