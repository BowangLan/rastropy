"""Independent integer polynomial checks and the real native size boundary."""

import argparse
import json
from fractions import Fraction

import numpy as np
from astropy.modeling import models

import rastropy as rt

CLASSES = (models.Chebyshev1D, models.Polynomial1D, models.Legendre1D, models.Hermite1D)


def require(ok):
    if not ok:
        raise AssertionError("boundary or oracle mismatch")


def exact(kind, x):
    # Ascending basis functions using exact rational arithmetic. No
    # Clenshaw or Horner evaluation, no call into either implementation.
    col = [Fraction(1), Fraction(x * (2 if kind == 3 else 1))]
    for k in range(2, 17):
        a, b = col[-2:]
        col.append(
            (
                2 * x * b - a,
                b * x,
                ((2 * k - 1) * x * b - (k - 1) * a) / k,
                2 * x * b - 2 * (k - 1) * a,
            )[kind]
        )
    return col


def legendre(c, x):
    # Round after each arithmetic operation in the order used by Astropy.
    # Fraction does not distinguish signed zero. Check signs against stock.
    def rnd(v):
        return Fraction(float(v))

    a, b = map(Fraction, c[-2:])
    for n in range(len(c) - 1, 1, -1):
        left = rnd(rnd(b * (n - 1)) / n)
        right = rnd(rnd(rnd(b * x) * (2 * n - 1)) / n)
        a, b = rnd(Fraction(c[n - 2]) - left), rnd(a + right)
    return rnd(a + rnd(b * x))


def oracle():
    x = np.tile([-1.0, 0.0, 1.0], 89)
    total = 0
    differences = []
    original = models.Legendre1D.clenshaw
    with rt.accelerate_polynomial_fits(models=True) as scope:
        for kind, cls in enumerate(CLASSES):
            expected = [exact(kind, v) for v in (-1, 0, 1)]
            for d in range(1, 17):
                model = cls(d)
                coeffs = tuple(float((-1) ** i * (i + 1)) for i in range(d + 1))
                target = [sum(row[j] * int(c) for j, c in enumerate(coeffs)) for row in expected]
                vals = model.evaluate(x, *coeffs)
                if kind == 2:
                    rounded = [legendre(coeffs, v) for v in (-1, 0, 1)]
                    differences.extend(abs(a - b) for a, b in zip(target, rounded) if a != b)
                    require(vals.tobytes() == original(x, coeffs).tobytes())
                    target = rounded
                # Use the coordinates that reach the direct derivative.
                basis = model.fit_deriv(x)
                require(np.array_equal(vals, np.tile(np.array(target, dtype=float), 89)))
                require(
                    np.array_equal(
                        basis, np.tile(np.array(expected, dtype=float)[:, : d + 1], (89, 1))
                    )
                )
                total += len(vals) + basis.size
        require(scope.bases == 64 and scope.evaluations == 64)
    return dict(
        outputs=total,
        legendre_differences=len(differences),
        maximum_absolute_error=float(max(differences)),
    )


def large():
    m = models.Chebyshev1D(3)
    cap = 1 << 25
    x = np.empty(cap + 1)
    x.fill(0.5)
    x[-2] = -1.0
    x[-1] = 1.0
    coeffs = (0.5, -2.0, 0.25, 1.0)
    ref = m.clenshaw
    original = m.fit_deriv
    with rt.accelerate_polynomial_fits(models=True) as scope:
        for size in (cap - 1, cap, cap + 1):
            inp = x[:size]
            got = m.clenshaw(inp, coeffs)
            # Independent small blocks limit peak memory.
            for start in range(0, size, 65536):
                part = slice(start, start + 65536)
                require(got[part].tobytes() == ref(inp[part], coeffs).tobytes())
            del got
        for size in (cap // 4 - 1, cap // 4, cap // 4 + 1):
            inp = x[:size]
            got = m.fit_deriv(inp)
            require(got.shape == (size, 4) and got.strides == (8, 8 * size))
            for start in range(0, size, 65536):
                part = slice(start, start + 65536)
                require(got[part].tobytes() == original(inp[part]).tobytes())
            del got
        require(scope.bases == 2 and scope.evaluations == 2)
    return dict(values=cap, basis=cap // 4, sizes_per_operation=3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--large", action="store_true")
    args = parser.parse_args()
    record = oracle()
    if args.large:
        record.update(large())
    print(json.dumps(record, sort_keys=True))
