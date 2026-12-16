"""Small independent theorems about the flattened buffers and the warm cache."""

import z3 as z

from docs.benchmarks.development285.prove import show


def layout():
    rows, width, r, c = z.Ints("rows width r c")
    domain = [
        1 <= rows,
        rows <= 1024,
        1 <= width,
        width <= 1024,
        0 <= r,
        r < rows,
        0 <= c,
        c < width,
    ]
    size = rows * width
    i = r * width + c
    show(
        "Prediction and count addresses",
        domain,
        z.And(0 <= i, i < size, size <= size + i, size + i < 2 * size, 16 * size <= 2**24),
    )
    v, w = z.Ints("v w")
    show(
        "Distinct output bins",
        domain + [0 <= v, v < rows, 0 <= w, w < width, z.Or(v != r, w != c)],
        i != v * width + w,
    )
    show("Row-major successor", domain + [c == width - 1], i + 1 == (r + 1) * width)


def cache():
    # Model a single evaluator, with one model parameter, caching enabled.
    # The reference skips the normalization-change check entirely at zero.
    base, value, cached = z.Reals("base value cached")

    def predict(latest, anchor, trial):
        changed = trial != latest
        rescale = z.And(changed, trial != 0, trial != anchor)
        full = z.And(changed, trial != 0, trial == anchor)
        return z.If(changed, trial, latest), z.If(full, trial, anchor), rescale, full

    first = predict(cached, base, value)
    repeat = predict(first[0], first[1], value)
    null = predict(repeat[0], repeat[1], 0)
    domain = [cached == 0, base > 0, value > 0, value != base]
    show("Warm alternative rescales", domain, z.And(first[2], z.Not(first[3])))
    show(
        "Repeat reuses the signal",
        domain,
        z.And(repeat[0] == value, z.Not(repeat[2]), z.Not(repeat[3])),
    )
    show(
        "Null restores the cache invariant",
        domain,
        z.And(null[0] == cached, null[1] == base, z.Not(null[2]), z.Not(null[3])),
    )
    show("Equal anchor requires reference", [cached == 0, value == base, base > 0], first[3])


def arithmetic():
    # Use a deliberately loose bound for round-to-nearest of a nonnegative
    # real in the finite range, including subnormals.
    norm, base, signal, bkg, scale, scaled, counts = z.Reals(
        "norm base signal bkg scale scaled counts"
    )
    domain = [
        norm > 0,
        norm <= 10**30,
        base >= z.RealVal("1/1000000000000000000000000000000"),
        base <= 10**30,
        signal >= 0,
        signal <= 10**30,
        bkg >= 0,
        bkg <= 10**30,
    ]
    show("Exact quotient in range", domain, norm <= 10**60 * base)
    domain += [0 <= scale, scale * base <= 2 * norm + base]
    show("Unrounded product in range", domain, scale * signal <= 10**91)
    domain += [
        0 <= scaled,
        scaled <= 2 * scale * signal + 1,
        0 <= counts,
        counts <= 2 * (scaled + bkg) + 1,
    ]
    show("Both output blocks finite", domain, z.And(scaled < 10**93, counts < 10**94))
    fp = z.Float64()
    zero = z.fpPlusZero(fp)
    show("Stack normalizes negative zero", [], z.fpAdd(z.RNE(), zero, z.fpMinusZero(fp)) == zero)
    tiny = z.fpBVToFP(z.BitVecVal(1, 64), fp)
    half = z.FPVal(0.5, fp)
    show("Smallest subnormal tie", [], z.fpMul(z.RNE(), tiny, half) == zero)
    # Reordering multiplication and division would break parity even here.
    three = z.FPVal(3.0, fp)
    proper = z.fpMul(z.RNE(), three, z.fpDiv(z.RNE(), tiny, three))
    swapped = z.fpDiv(z.RNE(), z.fpMul(z.RNE(), three, tiny), three)
    show("Multiplication before division can change a bit", [], proper != swapped)


if __name__ == "__main__":
    layout()
    cache()
    arithmetic()
