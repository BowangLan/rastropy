"""Check the recurrence, integer layout, and conditional numerical implications."""

import z3 as z


def prove(name, assumptions, result):
    solver = z.Solver()
    solver.set(timeout=15000)
    solver.add(*assumptions)
    if solver.check() != z.sat:
        raise AssertionError(f"{name} has no witness or solver timeout")
    solver.add(z.Not(result))
    if solver.check() != z.unsat:
        raise AssertionError(f"{name} failed or timed out")
    print(name, "proved")


def occupied():
    p, q, n = z.Ints("p q n")

    def address(pos):
        return pos / 4096, (pos / 64) % 64, pos % 64

    def rank(pos):
        page, word, bit = address(pos)
        return (64 * page + word) * 64 + bit

    page, word, bit = address(p)
    domain = [1 <= p, p < n, n <= 32768 + 64 + 1]
    prove(
        "Every occupied position fits and decodes",
        domain,
        z.And(
            page >= 0,
            page < (n + 4095) / 4096,
            64 * page + word < (n + 63) / 64,
            0 <= word,
            word < 64,
            0 <= bit,
            bit < 64,
            rank(p) == p,
        ),
    )
    prove(
        "Hierarchical traversal is sorted and unique",
        [*domain, p < q, q < n],
        rank(p) < rank(q),
    )
    prove(
        "Maximum additional payload in bytes",
        domain,
        n * 16 + 8 * ((n + 63) / 64 + (n + 4095) / 4096) <= 529512,
    )
    masks = z.BitVec("masks", 64)
    bitmask = z.BitVec("bitmask", 64)
    mark = masks | bitmask
    prove("Marking a collision is idempotent", [], mark | bitmask == mark)
    for width in (16, 64):
        x = z.BitVec("x", width)
        rest = x & (x - 1)
        removed = x ^ rest
        prove(
            f"Remove exactly the lowest set bit in {width} bits",
            [x != 0],
            z.And(
                z.ULT(rest, x),
                rest & x == rest,
                removed != 0,
                removed & (removed - 1) == 0,
                (removed - 1) & x == 0,
            ),
        )


def dense():
    mask = z.BitVec("mask", 16)
    order = (mask & 0x9999) | ((mask & 0x2222) << 1) | z.LShR(mask & 0x4444, 1)
    prove(
        "Unpack lanes back into increasing start order",
        [],
        z.And(
            *[
                z.Extract(i, i, order) == z.Extract(j, j, mask)
                for group in range(4)
                for lane, source in enumerate([0, 2, 1, 3])
                for i, j in [(4 * group + lane, 4 * group + source)]
            ]
        ),
    )
    count, width, i = z.Ints("count width i")
    size = count - width
    grid = [1 <= width, width < count, 0 <= i, i < size]
    full, partial = 16 * (size / 16), 4 * (size / 4)
    prove(
        "Complete groups, last quartets and scalar tail",
        grid,
        z.And(
            full <= partial,
            partial - full <= 12,
            partial <= size,
            size - partial <= 3,
            z.Implies(i < full, 16 * (i / 16) + 15 + width < count),
            z.Implies(z.And(i >= full, i < partial), 4 * (i / 4) + 3 + width < count),
            i + width < count,
        ),
    )
    old, new, score = z.Reals("old new score")
    prove("Earlier strict rejection stays strict", [score < old, old <= new], score < new)


def folding():
    u = z.Q(1, 2**53)
    margin = z.Q(1, 2**49)
    relative = z.Q(3, 10**15)
    prove(
        "Widened reciprocal brackets the exact reciprocal",
        [],
        z.And((1 + u) ** 2 * (1 - margin) < 1, (1 - u) ** 2 * (1 + margin) > 1),
    )
    prove(
        "Three normal relative roundings fit the quotient budget",
        [],
        z.And(
            (1 - u) ** 3 * (1 - margin) > 1 - relative,
            (1 + u) ** 3 * (1 + margin) < 1 + relative,
        ),
    )
    a, b, v = z.Reals("a b v")
    c = z.ToInt(a)
    prove(
        "Cycle test implies identical floor",
        [a >= 0, a <= v, v <= b, b < c + 1],
        z.ToInt(v) == c,
    )

    def trunc(x):
        return z.If(x < 0, -z.ToInt(-x), z.ToInt(x))

    prove(
        "Matching endpoint truncations include either sign",
        [z.Or(z.And(a <= v, v <= b), z.And(b <= v, v <= a)), trunc(a) == trunc(b)],
        trunc(a) == trunc(v),
    )
    # pc is the exact product of the tentative cycle and period.
    p, step, x, pc, product, phase = z.Reals("p step x pc product phase")
    eta = z.Q(1, 10**300)
    domain = [
        0 <= x,
        x <= 10**7,
        p > z.Q(1, 10**6),
        p <= 10001 * 10**8,
        step >= z.Q(15624, 10**12),
        p <= 1000001 * step,
        pc >= 0,
        pc <= x * (1 + relative) + p * eta,
        pc >= x * (1 - relative) - p * (1 + eta),
    ]
    prove(
        "Tentative cycle leaves exact space for an increment",
        domain,
        pc < (10**13 + 1) * p,
    )
    prove(
        "Tentative and replayed bins fit signed conversion",
        [
            *domain,
            (1 - u) * pc - eta <= product,
            product <= (1 + u) * pc + eta,
            phase >= (x - product) - u * z.Abs(x - product) - eta,
            phase <= (x - product) + u * z.Abs(x - product) + eta,
        ],
        z.Abs(phase) * (1 + relative) + eta * step < 1000006 * step,
    )


def residual():
    # For a nonpositive rounded residual define g = y - w*m, M = w*abs(m).
    m, g, y_abs, h = z.Reals("M g y_abs H")
    tiny = z.Q(1, 10**200)
    error = z.Q(1, 10**14) * m + tiny
    nonpositive = [m >= 0, g >= -error, y_abs >= 0, y_abs <= m + z.Abs(g)]
    upper = z.Q(1, 10**12) * m + z.Q(1, 10**170)
    prove(
        "Wrong-sign residual limits any nonnegative depth",
        [*nonpositive, h >= 0, h <= -g + z.Q(1, 10**13) * (m + y_abs) + z.Q(1, 10**180)],
        h <= upper,
    )
    delta = z.Q(1, 10**160)
    prove(
        "Squared depth bound",
        [m >= 0, 0 <= h, h <= upper],
        h**2 <= z.Q(2, 10**24) * m**2 + delta,
    )
    t, w, h2, m2, right = z.Reals("T Z H2 M2 R")
    prove(
        "Nonpositive residual cannot hide a winner or tie",
        [
            t >= z.Q(2, 10**116),
            0 <= w,
            w <= t,
            m2 >= 0,
            h2 >= 0,
            h2 <= z.Q(2, 10**24) * m2 + delta,
            right <= w - z.Q(5, 10**8) * t - z.Q(5, 10**13) * m2 + delta,
            right > 0,
        ],
        h2 < (1 - z.Q(2, 10**12)) * w - delta,
    )


if __name__ == "__main__":
    occupied()
    dense()
    folding()
    residual()
