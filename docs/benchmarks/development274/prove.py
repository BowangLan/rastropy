"""Check local lemmas for visit retention and mask gathers. No model of the Python VM."""

from collections import Counter

import z3 as z


def prove():
    counts = Counter()

    def lemma(family, assumptions, conclusion):
        solver = z.Solver()
        solver.add(*assumptions)
        if solver.check() != z.sat:
            raise AssertionError(f"unwitnessed preconditions in {family}")
        solver.add(z.Not(conclusion))
        if solver.check() != z.unsat:
            raise AssertionError(f"{family}: {solver.sexpr()}")
        counts[family] += 1

    for n, dtype in ((32, z.Float32()), (64, z.Float64())):
        word = z.BitVec(f"x{n}", n)
        fp = z.fpBVToFP(word, dtype)
        limit = 0x7F800000 if n == 32 else 0x7FF0000000000000
        finite = z.Not(z.Or(z.fpIsInf(fp), z.fpIsNaN(fp)))
        lemma("finite", [], z.ULT(word & ((1 << (n - 1)) - 1), limit) == finite)
        if n == 32:
            positive = z.And(finite, z.fpGT(fp, z.FPVal(0, dtype)))
            lemma("positive error", [], z.And(z.UGE(word, 1), z.ULT(word, limit)) == positive)

    # All accepted predicates are one-bit flags extended to a byte.
    bits = z.BitVecs("time mag err flags", 8)
    good = bits[0] & bits[1] & bits[2] & bits[3]
    missing = good ^ 1
    lemma(
        "mask polarity",
        [z.ULE(bit, 1) for bit in bits],
        z.And(z.ULE(missing, 1), (missing == 0) == z.And(*(bit == 1 for bit in bits))),
    )

    # A record [a,b) and a decoded page clipped to [p,q) intersect.
    # x counts original slots preceding this fragment in the record.
    a, b, p, q, threshold = z.Ints("a b p q threshold")
    overlap = [
        0 <= a,
        a < b,
        b <= 16_000_000,
        0 <= p,
        p < q,
        q <= 16_000_000,
        a < q,
        p < b,
        threshold >= 1,
    ]
    lo = z.If(a < p, 0, a - p)
    hi = z.If(b <= q, b, q) - p
    x = z.If(a < p, p - a, 0)
    n = hi - lo
    lemma("page slice", overlap, z.And(0 <= lo, lo < hi, hi <= q - p, a + x == p + lo))
    lemma("page slice", overlap, z.And(0 <= x, x + n <= b - a, (x + n == b - a) == (b <= q)))
    lemma("page slice", overlap + [b > q], x + n == q - a)

    prior, valid, committed = z.Ints("prior valid committed")
    inv = overlap + [0 <= prior, prior <= x, 0 <= valid, valid <= n, 0 <= committed, committed <= a]
    visible = prior + valid
    enough_slots = b - a >= threshold
    tail = z.If(enough_slots, x + n, 0)
    count = z.If(enough_slots, visible, 0)
    lemma("provisional record", inv, z.And(0 <= visible, visible <= x + n))
    lemma("provisional record", inv, z.And(0 <= count, count <= tail, committed + tail <= b))
    lemma("provisional record", inv, (count >= threshold) == (visible >= threshold))
    lemma(
        "commit or discard",
        inv + [b <= q],
        committed + z.If(count >= threshold, tail, 0)
        == committed + z.If(visible >= threshold, b - a, 0),
    )

    # Under stable ordering of complete runs, each byte of a payload
    # comes from the row selected for its mask, even for non-native endian.
    start, end, src, row, byte, total = z.Ints("start end src row byte total")
    for width in (1, 2, 4, 8, 16):
        span = [
            0 <= start,
            start <= row,
            row < end,
            end <= total,
            total <= 32_000_000,
            0 <= src,
            src <= total - (end - start),
            0 <= byte,
            byte < width,
        ]
        source_byte = src * width + (row * width + byte - start * width)
        source_mask = src + row - start
        lemma(
            "gather",
            span,
            z.And(
                0 <= source_byte,
                source_byte < total * width,
                source_byte < 2**63,
                source_byte / width == source_mask,
                source_byte % width == byte,
            ),
        )

    # The last run has positive length, and some complete group ends there.
    # Inside that run rows retain their original order. The first row of
    # the group is the first row of that run iff the group has only one run.
    first, last_start, last_end = z.Ints("first last_start last_end")
    group = [
        0 <= first,
        first <= last_start,
        last_start < last_end,
        last_end <= total,
        total <= 32_000_000,
        0 <= src,
        src <= total - (last_end - last_start),
    ]
    last = src + (last_end - last_start) - 1
    lemma(
        "unique", group, z.And(src <= last, last < total, last - src + last_start == last_end - 1)
    )
    lemma("unique", group, (last_end - first == 1) == z.And(first == last_start, last == src))
    for n in (8, 16, 32, 64):
        x, y = z.BitVecs(f"left{n} right{n}", n)
        for signed in (False, True):

            def rank(v):
                word = z.ZeroExt(64 - n, v)
                if signed:
                    word ^= 1 << (n - 1)
                return word ^ (1 << 63)

            lemma("key order", [], (rank(x) < rank(y)) == (x < y if signed else z.ULT(x, y)))

    # Work on an already checked partition. Each local row is obtained
    # from the same start offset for values, masks and group boundaries.
    base, left, right, end, k = z.Ints("base left right end k")
    window = [
        0 <= base,
        base <= left,
        left < right,
        right <= end,
        end <= 32_000_000,
        end - base <= 10_000_000,
        0 <= k,
        k < right - left,
    ]
    local = left - base + k
    lemma("rebase", window, z.And(0 <= local, local < end - base, base + local == left + k))
    lemma("rebase", window, (right - base) - (left - base) == right - left)
    limit, first, after = z.Ints("limit first after")
    batch = [0 <= first, first < after, after <= 4_000_000, first < limit, limit <= after]
    stop = z.If(limit < first + 1_000_000, limit, first + 1_000_000)
    lemma("batch progress", batch, z.And(first < stop, stop <= limit, stop - first <= 1_000_000))
    lemma("batch progress", batch, z.And(0 <= after - stop, after - stop < after - first))
    return counts


if __name__ == "__main__":
    counts = prove()
    print("Z3", z.get_version_string(), "checked", sum(counts.values()), "lemmas")
    for name, n in counts.items():
        print(name, n)
