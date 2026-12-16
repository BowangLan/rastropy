"""Prove the partition boundaries and acceptance predicate for each task count."""

import z3 as z

from docs.benchmarks.development285.prove import show

BLOCK = 32768


def partition(count):
    n, row = z.Ints("n row")
    # partitions() ensures n // (4 * BLOCK) >= count.
    domain = [4 * BLOCK * count <= n, n <= 2**24]
    blocks = (n + BLOCK - 1) / BLOCK
    # Python slices clip the upper bound of the last task to the array.
    edges = [i * blocks / count * BLOCK for i in range(count + 1)]
    limits = [z.If(e < n, e, n) for e in edges]
    valid = []
    owns = []
    for i, (start, stop) in enumerate(zip(limits, limits[1:])):
        valid.extend(
            [
                start == edges[i],
                start % BLOCK == 0,
                stop - start >= 4 * BLOCK,
                stop <= n,
                16 * (stop - 1) + 15 < 2**28,
            ]
        )
        owns.append(z.If(z.And(start <= row, row < stop), 1, 0))
    show(f"{count} tasks, slices", domain, z.And(limits[0] == 0, limits[-1] == n, *valid))
    show(
        f"{count} tasks, one owner",
        domain + [0 <= row, row < n],
        z.Sum(owns) == 1,
    )
    results = [z.Bool(f"ok_{i}") for i in range(count)]
    show(
        f"{count} tasks, rejection",
        [],
        z.Not(z.And(*results)) == z.Or(*(z.Not(ok) for ok in results)),
    )


if __name__ == "__main__":
    for workers in range(2, 9):
        partition(workers)
