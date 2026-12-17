"""Local arithmetic and indexing lemmas for rust/src/ccd.rs."""

import z3 as z

from docs.benchmarks.development281.prove import prove


def growth():
    n, d, x, i, k = z.Ints("n d x i k")
    left = n / 2
    right = n - left - 1
    lo, hi = x - left, x + right
    domain = [1 <= n, n <= 127, 1 <= d, d <= 2**24, 0 <= x, x < d]
    prove(
        "even and odd anchors",
        domain,
        z.And(0 <= right, right <= left, left <= right + 1, left <= 63),
    )
    # Show containment for one fold. Any further fold occurs only if
    # the clipped window already covers the entire axis.
    inside = [*domain, lo <= i, i <= hi]
    prove(
        "one reflection at start",
        [*inside, -d <= i, i < 0],
        z.And(0 <= -1 - i, -1 - i < d, lo <= -1 - i, -1 - i <= hi),
    )
    end = 2 * d - 1 - i
    prove(
        "one reflection at end",
        [*inside, d <= i, i < 2 * d],
        z.And(0 <= end, end < d, lo <= end, end <= hi),
    )
    prove(
        "repeated folds cover whole dimension",
        [*inside, z.Or(i < -d, i >= 2 * d)],
        z.And(lo <= 0, hi >= d - 1),
    )
    prove(
        "all-row shortcut",
        [*domain, left >= d - 1, right >= d - 1],
        z.And(lo <= 0, d - 1 <= hi),
    )
    prove(
        "horizontal lookahead",
        [*domain, 0 <= i, i < d, i <= hi],
        (x < i + left + 1) == (lo <= i),
    )
    prove("new hit expiration", domain, hi + left + 1 == x + n)
    prove(
        "horizontal suffix",
        domain,
        (x < z.If(d < right, 0, d - right)) == (hi < d),
    )
    prove("counter range", domain, z.And(hi >= x, hi < 2**25, n < 256))

    # k is the age of the most recent hit. Before the first hit take
    # k >= n. With no hit the age increases by one.
    def sat(v):
        return z.If(v > 0, v, 0)

    prove(
        "saturating decrement",
        [*domain, k >= 0],
        sat(sat(n - k) - 1) == sat(n - (k + 1)),
    )
    prove(
        "vertical lookahead",
        [*domain, 0 <= i, i <= hi, i < d],
        (sat(n - (hi - i)) != 0) == (lo <= i),
    )


def ranges():
    # Bound absolute values before rounding using powers of two.
    # A nonzero difference of accepted pixels is a multiple of 2^-180.
    pixel, gain, variance, error, delta, signal, root = z.Reals(
        "pixel gain variance error delta signal root"
    )
    tiny = z.RealVal(1) / (2**1022)
    huge = z.RealVal(2**1023)

    def bounded(name, domain, v):
        prove(name, domain, z.And(tiny < v, v < huge))

    pixels = [z.RealVal(1) / 2**128 <= pixel, pixel <= 2**128]
    gains = [z.RealVal(1) / 2**32 <= gain, gain <= 2**32]
    bounded("signal", [*pixels, *gains], pixel * gain)
    noise = [
        z.Or(signal == 0, z.And(z.RealVal(1) / 2**160 <= signal, signal <= 2**160)),
        z.Or(variance == 0, z.And(z.RealVal(1) / 2**66 <= variance, variance <= 2**66)),
        signal + variance > 0,
    ]
    prove(
        "nonzero square root argument",
        noise,
        z.And(z.RealVal(1) / 2**160 <= signal + variance, signal + variance <= 2**162),
    )
    bounded(
        "deviation",
        [*gains, z.RealVal(1) / 2**80 <= root, root <= 2**81],
        root / gain,
    )
    bounded(
        "residual quotient",
        [
            z.RealVal(1) / 2**180 <= delta,
            delta <= 2**129,
            z.RealVal(1) / 2**128 <= error,
            error <= 2**128,
        ],
        delta / error,
    )


if __name__ == "__main__":
    growth()
    ranges()
