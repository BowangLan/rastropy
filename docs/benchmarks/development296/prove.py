"""Conditional order and memory obligations for rust/src/image_limits.rs."""

import z3 as z


def prove(title, assumptions, claim):
    s = z.Solver()
    s.set(timeout=30000)
    s.add(*assumptions)
    if s.check() != z.sat:
        raise ValueError("unverified domain " + title)
    s.add(z.Not(claim))
    if s.check() != z.unsat:
        raise ValueError(title)
    print(title, "proved", flush=True)


def bucket():
    n, prior, count, rank, remaining = z.Ints("n prior count rank remaining")
    domain = [
        1 <= n,
        n <= 2**28,
        0 <= prior,
        0 <= count,
        prior + count <= n,
        prior <= rank,
        rank < n,
        remaining == rank - prior,
    ]
    prove("safe u32 counts", domain, z.And(count < 2**32, 0 <= remaining, remaining < 2**32))
    prove(
        "locate skip step",
        [*domain, remaining >= count],
        z.And(
            0 <= remaining - count,
            remaining - count == rank - (prior + count),
            remaining - count < n - (prior + count),
        ),
    )
    prove(
        "locate hit",
        [*domain, remaining < count],
        z.And(prior <= rank, rank < prior + count, 0 <= remaining, remaining < count),
    )
    prove("last bucket cannot skip", [*domain, prior + count == n], remaining < count)
    # offset counts only retained prefixes smaller than this bucket.
    # Their internal order and all discarded values are irrelevant.
    offset, total, discarded = z.Ints("offset total discarded")
    compact = domain + [
        remaining < count,
        0 <= offset,
        0 <= discarded,
        prior == offset + discarded,
        offset + count <= total,
        total <= 2**18,
    ]
    prove(
        "compact rank and scratch",
        compact,
        z.And(
            offset + remaining == rank - discarded,
            0 <= offset + remaining,
            offset + remaining < total,
            total * 8 <= 2**21,
        ),
    )
    x, y = z.BitVecs("x y", 16)
    prove("signed pixel ordering", [], (x < y) == z.ULT(x ^ 0x8000, y ^ 0x8000))


def compact_offsets():
    # The four sorted high words can coincide in any pattern. Symbolically
    # replay the first-occurrence loop for an arbitrary original query.
    heads = z.IntVector("head", 4)
    sizes = z.IntVector("population", 4)
    query = z.Int("query")
    domain = [z.Or(*(query == h for h in heads))]
    total, offset = z.IntVal(0), z.IntVal(-1)
    for i, (h, size) in enumerate(zip(heads, sizes, strict=True)):
        domain.extend([2 <= h, h < 2**16, 1 <= size, size <= 2**28])
        if i:
            domain.extend([heads[i - 1] <= h, z.Implies(heads[i - 1] == h, sizes[i - 1] == size)])
        new = z.BoolVal(True) if i == 0 else heads[i - 1] != h
        offset = z.If(z.And(new, query == h), total, offset)
        total += z.If(new, size, 0)

    # The specification instead counts a block at its final occurrence.
    population = [
        z.If(z.Or(i == 3, h < heads[min(i + 1, 3)]), sizes[i], 0) for i, h in enumerate(heads)
    ]
    earlier = z.Sum(*(z.If(h < query, population[i], 0) for i, h in enumerate(heads)))
    prove(
        "four-query deduplication and offsets",
        [*domain, z.Sum(population) <= 2**28],
        z.And(offset == earlier, offset >= 0, offset < total, total == z.Sum(population)),
    )


def floating(width):
    # Numerical order under the implementation's integer key. There is
    # one accepted representation of zero. Subnormals are included.
    fp = z.Float32() if width == 32 else z.Float64()
    a, b = z.FPs("a b", fp)
    sign = 1 << (width - 1)

    def admissible(v):
        return z.And(z.Not(z.fpIsInf(v)), z.Not(z.fpIsNaN(v)), z.fpToIEEEBV(v) != sign)

    def key(v):
        raw = z.fpToIEEEBV(v)
        return z.If(z.ULT(raw, sign), raw ^ sign, ~raw)

    domain = [admissible(a), admissible(b)]
    prove(f"binary{width} order", domain, z.fpLT(a, b) == z.ULT(key(a), key(b)))
    prove(
        f"binary{width} sentinel separation",
        domain,
        z.UGT(z.Extract(width - 1, width - 16, key(a)), 1),
    )
    prove(
        f"binary{width} inverse",
        domain,
        z.If(z.ULT(key(a), sign), ~key(a), key(a) ^ sign) == z.fpToIEEEBV(a),
    )
    if width == 32:
        aligned = z.Concat(z.fpToIEEEBV(a), z.BitVecVal(0, 32))
        mapped = z.If(z.ULT(aligned, 1 << 63), aligned ^ (1 << 63), ~aligned)
        prove("aligned f32 high half", domain, z.Extract(63, 32, mapped) == key(a))
    for bits in range(16, width, 16):
        word = z.BitVec("key", width)
        prefix = z.Extract(width - 1, width - bits, word)
        digit = z.Extract(width - bits - 1, width - bits - 16, word)
        extended = z.ZeroExt(64 - bits, prefix) << 16 | z.ZeroExt(48, digit)
        prove(
            f"binary{width} extension after {bits} bits",
            [],
            extended == z.LShR(z.ZeroExt(64 - width, word), width - bits - 16),
        )


if __name__ == "__main__":
    bucket()
    compact_offsets()
    floating(32)
    floating(64)
