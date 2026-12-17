"""Prove real inequalities used by the discard test and large alternating-data oracle."""

import z3 as z


def prove(name, assumptions, claim):
    solver = z.SolverFor("QF_NRA")
    solver.set(timeout=15_000)
    solver.add(*assumptions)
    if solver.check() != z.sat:
        raise AssertionError(f"empty or unknown assumptions in {name}")
    solver.add(z.Not(claim))
    status = solver.check()
    if status != z.unsat:
        raise AssertionError(f"{name} failed with {status}")
    print("proved", name)


def main():
    # Multiply by 2*a*b*(a+b), strictly positive for admitted nonempty blocks.
    a, b, u, v = z.Reals("a b u v")
    gap = u * u * b * (a + b) + v * v * a * (a + b) - (u + v) ** 2 * a * b
    prove("split gain", [a > 0, b > 0], z.And(gap == (b * u - a * v) ** 2, gap >= 0))

    # All errors relative to the saved prefixes, scaled by d*M. The two
    # comparison additions cost at most 12 units since e <= d.
    pi, pj, p, fij, fjk, fik, unit = z.Reals("pi pj p fij fjk fik unit")
    ij, ik, jk = z.Reals("ij ik jk")
    prove(
        "discard preserves every later winner under the stated errors",
        [
            unit > 0,
            p >= 0,
            fik <= fij + fjk,
            z.Abs(ij - (pi + fij - p)) <= 10 * unit,
            z.Abs(ik - (pi + fik - p)) <= 10 * unit,
            z.Abs(jk - (pj + fjk - p)) <= 10 * unit,
            ij + p + 120 * unit - 12 * unit < pj,
        ],
        ik < jk,
    )
    m, count = z.Reals("length ones")
    # For alternating 0/1, twice length times the unpenalized splitting
    # gain equals count * (m - count). Allow either parity of m.
    prove(
        "singleton gain before charging one sixty-fourth per extra block",
        [m >= 2, m - 1 <= 2 * count, 2 * count <= m + 1],
        4 * count * (m - count) >= m * (m - 1),
    )


if __name__ == "__main__":
    main()
