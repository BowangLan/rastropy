"""Arithmetic model for streamed trial-major grids and reduction order."""

import z3 as z

from docs.benchmarks.development285.prove import show
from docs.benchmarks.development292.prove import cache, layout


def grids():
    # A slice of rows has a fixed width, the number of bins in one spectrum.
    trials, width, rows, step, lo = z.Ints("trials width rows step lo")
    cells = trials * width
    limit = 2**18
    domain = [
        1 <= trials,
        trials <= 101,
        1 <= rows,
        rows <= 1024,
        1 <= width,
        width <= 1024,
        0 <= lo,
        lo < rows,
        0 <= step,
        step * cells <= limit,
        (step + 1) * cells > limit,
    ]
    show("At least one complete spectrum", domain, step >= 1)
    hi = z.If(lo + step <= rows, lo + step, rows)
    show(
        "Complete slice and decreasing remainder",
        domain,
        z.And(lo < hi, hi <= rows, hi - lo <= step, rows - hi < rows - lo),
    )
    # Bound the flattened trial offset by the stride and checked output budget.
    size, n, v, p, lane = z.Ints("size n v p lane")
    domain = [
        size >= 1,
        n >= 1,
        n <= 101,
        n * size <= limit,
        v >= 0,
        v < n,
        p >= 0,
        p < 2,
        lane >= 0,
        lane < size,
    ]
    off = (2 * v + p) * size + lane
    show(
        "Trial-major address below four MiB",
        domain,
        z.And(off >= 0, off < 2 * n * size, 8 * (off + 1) <= 2**22),
    )
    i, j = z.Ints("i j")
    show(
        "Neighboring row slices visit consecutive observations",
        [0 <= i, i < j, j <= rows, rows <= 1024],
        i + (j - i - 1) + 1 == j,
    )
    # Treat a rounded scalar addition as uninterpreted. Never reassociate.
    add = z.Function("add", z.IntSort(), z.IntSort(), z.IntSort())
    previous, term = z.Ints("previous term")
    vector = z.Array("acc", z.IntSort(), z.IntSort())
    terms = z.Array("terms", z.IntSort(), z.IntSort())
    updated = z.Store(vector, v, add(vector[v], terms[v]))
    show(
        "One lane extends the same left fold",
        domain + [vector[v] == previous, terms[v] == term],
        updated[v] == add(previous, term),
    )


if __name__ == "__main__":
    layout()
    cache()
    grids()
