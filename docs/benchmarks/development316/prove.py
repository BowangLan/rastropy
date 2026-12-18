"""Check indexing and operation order without assuming real-number algebra."""

from z3 import ULE, And, BitVec, BitVecSort, Function, Ints, Not, Solver, unsat

WORD = BitVecSort(64)
add, mul, sub, div = (Function(op, WORD, WORD, WORD) for op in ("add", "mul", "sub", "div"))
x = BitVec("input", 64)


def prove(ok, *assumptions):
    s = Solver()
    s.set(timeout=10000)
    s.add(*assumptions, Not(ok))
    if s.check() != unsat:
        raise AssertionError(s)


def reference(c, kind):
    # One symbolic input element. Integer operands are labels for the same
    # exactly representable constant in both graphs, not binary64 encodings.
    if kind == "power":
        r = c[-1]
        for i in range(2, len(c) + 1):
            r = add(c[-i], mul(r, x))
        return r
    twice = mul(2, x)
    a, b = c[-2:]
    n = len(c)
    for i in range(3, len(c) + 1):
        tmp = a
        n -= 1
        if kind == "chebyshev":
            a = sub(c[-i], b)
            b = add(tmp, mul(b, twice))
        if kind == "hermite":
            a = sub(c[-i], mul(b, 2 * (n - 1)))
            b = add(tmp, mul(b, twice))
        if kind == "legendre":
            a = sub(c[-i], div(mul(b, n - 1), n))
            b = add(tmp, div(mul(mul(b, x), 2 * n - 1), n))
    return add(a, mul(b, twice if kind == "hermite" else x))


def lane(c, kind):
    d = len(c) - 1
    b = c[d]
    if kind == "power":
        for v in reversed(c[:d]):
            b = add(v, mul(b, x))
        return b
    a = c[d - 1]
    for j in range(d, 1, -1):
        saved = a
        if kind == "legendre":
            a = sub(c[j - 2], div(mul(b, j - 1), j))
            b = add(saved, div(mul(mul(b, x), 2 * j - 1), j))
        else:
            a = sub(c[j - 2], mul(b, 2 * (j - 1)) if kind == "hermite" else b)
            b = add(saved, mul(b, mul(2, x)))
    return add(a, mul(b, mul(2, x) if kind == "hermite" else x))


def main():
    for degree in range(1, 17):
        c = [BitVec(f"c{i}", 64) for i in range(degree + 1)]
        for kind in ("chebyshev", "power", "legendre", "hermite"):
            prove(reference(c, kind) == lane(c, kind))
        if degree == 3:
            twice = mul(2, x)
            b = add(c[2], mul(c[3], twice))
            fast = add(sub(c[0], b), mul(add(sub(c[1], c[3]), mul(b, twice)), x))
            prove(fast == reference(c, "chebyshev"))

    n, i, j, d, r, t = Ints("n i j degree row column")
    bounds = [256 <= n, n <= 2**25, 0 <= i, i < n]
    prove(
        And(i == 8 * (i / 8) + i % 8, 0 <= i % 8, i % 8 < 8, (i < n / 8 * 8) == (i / 8 < n / 8)),
        *bounds,
    )
    base = [*bounds, 1 <= d, d <= 16, n * (d + 1) <= 2**25, j >= 0, j <= d]
    prove(And(0 <= j * n + i, 8 * (j * n + i) + 7 < 2**28), *base)
    prove(And(0 <= (j - 2) * n + i, (j - 1) * n + i < j * n), *base, j >= 2)
    prove(And(r == j, t == i), *base, r >= 0, r <= d, t >= 0, t < n, j * n + i == r * n + t)
    word = BitVec("raw", 64)
    mag = word & ((1 << 63) - 1)
    prove(ULE(mag, 0x7FEFFFFFFFFFFFFF), ULE(mag, 0x54B249AD2594C37D))

    # Each intermediate rounded operation is bounded by 2*|exact|+1.
    # State and coefficients start below 2^333. Bound each step, including
    # the Legendre factors 2*j-1 <= 31 and j-1 <= 15 and divisor >= 1.
    def rounded(v):
        return 2 * v + 1

    limit = 2**333
    for _ in range(16):
        p = rounded(limit * 2**20)
        twice = rounded(2 * 2**20)
        products = max(rounded(limit * twice), rounded(p * 31))
        b = rounded(limit + rounded(products))
        a = rounded(limit + rounded(rounded(limit * 30)))
        column = rounded(rounded(products + rounded(limit * 30)))
        if max(a, b, column, products) >= limit * 2**32:
            raise AssertionError("envelope")
        limit *= 2**32
    if limit >= 2**1023:
        raise AssertionError("overflow")
    print("65 ordered recurrence graphs, 5 index/word lemmas and 16 magnitude bounds checked")


if __name__ == "__main__":
    main()
