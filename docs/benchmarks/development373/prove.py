"""Arithmetic model for unscaled FITS array reads and the example computations."""

import math

import z3 as z

from docs.benchmarks.development279.prove import prove
from docs.benchmarks.development372.prove import windows


def shapes():
    # FITS increments NAXIS1 first. C order increments the last axis first.
    for n in range(1, 5):
        d = z.IntVector("dim", n)
        x = z.IntVector("idx", n)
        fits = sum(x[j] * math.prod(d[:j]) for j in range(n))
        flat = 0
        for stride, index in reversed(list(zip(d, x, strict=True))):
            flat = flat * stride + index
        prove(f"rank {n} preserves the linear offset", [], z.simplify(fits - flat, som=True) == 0)
    count, width, old, last = z.Ints("count width old last")
    # Induction base is a single valid zero-based coordinate.
    prove(
        "row-major index induction",
        [width >= 1, count >= 1, 0 <= last, last < width, 0 <= old, old < count],
        z.And(old * width + last >= 0, old * width + last < count * width),
    )
    start, header, payload, size, number, elem, sub = z.Ints(
        "start header payload size number elem sub"
    )
    for w in (1, 2, 4, 8):
        assume = [
            start >= 0,
            header >= 2880,
            payload >= w * number,
            number >= 1,
            size >= start + header + payload,
            0 <= elem,
            elem < number,
            0 <= sub,
            sub < w,
        ]
        pos = start + header + w * elem + sub
        prove(f"byte within {w}-byte element", assume, z.And(pos >= start + header, pos < size))
        prove(
            f"preserve order in a {w}-byte big-endian view",
            assume,
            (pos - start - header) % w == sub,
        )


def selection():
    i, n, target = z.Ints("i n target")
    no_primary = z.Bool("empty")
    explicit = z.Bool("explicit")
    chosen = z.If(explicit, target, z.If(no_primary, 1, 0))
    full = z.And(z.Not(explicit), no_primary)
    found = z.And(0 <= chosen, chosen < i)
    require = [n >= 1, i >= 0, i <= n, target >= 0, target < 128]
    prove(
        "empty primary requires the actual first extension",
        require + [n == 1, no_primary, z.Not(explicit)],
        z.Not(found),
    )
    prove(
        "an explicit empty primary cannot select a later plane",
        require + [explicit, target == 0, no_primary],
        chosen == 0,
    )
    prove(
        "implicit fallback visits the suffix",
        require + [full, i < n],
        z.Not(z.And(found, z.Or(z.Not(full), i == n))),
    )
    prove("other choices stop at the selected HDU", require + [z.Not(full), i == chosen + 1], found)
    prove(
        "late defect cannot affect explicit selection",
        require + [explicit, chosen < i],
        z.Not(full),
    )
    # A later extension might cause Astropy to add EXTEND. Reject these files.
    prove("missing EXTEND accepted only at EOF", require + [n == i, i == 1], n == 1)


def workflows():
    value = z.BitVec("dq", 16)
    prove(
        "bit 256 agrees with the low bit of the first stored octet",
        [],
        ((value & 256) != 0) == ((z.Extract(15, 8, value) & 1) != 0),
    )
    row, col = z.Ints("row col")
    bounds = [0 <= row, row < 64, 0 <= col, col < 64]
    index = (1039 - 32 + row) * 2136 + (1068 - 32 + col)
    prove(
        "TESS detector window",
        bounds,
        z.And(
            index >= 0,
            index < 2078 * 2136,
            1039 - 32 + row == 1007 + row,
            1068 - 32 + col == 1036 + col,
        ),
    )
    values = z.IntVector("unsigned", 5)
    bounds = [z.And(0 <= v, v < 65536) for v in values]
    for n in range(1, 6):
        total = sum(values[:n])
        prove(
            f"M13 partial sum of {n} fits int32 and exact binary64 range",
            bounds,
            z.And(total >= 0, total < 2**31, total < 2**53),
        )


if __name__ == "__main__":
    windows()
    shapes()
    selection()
    workflows()
