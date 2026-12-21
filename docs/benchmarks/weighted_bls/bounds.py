"""Exact rational checks for the one-sided inequalities used in PROOF.md."""

from fractions import Fraction as Q

from docs.benchmarks.development275.schedule import require


def check():
    u, v = Q(1, 2**53), Q(1, 2**24)
    absolute, limit = Q(1, 2**150), 2**127
    low, high = Q(1, 2**16), 2**38  # U = max |flux| times total weight
    tiny = absolute / low
    # Prefix bounds relative to the rounded total weight, allowing one
    # extra product and a separate accumulation of the denominator.
    gamma = 1 / (1 - 16_386 * u)
    require(3 * gamma**2 + 10**5 * Q(1, 2**1075) / low < Q("3.01"), "prefix")
    require(6 * (gamma - 1) * gamma < Q("4e-11"), "weight lost between prefixes")
    require((Q("3.01") * Q("1.01") + Q("3.01")) < Q("6.06"), "centered prefix")
    require(100 * u + Q(1, 2**900) < Q("1e-12"), "weighted depth")
    convert = Q("6.061") * v + Q("1e-12") + tiny
    require(convert < Q("3.7e-7"), "stored centered prefix")
    rounding = Q("12.2") * v + tiny
    guard = Q("4e-6")
    require(guard * (1 - u) ** 3 * (1 - v) - tiny > Q("3.99e-6"), "low guard")
    require(guard * (1 + u) ** 3 * (1 + v) + tiny < Q("4.01e-6"), "high guard")
    require(2 * (Q("6.06") + convert) + 2 * rounding + Q("4.01e-6") < Q("12.2"), "dip")
    surplus = Q("3.99e-6") - 2 * (convert + rounding) - Q("1e-12")
    require(surplus > Q("1e-6"), "eligible dip")
    # The margin is subtracted from either the difference or the total.
    m = Q(1, 2**19)
    error = 10 * v + 4 * u
    require(2 * Q("3.01") * v + Q("3.02") * v + 4 * u < error, "weight difference")
    require(error + 6 * v + 4 * u < m * (1 - v), "corrected weights")
    require((1 + v) / 2 + Q("4e-11") * 2**18 < 1, "nonempty weight floor")
    require((1 - v) * m > Q(1, 2**20), "positive floor")
    require(Q(1, 2**20) * Q(1, 2**27) ** 2 * (1 - v) ** 2 > Q(1, 2**126), "product")
    # Truth of the inequality for an eligible window implies that the
    # SIMD comparison passes even if its RHS rounds into the subnormal range.
    left = 1 - v
    right = (1 + u) ** 8 / (1 - u) ** 6 * (1 - Q(1, 4096)) * (1 + v) ** 4
    gap = left - right
    require(gap > Q("2e-4"), "coefficient slack")
    require(gap * (low * Q("1e-6")) ** 2 > 2 * absolute, "underflow allowance")
    require((Q("12.2") * high) ** 2 * (1 + v) < limit, "signed square")
    require(16 * (2**26) ** 3 * (1 + v) ** 3 * 2**36 < limit, "score bound")
    return dict(surplus=surplus, gap=gap, left=left, right=right)


if __name__ == "__main__":
    report = check()
    print({k: float(r) for k, r in report.items()})
