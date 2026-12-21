"""Check the numerical margins and suffix mapping with exact rationals."""

from fractions import Fraction as F
from math import inf, nextafter

from docs.benchmarks.arm_bls import bounds as equal
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.weighted_bls import bounds as unequal


def check():
    u = F(1, 2**53)
    tiny = F(1, 2**1074)
    require(F(15, 10**9) < F(float(1e-6)) / 64, "minimum step")
    require(F(1e-6) < F(1, 10**6) < F(nextafter(1e-6, inf)), "period")
    require(10**6 / (1 - u) < 1_000_001, "bin limit")
    require((1 + u) ** 2 * (1 - 16 * u) < 1 < (1 - u) ** 2 * (1 + 16 * u), "bracket")
    require((1 + u) ** 3 * (1 + 16 * u) < 1 + 20 * u, "upper")
    require((1 - u) ** 3 * (1 - 16 * u) > 1 - 20 * u, "lower")
    q = 10**13
    require(20 * u * q + tiny < F(23, 1000), "cycle ambiguity")
    require(q + 2 < 2**53 and u * (q + 1) < F(2, 1000), "cycle times period")
    residual = (1 + F(23 + 2, 1000)) * (1 + u) + tiny * 10**6
    require(residual < F(103, 100), "phase")
    limit = F(103, 100) * 1_000_001 * (1 + 20 * u) + tiny
    require(limit < 1_100_000 < 2**31, "safe speculative conversion")
    for n in range(1, 8193):
        i = n // 16 * 16
        if i and i < n:
            at = n - 16
            shift = i - at
            require(0 < shift < 16 and at + shift == i, "overlap")
            require((65535 >> shift) == (1 << (n - i)) - 1, "tail mask")
    equal.check()
    unequal.check()


if __name__ == "__main__":
    check()
    print("Cycle, bin, mask and both score bounds checked")
