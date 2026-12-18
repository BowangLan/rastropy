"""Real-arithmetic identities, buffer bounds and conditional cache transitions."""

from z3 import And, Bool, If, Ints, Not, Or, Reals, Solver, unsat


def prove(name, premises, claim):
    solver = Solver()
    solver.set(timeout=15000)
    solver.add(*premises, Not(claim))
    status = solver.check()
    if status != unsat:
        raise AssertionError((name, status, solver))
    print("No counterexample for", name)


def main():
    # The region has a single pixel in each spectral plane.
    n, i, k, j, m = Ints("bins lane row other_lane other_row")
    one = [1 <= n, n <= 2**20, 0 <= i, i < n, 0 <= k, k < 4]
    prove(
        "four rows, final byte",
        one,
        And(0 <= k * n + i, k * n + i < 4 * n, (k * n + i) * 8 + 7 < 2**25),
    )
    prove(
        "disjoint lanes",
        [*one, 0 <= j, j < n, 0 <= m, m < 4, Or(k != m, i != j)],
        k * n + i != m * n + j,
    )

    a, on, off, s, d, b = Reals("alpha on off signal sqrt_disc background")
    factor = a * (1 + a)
    c = a * (on + off) - (1 + a) * s
    disc = c * c + 4 * factor * off * s
    shifted = a * (on + off) + (1 + a) * s
    prove("second discriminant form", [], disc == shifted * shifted - 4 * factor * on * s)
    counts = [a > 0, on >= 0, off >= 0]
    prove("nonnegative discriminant, nonnegative signal", [*counts, s >= 0], disc >= 0)
    prove("nonnegative discriminant, negative signal", [*counts, s < 0], disc >= 0)
    solution = [*counts, d >= 0, d * d == disc, 2 * factor * b == c + d]
    prove("profile quadratic", solution, factor * b * b - c * b - off * s == 0)
    prove("profiled background", solution, b >= 0)
    prove("profiled ON mean", solution, s + a * b >= 0)
    prove("positive OFF log argument", [*solution, off > 0], b > 0)
    prove("positive ON log argument", [*solution, on > 0], s + a * b > 0)

    # Abstract map identity is outside this model. The observable is its
    # numeric prediction at a fixed response template and exact normalization.
    norm, anchor, previous, response, cached = Reals("norm anchor previous response cached")
    supported = Bool("kernel_accepted")
    native = And(supported, anchor != 0, norm != 0, norm != anchor)
    scaled = response * (norm / anchor)
    updated = If(norm == previous, cached, scaled)
    prove(
        "unchanged value or renormalization",
        [native, cached == response * (previous / anchor)],
        updated == scaled,
    )
    prove(
        "zero or template refresh delegates",
        [Or(norm == 0, norm == anchor, anchor == 0)],
        Not(native),
    )


if __name__ == "__main__":
    main()
