"""Integer invariants behind channel-major indexing, compaction and numeric bounds."""

from fractions import Fraction

import z3 as z

from docs.benchmarks.development281.prove import prove


def layout():
    k, c, p, n, block, lane = z.Ints("k c p n block lane")
    dims = [2 <= c, c <= 4096, 4 <= n, n <= 2**22, c * n <= 2**28]
    inside = [*dims, 0 <= p, p < n]
    prove("tile inverse", inside, z.And(p == 16 * (p / 16) + p % 16, 0 <= p % 16, p % 16 < 16))
    for width in (4, 8):
        off = (k * n + p) * width
        prove(
            f"input {width} bytes",
            [*inside, 0 <= k, k < c],
            z.And(0 <= off, off + width <= width * n * c, width * n * c <= 2**31),
        )
    count = z.If(n - 16 * block < 16, n - 16 * block, 16)
    active = [*dims, block >= 0, 16 * block < n, lane >= 0, lane < count]
    q = 16 * block + lane
    prove("partial tile access", active, z.And(q < n, q / 16 == block, q % 16 == lane))
    other, slot = z.Ints("other slot")
    prove(
        "disjoint rays",
        [*active, other >= 0, 0 <= slot, slot < 16, q == 16 * other + slot],
        z.And(other == block, lane == slot),
    )


def sums():
    i, valid, idx = z.Ints("i valid idx")
    keep = z.Bool("keep")
    new = valid + z.If(keep, 1, 0)
    loop = [0 <= i, i < 4096, 0 <= valid, valid <= i]
    prove("compaction capacity", loop, z.And(valid <= new, new <= i + 1, new <= 4096))
    prove(
        "increasing compacted indices",
        [*loop, keep, 0 <= idx, idx < valid],
        z.And(idx < new - 1, new - 1 == valid),
    )
    n = z.Int("length")
    split = 8 * (n / 16)
    prove(
        "pairwise split decreases both lengths",
        [128 < n, n <= 4096],
        z.And(0 < split, split < n, 0 < n - split, n - split < n, split % 8 == 0),
    )
    stop = n - n % 8
    prove(
        "eight-lane body and tail",
        [8 <= n, n <= 128],
        z.And(8 <= stop, stop <= n, stop % 8 == 0, n - stop < 8),
    )


def arithmetic():
    # Any path through a binary tree on at most 4096 terms has at most
    # 4096 additions including the addition of the initial zero.
    if (1 + Fraction(1, 2**53)) ** 4096 >= 2:
        raise AssertionError("unbounded growth")
    print("binary64 addition growth less than two proved by rational arithmetic")

    x, s, zpos, delta = z.Ints("x s zpos delta")
    factors = [-149 <= x, x <= 128, -32 <= s, s <= 32, -32 <= zpos, zpos <= 45]

    # Each nonzero input lies in the closed interval between powers of two.
    # Multiplication cannot round outside those endpoints when they are
    # representable. Exponents here describe enclosing powers of two.
    def within(a, b, e):
        return z.And(a <= e, e <= b)

    prove(
        "weight and numerator powers",
        factors,
        z.And(
            within(-181, 160, x + s), within(-213, 205, x + s + zpos), within(-181, 173, x + zpos)
        ),
    )
    prove(
        "centered product powers",
        [*factors, -152 <= delta, delta <= 51],
        z.And(
            within(-304, 102, 2 * delta),
            within(-453, 230, x + 2 * delta),
            within(-485, 262, x + 2 * delta + s),
        ),
    )
    # A nonzero tree sum of terms with exponent bound [a,b] has
    # magnitude in [2**(a-52),2**(b+13)]. See PROOF.md for the grid argument.
    top, bottom = z.Ints("top bottom")
    denominator = [-181 - 52 <= bottom, bottom <= 160 + 13]
    for name, lo, hi in (("centroid", -213, 205), ("variance", -485, 262)):
        prove(
            name + " normal quotient",
            [*denominator, lo - 52 <= top, top <= hi + 13],
            within(-1022, 1023, top - bottom),
        )


if __name__ == "__main__":
    layout()
    sums()
    arithmetic()
