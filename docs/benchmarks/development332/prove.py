"""Check selected indexing and exact-real identities. No compiler or float proof."""

import z3 as z

from docs.benchmarks.development285.prove import show


def main():
    m, pos = z.Ints("m pos")
    # partition_point on the m - 3 interior knots returns a prefix length.
    j = pos + 2
    show(
        "Knot and coefficient windows including both extrapolation regions",
        [3 <= m, m <= 1024, 0 <= pos, pos <= m - 3],
        z.And(0 <= j - 1, j + 2 < m + 3, 0 <= j - 2, j < m),
    )
    a, b, d, e, x = z.Reals("a b d e x")
    ordered = [a <= b, b < d, d <= e]
    show("Every active span is positive", ordered, z.And(d - a > 0, e - b > 0, d - b > 0))
    # Clear the positive common denominator (d-b)(d-a)(e-b).
    left = (d - x) * (d - x) * (e - b)
    center = (d - x) * (x - a) * (e - b) + (x - b) * (e - x) * (d - a)
    right = (x - b) * (x - b) * (d - a)
    show(
        "Quadratic partition of unity including extrapolation",
        ordered,
        left + center + right == (d - b) * (d - a) * (e - b),
    )
    p, q, r = z.Reals("p q r")
    blend = (d - x) * (p * (d - x) + q * (x - a)) * (e - b) + (x - b) * (
        q * (e - x) + r * (x - b)
    ) * (d - a)
    show(
        "Weighted basis equals the two-stage de Boor blend",
        ordered,
        p * left + q * center + r * right == blend,
    )
    obs, negative, positive = z.Reals("obs negative positive")
    err = z.If(x >= obs, positive, negative)
    show(
        "Asymmetric selection and sign of the squared residual",
        [positive > 0, negative > 0],
        z.And(
            err > 0,
            err == z.If(x < obs, negative, positive),
            (obs - x) * (obs - x) == (x - obs) * (x - obs),
        ),
    )


if __name__ == "__main__":
    main()
