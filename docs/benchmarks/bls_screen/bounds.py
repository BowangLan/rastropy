"""Exact rational checks of the conservative constants in PROOF.md.

The input operation count, rounding model, sign eligibility and normalization
by U are hand obligations. These checks only verify the resulting budgets.
"""

from fractions import Fraction as Q

from docs.benchmarks.development275.schedule import require


def check():
    u, v = Q(1, 2**53), Q(1, 2**24)
    floor, ceiling = Q(2, 10**8), 8192 * 10**8
    # Divide all absolute errors through by U. Accommodate underflow
    # even when scaled by the maximum number of points.
    tiny = Q(8192, 2**1075) / floor
    small = Q(1, 2**150) / floor
    amplify = 1 / (1 - 16384 * u)
    require((1 + 32768 * tiny) * amplify <= Q("1.01"), "total")
    require((3 + 32768 * tiny) * amplify <= Q("3.01"), "prefix")
    total, prefix = Q("1.01"), Q("3.01")
    center = 3 * total + prefix
    require(center == Q("6.04"), "center")
    # Error in y, in the inner and outer averages after rescaling
    # by w r/N, and finally in their difference after rescaling.
    dy = 2 * prefix * u + tiny
    y = 2 * prefix + dy
    outside = total + y
    da = y * u + tiny
    sub = outside * u + tiny
    db = sub + (outside + sub) * u + tiny
    dd = (y + da + outside + db) * u + tiny
    require(dy < 7 * u and da < 7 * u and db < 15 * u and dd < 14 * u, "depth terms")
    require(dy + da + db + dd < 43 * u < Q("1e-12"), "depth")
    require(y + da + outside + db + dd < 15, "absolute depth")

    mean = 3 * (total * u + tiny)
    fused = mean + (center + mean) * u + tiny
    dip = fused + (center + fused) * v + small
    require(fused < Q("1e-12") and dip < Q("3.7e-7"), "centered prefix")
    low, high = Q("3.99e-6"), Q("4.01e-6")
    # Rounded literal, two multiplications and conversion. The guard
    # itself is always normal, even when fluxes include subnormals.
    require(low <= Q("4e-6") * (1 - u) ** 3 * (1 - v), "guard lower")
    require(high >= Q("4e-6") * (1 + u) ** 3 * (1 + v), "guard upper")
    delta = 2 * (center + dip)
    diff = delta * (1 + v) + small + high
    require(max(delta, diff * (1 + v) + small) < Q("12.1"), "difference")
    each = Q("12.1") * v + small
    require(each < Q("7.4e-7"), "binary32 roundings")
    margin = low - 2 * Q("3.7e-7") - 2 * Q("7.4e-7") - Q("1e-12")
    require(margin >= Q("1e-6"), "one-sided error budget")

    # Compare a lower coefficient of D sqrt(w) r / N to an upper
    # coefficient for the threshold at a tie. Six binary64 roundings
    # cover both literals, square root and the three arithmetic steps.
    left = (1 - Q(3, 8192)) * (1 - v)
    right = Q("0.999") * (1 + u) ** 6 * (1 + v) ** 2
    require(left >= Q("0.99963") and right <= Q("0.999001"), "relative errors")
    require(Q("0.99963") > Q("0.999001") * (1 + Q("1e-12")), "tie retained")
    require(4096 * (15 * ceiling) ** 2 * (1 + u) ** 2 < 7 * 10**29, "score range")
    require(91**2 > 8192 and left * Q("1e-6") * floor / 91 > Q("1e-16"), "left range")
    require(Q("0.99e-16") / 8192 > Q("1e-20"), "threshold range")


if __name__ == "__main__":
    check()
    print("Verified the rational rounding margins in PROOF.md")
