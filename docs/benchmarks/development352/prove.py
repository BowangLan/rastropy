"""Check the real-arithmetic implications of the return guard and error budgets."""

from z3 import Abs, And, If, Ints, Not, Q, Reals, Solver, sat, unsat


def prove(name, assumptions, conclusion):
    solver = Solver()
    solver.set(timeout=15000)
    solver.add(*assumptions)
    # Explicitly avoid a proof by inconsistent hypotheses.

    if solver.check() != sat:
        raise RuntimeError("Unreachable model " + name)
    solver.add(Not(conclusion))
    if solver.check() != unsat:
        raise RuntimeError("Unproved " + name)
    print("Proved", name)


# Return test uses positive depth for TAN and a positive length for SIN.
r2, depth, norm = Reals("radius_squared depth length")
prove(
    "interior of the orthographic disk",
    [0 <= r2, r2 <= Q(1, 256), depth >= 0, depth * depth == 1 - r2],
    depth > Q(99, 100),
)
prove(
    "positive normalization on the near hemisphere",
    [depth >= Q(99, 100), norm >= 0, norm * norm >= depth * depth],
    norm >= Q(99, 100),
)
u, v, k = Reals("input_plane ray_component denominator")
tolerance = Q(1, 10**9)
prove(
    "cross-multiplied comparison implies the residual bound",
    [k >= Q(99, 100), Abs(v - u * k) <= tolerance * k],
    Abs(v / k - u) <= tolerance,
)

# One arbitrary row of the inverse linear map is enough for both axes.
# Widen the actual 500000 bound for the model's matrix conversion error.
a, b, ex, ey, dx, dy, pixel_error = Reals("a b ex ey dx dy pixel_error")
prove(
    "original one-pixel rejection is impossible under the stated error bounds",
    [
        Abs(a) + Abs(b) <= 510000,
        Abs(ex) <= tolerance,
        Abs(ey) <= tolerance,
        Abs(dx) <= Q(1, 10**7),
        Abs(dy) <= Q(1, 10**7),
        Abs(pixel_error) <= Q(1, 64),
    ],
    Abs(a * (ex + dx) + b * (ey + dy) + pixel_error) < Q(7, 100),
)

# For the cache, no successful pixel can require a new NaN under
# Reproject's strict greater-than-one rejection on either axis.
old, new, first = Ints("old new first")
x, y = Reals("error_x error_y")
prove(
    "accepted positions preserve the forward bits and rejection count",
    [Abs(x) < Q(7, 100), Abs(y) < Q(7, 100), first >= 0],
    And(
        If((Abs(x) > 1) | (Abs(y) > 1), new, old) == old,
        If((Abs(x) > 1) | (Abs(y) > 1), first + 1, first) == first,
    ),
)
