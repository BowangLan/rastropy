"""Check the decimal parser's bounded integer and rounding obligations."""

from fractions import Fraction


def check():
    # After k ASCII digits, the decimal accumulator is in [0, 10**k-1].
    # The update is monotone in both inputs and reaches this upper bound.
    limit = 0
    for k in range(1, 16):
        limit = 10 * limit + 9
        assert limit == 10**k - 1 < 2**53 < 2**64
    for whole in range(1, 4):
        for places in range(1, 13):
            scale = 10**places
            maximum = 10 ** (whole + places) - 1
            assert maximum <= limit and 0 < scale < 2**53
            assert 360 * scale < 2**53
            # At 360 degrees the predecessor is exactly 2**-44 away.
            # The greatest admitted input stays strictly below its midpoint.
            assert Fraction(360 * scale - 1, scale) < 360 - Fraction(1, 2**45)
            assert Fraction(1, scale) > Fraction(1, 2**1022)
    print("15 digit bounds and 36 precision classes checked")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run with assertions enabled")
    check()
