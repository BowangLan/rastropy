"""Local arithmetic lemmas for the candidate filter. See PROOF.md for hypotheses."""

import z3 as z

from docs.benchmarks.development281.prove import prove


def minimum(a, b):
    return z.If(a <= b, a, b)


def counter():
    q, seen, used = z.Ints("q seen used")
    # For one ASCII code point, an occurrence consumes a query count if available.
    domain = [0 <= q, q <= 128, 0 <= seen, seen < 256, used == minimum(q, seen)]
    new = z.If(used < q, used + 1, used)
    prove("counter induction", domain, new == minimum(q, seen + 1))
    prove("remaining u8", domain, z.And(0 <= q - new, q - new <= 255))
    # Extend a partial sum over code points by one more disjoint code point.
    total, bound, pairs = z.Ints("total bound pairs")
    prove(
        "disjoint match upper bound",
        [0 <= total, total <= bound, 0 <= pairs, pairs <= q, pairs <= seen, 0 <= q, 0 <= seen],
        total + pairs <= bound + minimum(q, seen),
    )


def cutoff():
    m, n, overlap, matches = z.Ints("m n overlap matches")
    domain = [
        1 <= m,
        m <= 128,
        0 <= n,
        n <= 256,
        0 <= matches,
        matches <= overlap,
        overlap <= minimum(m, n),
    ]
    size = m + n
    prove("small products", domain, z.And(5 * minimum(m, n) <= 640, 2 * size <= 768))
    excluded = z.Or(5 * minimum(m, n) < 2 * size, 5 * overlap < 2 * size)
    # Work in units of (m+n). If the exact score is too small, the gap is
    # at least 2/5 in these units. Model a single nearest binary64 rounding.
    prove("strict cutoff gap", [*domain, excluded], 4 * size - 10 * matches >= 2)
    rounded_numerator = z.Real("rounded_numerator")
    cutoff = z.RealVal((0.8).as_integer_ratio()[0]) / (0.8).as_integer_ratio()[1]
    prove(
        "discarded ratio rounds below the Python cutoff",
        [*domain, excluded, z.Abs(rounded_numerator - 2 * matches) * 2**53 <= size],
        rounded_numerator < cutoff * size,
    )
    prove(
        "exact ties retained",
        [*domain, 5 * matches == 2 * size],
        z.Not(excluded),
    )


if __name__ == "__main__":
    counter()
    cutoff()
