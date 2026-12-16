"""Check the grid index model and exact translation of the Fermi time endpoints."""

import z3 as z


def prove(name, assumptions, conclusion):
    solver = z.Solver()
    solver.set(timeout=15000)
    solver.add(*assumptions)
    if solver.check() != z.sat:
        raise AssertionError(f"{name} has no verified witness")
    solver.add(z.Not(conclusion))
    if solver.check() != z.unsat:
        raise AssertionError(f"counterexample or incomplete proof for {name}")
    print(name, "proved")


def grid():
    n, k, i, j, r, s, p = z.Ints("n k i j r s p")
    shape = [n > 0, k > 0, n * k <= 2**26]
    point = [*shape, 0 <= i, i < n, 0 <= j, j < k]
    cell = i * k + j
    prove("In bounds, no size_t overflow", point, z.And(0 <= cell, cell < n * k, cell < 2**64))
    prove(
        "Distinct cells",
        [*point, 0 <= r, r < n, 0 <= s, s < k, cell == r * k + s],
        z.And(i == r, j == s),
    )
    prove("Row partition starts at zero", shape, 0 * k == 0)
    prove("Adjacent slices", point, i * k + k == (i + 1) * k)
    prove("Last slice ends at output length", shape, (n - 1) * k + k == n * k)
    prove("One epoch", [*point, n == 1], z.And(i == 0, cell == j))
    prove("One duration", [*point, k == 1], z.And(j == 0, cell == i))
    prove(
        "Paired branch cannot confuse an outer product",
        [*point, n * k == k],
        z.And(n == 1, i == 0, cell == j),
    )
    prove(
        "Scalar broadcast retains output index",
        [*shape, 0 <= p, p < n * k],
        z.And(p < 2**26, z.If(n * k == 1, 0, p) == p),
    )


def translated_edges():
    # Every positive normal binary64 number in [2^28,2^29) equals
    # an integer mantissa in [2^52,2^53) multiplied by 2^-24 seconds.
    # Keep a 30-second margin on both sides, as checked by photons.py.
    m = z.Int("m")
    delta = 30 * 2**24
    bounds = [2**52 + delta < m, m < 2**53 - delta]
    for sign in (-1, 1):
        shifted = m + sign * delta
        prove(
            f"Representable MET endpoint {sign * 30:+d} s",
            bounds,
            z.And(2**52 <= shifted, shifted < 2**53, shifted - m == sign * 30 * 2**24),
        )


def selection():
    # Model a closed exposure [x-d,x+d] in exact mission elapsed seconds.
    # The JD calculation is separately checked for every measured event.
    x, lo, hi, d = z.Reals("x lo hi d")
    ok = [d >= 0, lo < hi]
    inside = z.And(x - d >= lo, x + d <= hi)
    shrunk = z.And(x >= lo + d, x <= hi - d)
    prove("Closed window equals membership in shrunk interval", ok, inside == shrunk)
    prove("Short interval rejects every full window", [*ok, hi - lo < 2 * d], z.Not(inside))
    prove("Exact fit admits only midpoint", [*ok, hi - lo == 2 * d], inside == (x == lo + d))
    # An interval containing the window has started by x. No later
    # disjoint interval can have started yet. Quantify over an arbitrary
    # competing interval and over an arbitrary position in the event list.
    later = z.Real("later")
    prove(
        "Unique last start at or before event", [*ok, inside, hi < later], z.And(lo <= x, x < later)
    )
    i, n, left, right = z.Ints("i n left right")
    search = [
        0 <= i,
        i < n,
        0 <= left,
        left <= n,
        0 <= right,
        right <= n,
        (i < left) == (x < lo + d),  # searchsorted(..., side="left")
        (i < right) == (x <= hi - d),  # searchsorted(..., side="right")
    ]
    prove(
        "Slice selects all and only complete windows",
        [*ok, *search],
        z.And(left <= i, i < right) == inside,
    )


if __name__ == "__main__":
    grid()
    translated_edges()
    selection()
