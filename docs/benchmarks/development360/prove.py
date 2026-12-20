"""Selection bookkeeping and bounds for projection-plane column norms."""

import z3 as z

from docs.benchmarks.development279.prove import prove


def pick(values, index):
    out = values[-1]
    for i in reversed(range(len(values) - 1)):
        out = z.If(index == i, values[i], out)
    return out


def recover(labels, label):
    index = z.IntVal(-1)
    for i in reversed(range(len(labels))):
        index = z.If(label == labels[i], i, index)
    return index


def axes(n):
    src, r, c = z.Ints("source row column")
    # Any retained slot, including an inserted axis, in any output order.
    a = z.Ints(" ".join(f"uuid{i}" for i in range(n)))
    b = [z.IntVal(i) for i in range(n)]
    names = z.Ints(" ".join(f"name{i}" for i in range(n)))
    lengths = z.Ints(" ".join(f"length{i}" for i in range(n)))
    present = [0 <= src, src < n, z.Distinct(*a)]
    ref, fast = (recover(labels, pick(labels, src)) for labels in (a, b))
    prove(f"{n} axes unique tags recover position", present, z.And(ref == src, fast == src))
    prove(
        f"{n} axes names and lengths can repeat",
        [*present, *(d >= 0 for d in lengths)],
        z.And(pick(names, ref) == pick(names, fast), pick(lengths, ref) == pick(lengths, fast)),
    )
    prove(
        f"{n} axes absent tag implies empty name and missing length",
        [*(i != -1 for i in a)],
        z.And(recover(a, -1) == -1, recover(b, -1) == -1),
    )
    prove(
        f"{n} axes preserve original list iff input shape is absent",
        [*(d >= 0 for d in lengths)],
        z.And(*(d == 0 for d in lengths)) == z.Not(z.Or(*(d != 0 for d in lengths))),
    )
    prove(
        f"{n} axes flattened C order",
        [r >= 0, r < n, c >= 0, c < n],
        z.And(0 <= r * n + c, r * n + c < n * n, (r * n + c) % n == c),
    )
    d = z.Reals(" ".join(f"d{i}" for i in range(n)))
    column = z.Reals(" ".join(f"x{i}" for i in range(n)))
    product = sum(z.If(i == r, d[i], 0) * column[i] for i in range(n))
    prove(
        f"{n} axes exact real diagonal dot product",
        [0 <= r, r < n],
        product == pick(d, r) * pick(column, r),
    )


def rational(f):
    a, b = f.as_integer_ratio()
    return z.RealVal(a) / b


def bounds():
    a, b, p = z.Reals("left right product")
    lower, upper = rational(1e-60), rational(1e60)
    lo = z.RealVal(1) / 2**400
    high = z.RealVal(2**400)
    prove(
        "real nonzero product in normal range",
        [lower <= a, a <= upper, lower <= b, b <= upper],
        z.And(lo <= a * b, a * b <= high),
    )
    # Rounding is monotone, and both enclosing powers of two are representable.
    prove(
        "squares and four-term partial sums fit normal range",
        [lo <= p, p <= high],
        z.And(z.RealVal(1) / 2**1022 < p * p, 4 * p * p < 2**1023),
    )
    x = z.FP("x", z.Float64())
    ordinary = [z.Not(z.fpIsInf(x)), z.Not(z.fpIsNaN(x))]
    for sign, zero in (
        ("positive", z.fpPlusZero(z.Float64())),
        ("negative", z.fpMinusZero(z.Float64())),
    ):
        result = z.fpAdd(z.RNE(), x, zero)
        prove(
            f"binary64 addition of {sign} zero preserves magnitude",
            ordinary,
            z.fpAbs(result) == z.fpAbs(x),
        )


if __name__ == "__main__":
    for size in (2, 3, 4):
        axes(size)
    bounds()
