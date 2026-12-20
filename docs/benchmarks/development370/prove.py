"""Integer obligations for the bounded header planner and its independent indices."""

import z3 as z

from docs.benchmarks.development279.prove import prove


def block(n):
    return ((n + 2879) / 2880) * 2880


def bounds():
    size, slot, blocks, n, end = z.Ints("size slot blocks n end")
    frame = [blocks >= 1, blocks <= 16, size == blocks * 2880, slot >= 0, slot < 36 * blocks]
    prove(
        "all name and value bytes in the card",
        frame,
        z.And(
            80 * slot >= 0,
            80 * slot + 8 < 80 * slot + 10,
            80 * slot + 30 < 80 * (slot + 1),
            80 * slot + 80 <= size,
        ),
    )
    axes = z.Int("axes")
    prove(
        "fixed part fits in the first complete block",
        [axes >= 0, axes <= 4],
        z.And(3 + axes + 3 <= 36, (3 + axes + 3) * 80 <= 2880),
    )
    used = block(80 * (end + 1))
    layout = frame + [slot < end, end < 36 * blocks]
    prove(
        "rounding includes all fields and end card",
        layout,
        z.And(
            80 * (slot + 1) <= 80 * end,
            80 * (end + 1) <= used,
            used <= size,
            used % 2880 == 0,
            used - 2880 < 80 * (end + 1),
        ),
    )
    prove(
        "padding lies inside declared span",
        layout + [80 * end + 8 <= n, n < used],
        z.And(n >= 0, n < size, n / 80 >= end),
    )
    i, j = z.Ints("start continuation")
    prove(
        "continuations do not escape the selected header",
        layout + [0 <= i, i <= j, j < end],
        z.And(80 * i <= 80 * j, 80 * j + 80 <= used, (j - i + 1) * 80 <= 46080),
    )
    first, second, total, addr = z.Ints("first second total addr")
    both = [first >= 2880, first <= 46080, second >= 2880, second <= 46080, total >= first + second]
    prove(
        "first extension fits in a two-header read",
        both,
        first + second <= z.If(total < 92160, total, 92160),
    )
    prove(
        "extension offset maps to the same file byte",
        both + [0 <= addr, addr < second],
        z.And(
            first <= first + addr,
            first + addr < total,
            first + addr < 92160,
            first + addr - first == addr,
        ),
    )
    prove(
        "primary ends before any extension card",
        both + [0 <= addr, addr < first, 0 <= j, 80 * (j + 1) <= second],
        first + 80 * j > addr,
    )


def payload():
    val, w, n, total = z.Ints("result width count total")
    maxsize = 2**64 - 1
    valid = [w > 0, n >= 0, n <= 9999999999, val == w * n, val <= maxsize]
    prove(
        "checked product has no discarded bits",
        valid,
        z.And(val >= 0, (w * n) % (maxsize + 1) == val),
    )
    prove(
        "zero table rows have zero data bytes",
        valid,
        z.Or(z.And(val == 0, n == 0), z.And(n > 0, val > 0)),
    )
    limit = [0 <= val, val <= maxsize, block(val) <= maxsize]
    prove(
        "block padding minimal after checked multiply",
        limit,
        z.And(block(val) >= val, block(val) % 2880 == 0, block(val) - val < 2880),
    )
    prove("maximum unpadded payload is detected", [val == maxsize], block(val) > maxsize)
    start, used = z.Ints("offset header")
    span = limit + [
        start >= 0,
        used > 0,
        total <= maxsize,
        total >= start,
        used + block(val) <= total - start,
    ]
    prove(
        "complete body in file and addition represents it",
        span,
        z.And(start + used + val <= total, start + used + block(val) <= maxsize),
    )
    prove(
        "the next full block cannot fit a truncated body",
        span + [val > 0],
        start + used + block(val) - 2880 < start + used + val,
    )


def index():
    i, n, j, k = z.Ints("i n j k")
    matches = z.Array("matches", z.IntSort(), z.BoolSort())
    first = [
        0 <= i,
        i < n,
        matches[i],
        z.ForAll(k, z.Implies(z.And(k >= 0, k < i), z.Not(matches[k]))),
    ]
    prove("first matching card survives every later append", first + [n <= j, matches[j]], i < j)
    # Distinct abstract locations stand for lists newly allocated on every call.
    store = z.Array("values", z.IntSort(), z.IntSort())
    prove(
        "an edit to one card leaves a disjoint card unchanged",
        [i != j],
        z.Store(store, i, k)[j] == store[j],
    )


if __name__ == "__main__":
    bounds()
    payload()
    index()
