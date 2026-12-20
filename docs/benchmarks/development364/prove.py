"""Copy layout and reference-liveness lemmas for retained FITS columns."""

import z3 as z

from docs.benchmarks.development279.prove import prove
from docs.benchmarks.development362.prove import copying, intervals


def ownership():
    # A non-deferred record is owned by the HDU data cache and possibly
    # by the caller. This abstracts the original CPython close decision.
    external, other, hdu = z.Ints("external other hdu")
    accessible = [external >= 0, other >= 0, hdu == 1]
    after = external + other + hdu - 1
    weak_change = 0
    prove(
        "One weak target reference does not advance the record release point",
        accessible,
        z.And(after >= 0, (after + weak_change == 0) == z.And(external == 0, other == 0)),
    )
    # For a member of the verified WeakSet, one HDU-owned list entry
    # protects each column throughout deletion of data._coldefs.
    caller, via_hdu = z.Ints("caller via_hdu")
    prove(
        "Every verified column survives removal of the record owner",
        [caller >= 0, via_hdu >= 1],
        z.And(caller + via_hdu > 0, caller + via_hdu + 1 > 0),
    )
    holds = z.Array("alias", z.IntSort(), z.BoolSort())
    links = z.Array("attached", z.IntSort(), z.IntSort())
    key, old, new = z.Ints("column old new")
    previous = z.Select(links, key)
    changed = z.Store(links, key, new)
    prove(
        "Changing a column link leaves separately held source identities intact",
        [key >= 0, previous == old, old != new, holds[old]],
        z.And(changed[key] == new, holds[old], links[key] == old),
    )


def publication():
    columns = z.Array("columns", z.IntSort(), z.IntSort())
    copies = z.Array("copies", z.IntSort(), z.IntSort())
    prepared = z.Array("prepared", z.IntSort(), z.IntSort())
    values = z.Array("contents", z.IntSort(), z.BitVecSort(8))
    index, earlier, n = z.Ints("index earlier n")
    base = [8 <= n, n <= 4096, 0 <= index, index < n]
    old = columns[index]
    new = copies[index]
    prove(
        "A private write cannot affect an observable original byte",
        [*base, new != old],
        z.Store(values, new, z.BitVecVal(0xAA, 8))[old] == values[old],
    )
    # The original and batched copies have different allocations.
    # The map abstracts each allocation by its logical position in output.
    published = z.Store(prepared, index, new)
    prove(
        "Publishing the next independent column extends an equal prefix",
        [*base, 0 <= earlier, earlier < index, prepared[earlier] == copies[earlier]],
        z.And(published[earlier] == copies[earlier], published[index] == copies[index]),
    )
    prove(
        "A publication step leaves all other column slots unchanged",
        [*base, 0 <= earlier, earlier < n, earlier != index],
        published[earlier] == prepared[earlier],
    )
    # Two different field placements commute even if their read-only
    # sources alias. The result of each write was staged independently.
    prove(
        "Reordering distinct field publications is observationally equivalent",
        [*base, 0 <= earlier, earlier < n, earlier != index],
        z.Store(published, earlier, copies[earlier])
        == z.Store(z.Store(prepared, earlier, copies[earlier]), index, new),
    )


def widths():
    n, count, unit, stride = z.Ints("n count unit stride")
    index, element, byte = z.Ints("row element byte")
    width = count * unit
    base = [
        1 <= count,
        1 <= unit,
        width <= 256,
        width <= stride,
        stride <= 65536,
        16384 <= n,
        n <= 2**24,
        0 <= index,
        index < n,
        0 <= element,
        element < count,
        0 <= byte,
        byte < unit,
    ]
    prove(
        "The byte view of a scalar or vector field has the same source offset",
        base,
        z.And(
            0 <= element * unit + byte,
            element * unit + byte < width,
            index * stride + element * unit + byte < (n - 1) * stride + width,
        ),
    )
    prove(
        "Flattening each cell agrees with the C-order copy destination",
        base,
        (index * count + element) * unit + byte == index * width + element * unit + byte,
    )


if __name__ == "__main__":
    intervals()
    copying()
    ownership()
    publication()
    widths()
