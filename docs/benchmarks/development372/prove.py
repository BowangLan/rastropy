"""Check the successful scan invariants. This does not formalize FITS syntax."""

import z3 as z

from docs.benchmarks.development279.prove import prove


def windows():
    # All sizes here are whole blocks. The next header is at 'start'.
    total, start, end, carry, count, consumed = z.Ints("total start end carry count consumed")
    header, payload, i = z.Ints("header payload i")
    state = [
        0 <= start,
        start < total,
        0 <= end,
        end <= total,
        0 <= count,
        count < 128,
        count <= start,
        carry == z.If(end > start, end - start, 0),
        0 <= carry,
        carry <= 15,
        0 <= consumed,
        consumed <= end,
        consumed <= 16 * count,
    ]
    limit = z.If(total - start < 16, total - start, 16)
    cap = z.If(count == 0, 16, 8)
    first = z.If(carry > 0, carry, z.If(limit < cap, limit, cap))
    retry = z.Bool("retry")
    read = z.If(z.And(retry, first < limit), limit, first)
    after = start + read
    added = read - carry
    prove(
        "starting scan invariant",
        [total >= 1, start == 0, end == 0, carry == 0, count == 0, consumed == 0],
        z.And(*state),
    )
    prove(
        "seek forward or use the existing suffix",
        state,
        z.If(carry == 0, end <= start, start + carry == end),
    )
    prove(
        "first attempt bounded by remaining bytes",
        state,
        z.And(first >= 1, first >= carry, first <= limit, limit <= 16),
    )
    prove(
        "possible second read extends the first contiguously",
        state,
        z.And(
            read >= first, read <= limit, after <= total, start + first + (read - first) == after
        ),
    )
    prove(
        "new bytes lie after previous read",
        state + [0 <= i, i < added],
        z.And(end <= start + carry + i, start + carry + i < total),
    )
    prove(
        "read volume does not exceed total or per-HDU cap",
        state,
        z.And(
            added >= 0, added <= 16, consumed + added <= after, consumed + added <= 16 * (count + 1)
        ),
    )
    # A successful Rust layout covers the header and its whole padded payload.
    ok = state + [1 <= header, header <= read, payload >= 0, header + payload <= total - start]
    span = header + payload
    new = start + span
    keep = z.If(span < read, read - span, 0)
    prove(
        "one complete HDU advances within the file",
        ok,
        z.And(start < new, new <= total, count + 1 <= new, count + 1 <= 128),
    )
    prove(
        "next carried suffix and read cursor agree",
        ok,
        z.And(keep == z.If(after > new, after - new, 0), keep >= 0, keep <= 15),
    )
    prove(
        "carried bytes keep their absolute positions",
        ok + [i >= 0, i < keep],
        z.And(new + i == start + span + i, new + i < after, new + i < total),
    )
    prove("final HDU leaves no carried data", ok + [new == total], keep == 0)


def cards():
    value = z.BitVec("byte", 8)
    prove(
        "printable ASCII comparison including wrapping subtraction",
        [],
        z.ULE(value - 32, 94) == z.And(z.UGE(value, 32), z.ULE(value, 126)),
    )
    n, continued, idx = z.Ints("n continued idx")
    bounds = [n >= 1, n < 16 * 36, 0 <= continued, continued < n]
    prove(
        "logical cards fit within the validated header",
        bounds,
        z.And(1 <= n - continued, n - continued < 576),
    )
    prove("ordinary card adds one logical entry", bounds, (n + 1) - continued == n - continued + 1)
    prove("continuation preserves length", bounds, (n + 1) - (continued + 1) == n - continued)
    prove(
        "formats use one-based field numbers",
        [1 <= n, n <= 999, 1 <= idx, idx <= n],
        z.And(0 <= idx - 1, idx - 1 < n),
    )


if __name__ == "__main__":
    windows()
    cards()
