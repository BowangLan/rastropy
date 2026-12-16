"""Check the representation and cache invariants used by the mapping argument."""

import z3 as z


def show(name, domain, assertion):
    s = z.Solver()
    s.set(timeout=15000)
    s.add(*domain)
    if s.check() != z.sat:
        raise ValueError(f"{name} has no witness or timed out")
    s.add(z.Not(assertion))
    if s.check() != z.unsat:
        raise ValueError(f"{name} has a counterexample or timed out")
    print(name, "proved")


def comparisons():
    diff, a, b = z.BitVecs("diff a b", 64)
    # Base of the fold is zero. The inductive step also works for -0.0.
    show("Accumulated XOR", [], ((diff | (a ^ b)) == 0) == z.And(diff == 0, a == b))
    show("Zero sign distinguished", [a == 0, b == 1 << 63], (a ^ b) != 0)
    columns, offset, key, flat, first, second = z.Bools("columns offset key flat first second")
    matrix_hit = z.And(z.Not(columns), offset, key, flat)
    mapping_hit = z.And(columns, key, first, second)
    show("Disjoint entry kinds", [], z.Not(z.And(matrix_hit, mapping_hit)))
    n, i, j = z.Ints("n i j")
    bounds = [1 <= n, n <= 2**24, 0 <= i, i < n, 0 <= j, j < n]
    show("Input column ranges", bounds, z.And(i < n + j, n + j < 2 * n))
    u, v = z.Ints("axis second_axis")
    both = [*bounds, 0 <= u, u < 2, 0 <= v, v < 2]
    show(
        "Interleaved output indexing",
        both,
        z.And(2 * i + u >= 0, 2 * i + u < 2 * n, (2 * i + u == 2 * j + v) == z.And(i == j, u == v)),
    )
    width, height, alt = z.Ints("width height alt")
    show(
        "Two-dimensional reconstruction",
        [height > 1, width > 1, alt > 1, n == height * width, n <= 2**24, n == height * alt],
        width == alt,
    )
    length, second = z.Ints("length second")
    show(
        "Fixed-width fields fit",
        [n >= 8192, n <= 2**24, length > 0, second > 0, 10 + length + second <= 65536],
        z.And(length < 2**32, n < 2**32, 10 + length < 65536),
    )


def capacity():
    n, k, limit, used, evicted, count = z.Ints("n k limit used evicted count")
    charge = 32 * n + k
    bounds = [1 <= n, n <= 2**24, 1 <= k, k <= 65536, 0 <= used, used <= limit, limit <= 2**30]
    show("Charge fits unsigned 32-bit arithmetic", bounds, z.And(charge > 0, used + charge < 2**32))
    show(
        "Empty queue accepts a fitting entry",
        [*bounds, used == 0, charge <= limit],
        used + charge <= limit,
    )
    # Assume the queue accounting invariant when removing its tail.
    show(
        "Eviction decreases retained bytes",
        [*bounds, 0 < evicted, evicted <= used],
        z.And(used - evicted >= 0, used - evicted < used),
    )
    show(
        "Insertion respects both limits",
        [*bounds, 0 <= count, count < 256, used + charge <= limit],
        z.And(count + 1 <= 256, 0 <= used + charge, used + charge <= 2**30),
    )


if __name__ == "__main__":
    comparisons()
    capacity()
