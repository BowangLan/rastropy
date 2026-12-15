"""Closed-form basis expansions, independent of Astropy's recurrence."""

from fractions import Fraction
from math import comb, factorial

import numpy as np
import pytest

from rastropy import _native


def basis(family, n, x):
    if n == 0:
        return Fraction(1)
    if family == 1:
        return x**n
    result = Fraction(0)
    for k in range(n // 2 + 1):
        j = n - 2 * k
        if family == 0:
            coefficient = Fraction(n * factorial(n - k - 1), 2 * factorial(k) * factorial(j))
            component = coefficient * (2 * x) ** j
        elif family == 2:
            coefficient = Fraction(comb(n, k) * comb(2 * n - 2 * k, n), 2**n)
            component = coefficient * x**j
        else:
            coefficient = Fraction(factorial(n), factorial(k) * factorial(j))
            component = coefficient * (2 * x) ** j
        result += (-1) ** k * component
    return result


@pytest.mark.parametrize("family", range(4))
@pytest.mark.parametrize("weight", [None, -2, Fraction(1, 2), 0])
def test_closed_form_values(family, weight):
    # Compare to exact rational coefficients, independent of the derivative
    # routines. Signed-zero behavior is checked separately against Astropy.
    values = [Fraction(i, 4) for i in range(-8, 9)]
    x = np.array(values, dtype="f8")
    w = None if weight is None else np.full_like(x, float(weight))
    scale = 1 if weight is None else weight
    table = [[scale * basis(family, i, t) for i in range(17)] for t in values]
    for degree in range(1, 17):
        result = _native.polynomial_jacobian(x, family, degree, w)
        matrix = result if w is None else result.T
        for reference, row in zip(table, matrix, strict=True):
            for v, actual in zip(reference[: degree + 1], row, strict=True):
                error = abs(v - Fraction(float(actual)))
                # High-order Legendre coefficients can require rounding even
                # at dyadic inputs. This finite bound concerns only this grid.
                if family == 2:
                    assert error * (1 << 50) <= abs(v)
                else:
                    assert error == 0
