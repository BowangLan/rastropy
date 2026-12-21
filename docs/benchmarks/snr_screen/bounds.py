"""Exact checks for the constants used to reject a dense unit-weight SNR window."""

from fractions import Fraction as Q

from docs.benchmarks.bls_screen import bounds
from docs.benchmarks.development275.schedule import require


def check():
    # Share the proof through the lower bound on the centered difference.
    bounds.check()
    u = Q(1, 2**53)
    v = Q(1, 2**24)
    reciprocal = Q(3, 8192)
    limit = 8192
    low, high = Q(2, 10**8), limit * 10**8
    require(limit**2 // 4 == 2**24, "integer product range")
    require(3 * limit < 2**24, "padded count")
    # Reciprocal terms, sum, square root, final division.
    error_low = (1 - u) ** 2
    error_high = (1 + u) ** 2
    score_high = (1 + u) / error_low
    require(score_high < 1 + Q("1e-12"), "score upper bound")
    require(error_high * 2 < 3, "largest denominator")
    require(Q(1, limit) > Q(1, 2**1022), "individual reciprocals normal")
    # Target includes one literal, divide by rounded sqrt(N), multiply
    # by score, then binary32 conversion. sqrt(N) is in [1, 91].
    target_hi = Q("0.999") * (1 + u) ** 3 * (1 + v) / (1 - u)
    target_lo = Q("0.999") * (1 - u) ** 3 * (1 - v) / (1 + u)
    left_lo = (1 - reciprocal) * (1 - v)
    require(left_lo > Q("0.99963"), "left lower factor")
    require(target_hi < Q("0.999001"), "target upper factor")
    require(target_hi * score_high < left_lo, "no rejected improvement")
    threshold = Q.from_float(1e-32)
    require(threshold * target_lo / 91 > Q(1, 2**126), "positive threshold normal")
    require(Q("1e-6") * low * left_lo / 4096 > Q(1, 2**126), "eligible left normal")
    # Both sides are far below binary32 overflow even with the maximum
    # positive count product and the largest admitted flux.
    require(Q("12.1") * high * (1 + reciprocal) * (1 + v) < 10**14, "left ceiling")
    require(15 * high * 46 * score_high < 10**15, "maximum score")
    require(10**15 < 2**127, "binary32 range")


if __name__ == "__main__":
    check()
    print("SNR count, rounding, range and rejection margins checked")
