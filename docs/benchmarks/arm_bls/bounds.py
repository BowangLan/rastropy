"""Exact rational checks of the margins in the ARM64 squared comparison."""

from fractions import Fraction as Q

from docs.benchmarks.bls_screen import bounds
from docs.benchmarks.development275.schedule import require


def check():
    # Reuse the absolute centered-prefix budget. No processor
    # reciprocal-root approximation occurs in the ARM64 comparison.
    bounds.check()
    n = 8192
    u, v = Q(1, 2**53), Q(1, 2**24)
    low, high = Q(2, 10**8), n * 10**8
    margin = 1 - Q(1, 4096)
    require(Q.from_float(1.0 - 1.0 / 4096.0) == margin, "exact factor")
    require(3 * n < 2**24 and n * n // 4 == 2**24, "exact counts and valid product")
    # For SNR, score <= D sqrt(q/N) (1+u)/(1-u)^2. Include
    # one product rounding before the threshold cutoff.
    snr = (1 + u) / (1 - u) ** 2
    power = (1 + u) ** 2
    numerator = max(power, snr**2 * (1 + u))
    require(numerator < 1 + Q("1e-12"), "rounded score factor")
    # Score numerator, divide by N or N², shrink, round to f32,
    # round q*r (likelihood only) and the final multiply.
    right = numerator * (1 + u) ** 2 * margin * (1 + v) ** 3
    left = 1 - v
    require(right < Q("0.999757") < Q("0.999999") < left, "tie survives")
    # Only positive coefficients need relative rounding bounds.
    cut = Q.from_float(1e-26)
    require(cut > Q("9e-27"), "positive threshold")
    require(cut / n**2 * (1 - u) ** 2 * margin * (1 - v) > Q(1, 2**126), "normal coefficient")
    require((Q("1e-6") * low) ** 2 * (1 - v) > Q(1, 2**126), "normal eligible left")
    require((Q("12.1") * high) ** 2 * (1 + v) < 2**127, "finite signed square")
    # For all prefixes, including impossible candidate counts, a <= 3N
    # and |r| <= 2N. Keep the cancellation with N² or N explicit.
    like = n * (15 * high) ** 2 * power
    snr2 = (15 * high) ** 2 * Q(n, 4) * snr**2 * (1 + u)
    require(max(like, snr2) < 2 * 10**30, "largest numerator")
    require(12 * n * 2 * 10**30 * (1 + v) ** 5 < 2**127, "finite right")
    return dict(left=left, right=right)


if __name__ == "__main__":
    check()
    print("Verified the squared likelihood and SNR comparison margins.")
