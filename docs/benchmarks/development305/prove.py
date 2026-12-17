"""Prove specifications of the packed decimal test, split and formatting decisions."""

import z3 as z

from docs.benchmarks.development281.prove import prove


def packed():
    word = z.BitVec("word", 64)
    lanes = [z.Extract(i + 7, i, word) for i in range(0, 64, 8)]
    valid = z.And(*(z.And(z.UGE(x, 48), z.ULE(x, 57)) for x in lanes))
    x = word ^ 0x3030303030303030
    guard = ((x | (x + 0x7676767676767676)) & 0x8080808080808080) == 0
    prove("ASCII digit validation for all eight-byte words", [], guard == valid)
    # Prove the two local folding steps with unconstrained neighboring
    # lanes bounded by their maximum digit and pair values, respectively.
    for k, bound, mul in [(8, 9, 10), (16, 99, 100)]:
        a, b, c = z.Ints("a b c")
        shifted = a + b * 2**k
        prove(
            f"base {mul} pair and no spill",
            [
                a >= 0,
                a <= bound,
                b >= 0,
                b <= bound,
                c >= 0,
                c <= bound,
            ],
            z.And(
                (shifted * mul + b + c * 2**k) % 2**k == a * mul + b,
                (shifted * mul + b + c * 2**k) < 2 ** (2 * k),
                a * mul + b <= mul * mul - 1,
            ),
        )


def split():
    day, n = z.Ints("day n")
    scale = 10**16
    up = z.Or(2 * n > scale, z.And(2 * n == scale, day % 2 == 1))
    d = day + z.If(up, 1, 0)
    signed = n - z.If(up, scale, 0)
    prove(
        "16-place split, exact operands and half-even selection",
        [day >= 10000, day <= 2499999, n >= 0, n < scale],
        z.And(
            d * scale + signed == day * scale + n,
            z.Abs(signed) <= 2**53,
            2 * z.Abs(signed) <= scale,
            z.Implies(2 * z.Abs(signed) == scale, d % 2 == 0),
        ),
    )
    # If the initial quotient has one extra bit, the code halves
    # both the (even) dividend and the quotient, before rounding.
    for decimals in range(17, 20):
        den = 10**decimals
        x = z.Int("dividend")
        q = (x / den) / 2
        r = x / 2 - q * den
        prove(
            f"renormalize quotient for 10^{decimals}",
            [x >= 2**53 * den, x < 2**54 * den, x % 2 == 0],
            z.And(q >= 2**52, q < 2**53, r >= 0, r < den, x / 2 == q * den + r, x < 2**128),
        )


def rounding():
    # After scaling by 10^16, r is the exact fractional part of the
    # absolute residual. k is a legal first-round result in grid units.
    r = z.Real("r")
    q, k = z.Ints("q k")
    for d in (5, 7):
        grid = 10 ** (18 - d)
        error = z.Abs(2 * r * grid - 2 * k)
        first = z.Or(error < 1, z.And(error == 1, k % 2 == 0))
        exact = z.If(2 * k == grid, q % 2, z.If(2 * k > grid, 1, 0))
        band = z.Abs(2 * r - 1) * grid <= 1
        fast = z.If(band, q % 2, z.If(2 * r > 1, 1, 0))
        prove(
            f"double rounding for {d} whole digits", [q >= 0, r >= 0, r < 1, first], fast == exact
        )
    d, f = z.Ints("d f")
    for mjd in (False, True):
        scale = 10**16
        base = d - (2400001 if mjd else 0)
        raw = 2 * scale + f + (scale // 2 if mjd else 0)
        whole = base + raw / scale - 2
        rest = raw % scale
        prove(
            "carry and digit count for " + ("MJD" if mjd else "JD"),
            [d >= 2410001, d <= 2499999, 2 * z.Abs(f) <= scale],
            z.And(
                whole >= (10000 if mjd else 2410000),
                whole <= (99999 if mjd else 2499999),
                raw >= 0,
                raw < 2**64,
                rest >= 0,
                rest < scale,
                whole * scale + rest
                == d * scale + f - (2400000 * scale + scale // 2 if mjd else 0),
            ),
        )


if __name__ == "__main__":
    packed()
    split()
    rounding()
