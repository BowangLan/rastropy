"""Finite sorting-network checks and integer lemmas for the four-lane scan."""

import itertools

import z3 as z


def require(ok):
    if not ok:
        raise AssertionError("counterexample")


def prove(title, assumptions, claim):
    solver = z.Solver()
    solver.set(timeout=15_000)
    solver.add(*assumptions)
    require(solver.check() == z.sat)
    solver.add(z.Not(claim))
    require(solver.check() == z.unsat)
    print(title, "proved")


def split(a, shuffle, high):
    return [
        (max if high & (1 << i) else min)(x, a[p])
        for i, (x, p) in enumerate(zip(a, shuffle, strict=True))
    ]


def adjacent(a):
    return split(a, [i ^ 1 for i in range(8)], 0xAA)


def fours(a):
    return adjacent(split(a, [i ^ 2 for i in range(8)], 0xCC))


def byte(a):
    x = adjacent(a)
    x = adjacent(split(x, [i ^ 3 for i in range(8)], 0xCC))
    return fours(split(x, [7 - i for i in range(8)], 0xF0))


def merge(a):
    # Opposing registers reverse the high word on input and output.
    n = len(a)
    for i in range(n // 2):
        j = n - i - 1
        a[i], a[j] = min(a[i], a[j]), max(a[i], a[j])
    step = n // 4
    while step >= 8:
        for j in range(0, n, step * 2):
            for i in range(j, j + step):
                x, y = a[i], a[i + step]
                a[i], a[i + step] = min(x, y), max(x, y)
        step //= 2
    for j in range(0, n, 8):
        a[j : j + 8] = fours(split(a[j : j + 8], [i ^ 4 for i in range(8)], 0xF0))
    return a


def sorting():
    for a in itertools.product([0, 1], repeat=8):
        require(byte(a) == sorted(a))
    checks = 0
    for n in (8, 16, 32, 64, 128):
        # Enumerate the transition to 1 in each sorted binary half.
        halves = [[0] * k + [1] * (n - k) for k in range(n + 1)]
        for x, y in itertools.product(halves, repeat=2):
            require(merge(x + y) == sorted(x + y))
            checks += 1
    print("256 binary inputs and", checks, "sorted binary pairs verified")


def layout():
    p, q, i, j = z.Ints("p q i j")
    bounds = [p >= 1, p <= 1_000_064, i >= 0, i <= 255]
    key = 256 * p + i
    prove(
        "key and sentinel",
        bounds,
        z.And(key < 2**31 - 1, key / 256 == p, key % 256 == i),
    )
    prove(
        "key order",
        [*bounds, q >= 1, q <= 1_000_064, j >= 0, j <= 255],
        (key < 256 * q + j) == z.Or(p < q, z.And(p == q, i < j)),
    )
    n, r, left, b, lane, k = z.Ints("n r left block lane k")
    pairs = [1 <= r, r <= n, n <= 320, 0 <= left, left < r]
    start = 1 + 4 * ((r - 1) / 4)
    offset = r - start
    prove(
        "every prefix pair has a visit",
        pairs,
        z.And(start <= n, offset >= 0, offset <= 3, left + 3 - offset >= 0, left < r),
    )
    visits = [
        1 <= b,
        (b - 1) % 4 == 0,
        b <= n,
        n <= 320,
        0 <= k,
        k < b + 3,
        0 <= lane,
        lane < 4,
        b + lane <= n,
    ]
    prove(
        "unique block, lane and iteration",
        [*pairs, *visits, r == b + lane, left == k + lane - 3],
        z.And(b == start, lane == offset, k == left + 3 - offset),
    )
    prove(
        "loads, start, next and sentinel",
        visits,
        z.And(b + 6 < 328, k + 4 < 328, 3 + n + 1 < 328, k + lane < b + 3 + lane),
    )
    m, end, first, earlier = z.Ints("maximum end first earlier")
    domain = [m >= 1, m <= 1_000_064, end >= 1, end <= 1_000_064]
    prove("sentinel excludes starts before zero", domain, -2_000_000 <= end - m)
    prove(
        "strict span and monotone exit",
        [*domain, 1 <= first, first <= end, earlier <= first],
        z.And(
            (first > end - m) == (end - first < m), z.Implies(first <= end - m, earlier <= end - m)
        ),
    )


if __name__ == "__main__":
    layout()
    sorting()
