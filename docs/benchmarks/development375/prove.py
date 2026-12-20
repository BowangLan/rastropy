"""Mathematical obligations for finite selection, rank stride and block traversal."""

import z3 as z

from docs.benchmarks.development279.prove import prove


def exponent():
    for width, exp, fp in ((32, 0x7F800000, z.Float32()), (64, 0x7FF0000000000000, z.Float64())):
        word = z.BitVec("word", width)

        def swap(x):
            return z.Concat(*(z.Extract(i + 7, i, x) for i in range(0, width, 8)))

        value = z.fpBVToFP(word, fp)
        valid = z.Not(z.Or(z.fpIsNaN(value), z.fpIsInf(value)))
        native = z.BitVecVal(exp, width)
        prove(f"finite IEEE binary{width}", [], valid == ((word & native) != native))
        other = swap(native)
        prove(f"reversed binary{width} exponent", [], valid == ((swap(word) & other) != other))


def stride():
    n, m, q, r, i = z.Ints("count budget quotient remainder i")
    domain = [
        n >= 0,
        n <= 2**30,
        m >= 1,
        m <= 2**16,
        q >= 0,
        r >= 0,
        r < m,
        n == q * m + r,
    ]
    # For a non-integral quotient the distance to either flanking
    # integer is at least 1/m. Scale the rounding error by m.
    error = z.Real("scaled_error")
    prove("scaled division error below one", domain + [z.Abs(error) * 2**53 <= n], z.Abs(error) < 1)
    prove(
        "floor of the rounded quotient",
        domain + [z.Abs(error) < 1, z.Implies(r == 0, error == 0)],
        z.And(q * m <= n + error, n + error < (q + 1) * m),
    )
    step = z.If(q > 0, q, 1)
    k = z.If(n < m, n, m)
    prove("quotient zero iff undersubscribed", domain, (q == 0) == (n < m))
    prove("all requested ranks fit", domain, z.And(k * step <= n, k <= 65536, step >= 1))
    prove(
        "every selected rank is valid", domain + [i >= 0, i < k], z.And(i * step >= 0, i * step < n)
    )
    prove("no other Python slice index", domain + [i >= k], z.Or(i >= m, i * step >= n))
    prove("reapplying the stride keeps all samples", domain, z.And(k <= m, k / m <= 1))
    total = z.Int("total")
    for w in (1, 2, 4, 8):
        prove(
            f"bounded {w}-byte word and output capacity",
            [*domain, total >= n, total <= 2**30, i >= 0, i < k],
            z.And((i * step + 1) * w <= total * w, total * w <= 2**33, k * w <= 2**19),
        )


def blocks():
    b, offset, before, size, count, rank, cap, step = z.Ints(
        "block offset before size count rank cap step"
    )
    domain = [
        b >= 0,
        offset == 256 * b,
        0 <= before,
        before <= offset,
        0 < size,
        size <= 256,
        0 <= count,
        count <= size,
        before <= rank,
        rank < cap,
        step >= 1,
    ]
    end = before + count
    prove(
        "16-bit block count and cumulative bound",
        domain,
        z.And(count < 2**16, end <= offset + size),
    )
    i = z.Int("local_index")
    prove(
        "no later sample lies in a skipped block",
        [*domain, rank >= end, i >= 0],
        rank + i * step >= end,
    )
    prove(
        "the next requested rank remains pending after a skip",
        [*domain, rank >= end, end <= offset + size],
        z.And(end <= rank, rank < cap, end <= 256 * (b + 1)),
    )
    prove(
        "a partial count cannot be mistaken for a full block",
        [*domain, count < size],
        z.And(*(count * w != size * w for w in (1, 2, 4, 8))),
    )
    prove(
        "complete block local position",
        [*domain, rank < end, count == size],
        z.And(0 <= rank - before, rank - before < size, offset + rank - before < offset + size),
    )
    prove(
        "complete block unique position",
        [*domain, rank < end, count == size, i >= 0, i < size, before + i == rank],
        i == rank - before,
    )
    # During a partial block, seen counts eligible elements before this word.
    seen = z.Int("seen")
    good = z.Bool("eligible")
    possible = [*domain, rank < end, seen >= before, seen <= rank]
    take = z.And(good, seen == rank)
    next_seen = seen + z.If(good, 1, 0)
    next_rank = rank + z.If(take, step, 0)
    prove(
        "a selected word advances by exactly one stride",
        possible,
        (next_rank == rank + step) == take,
    )
    prove("the next selected rank cannot have been skipped", possible, next_seen <= next_rank)
    prove(
        "finishing a block after visiting every word advances to the boundary",
        [*possible, next_seen == end],
        next_rank >= end,
    )
    prove(
        "an invalid word changes neither counter",
        [*possible, z.Not(good)],
        z.And(next_seen == seen, next_rank == rank),
    )
    prove(
        "a valid word before the selected rank advances only the prefix",
        [*possible, good, seen < rank],
        z.And(next_seen == seen + 1, next_rank == rank, next_seen <= next_rank),
    )
    prove(
        "the unprocessed suffix of a finished block contains no requested rank",
        [*possible, next_rank >= end, i >= 0],
        next_rank + i * step >= end,
    )
    prove(
        "an exhausted sample budget cannot resume",
        [*possible, next_rank >= cap, i >= 0],
        next_rank + i * step >= cap,
    )


if __name__ == "__main__":
    exponent()
    stride()
    blocks()
