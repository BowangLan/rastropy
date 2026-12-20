"""Integer, prefix and first-occurrence facts for the bounded FITS reader."""

import z3 as z

from docs.benchmarks.development279.prove import prove


def positions():
    blocks, end, slot, k = z.Ints("blocks end slot k")
    size = 2880 * blocks
    used = ((end + 36) / 36) * 2880
    layout = [1 <= blocks, blocks <= 16, 4 <= end, end < blocks * 36]
    prove(
        "end padded to first containing block",
        layout,
        z.And(
            80 * (end + 1) <= used,
            used <= size,
            used % 2880 == 0,
            used - 2880 < 80 * (end + 1),
            used <= 46080,
        ),
    )
    prove(
        "end card and padding bytes",
        layout + [80 * end + 8 <= k, k < used],
        z.And(0 <= k, k < size, k / 80 >= end),
    )
    field = layout + [slot >= 0, slot < end]
    start = 80 * slot
    prove(
        "field inside retained prefix",
        field,
        z.And(start >= 0, start + 80 <= 80 * end, 80 * end < used, start + 80 < 2**16),
    )
    length, last = z.Ints("string_length exclusive_end")
    text = field + [8 <= length, length <= 68, 0 <= last, last <= length]
    prove(
        "quoted text stays inside one card",
        text,
        z.And(
            start + 11 <= start + 11 + last,
            start + 11 + last <= start + 11 + length,
            start + 11 + length < start + 80,
        ),
    )
    prove("text byte retains row index", text + [0 <= k, k < last], (start + 11 + k) / 80 == slot)
    prove(
        "initial read covers first eight blocks",
        layout + [end < 288],
        used <= z.If(size <= 23040, size, 23040),
    )
    prove(
        "second read completes longer primary header",
        layout + [end >= 288],
        z.And(23040 < used, used - 23040 <= 23040, size - 23040 >= used - 23040),
    )


def normalize():
    def accepted(x):
        return z.Or(z.And(65 <= x, x <= 90), z.And(48 <= x, x <= 57), x == 45, x == 95)

    def upper(x):
        return z.If(z.And(97 <= x, x <= 122), x - 32, x)

    a, b = z.Ints("first second")
    chars = [0 <= a, a < 128, accepted(upper(a))]
    prove(
        "ordinary ASCII normalized once", chars, z.And(upper(upper(a)) == upper(a), upper(a) != 32)
    )
    prove(
        "only case aliases collide",
        chars + [0 <= b, b < 128, upper(a) == upper(b)],
        z.Or(a == b, z.And(65 <= a, a <= 90, b == a + 32), z.And(65 <= b, b <= 90, a == b + 32)),
    )
    i, n = z.Ints("key_index key_size")
    prove(
        "eight-byte space padding",
        chars + [1 <= n, n <= 8, 0 <= i, i < 8],
        (z.If(i < n, upper(a), 32) == 32) == (i >= n),
    )


def equality():
    # The equality check is pointwise for every byte in the stored prefix.
    left, right = (
        z.Array("stored", z.IntSort(), z.IntSort()),
        z.Array("current", z.IntSort(), z.IntSort()),
    )
    i, n, start, length, j = z.Ints("idx prefix start len j")
    same = z.ForAll(i, z.Implies(z.And(i >= 0, i < n), left[i] == right[i]))
    span = [same, n >= 2880, n <= 46080, 0 <= start, start + length <= n, 0 <= j, j < length]
    prove("cached slice uses current bytes", span, left[start + j] == right[start + j])
    # Index labels are abstract. Equal prefixes must have the same ordered
    # deterministic scan. Linear search stops at the first matching label.
    labels = z.Array("labels", z.IntSort(), z.IntSort())
    key, first, dup = z.Ints("key first dup")
    earlier = z.ForAll(i, z.Implies(z.And(0 <= i, i < first), labels[i] != key))
    hit = [
        0 <= first,
        first < n,
        labels[first] == key,
        earlier,
        0 <= dup,
        dup < n,
        labels[dup] == key,
    ]
    prove("first physical occurrence beats every duplicate", hit, first <= dup)
    prove("capacity after an insertion", [0 <= n, n <= 64], z.If(n == 64, n - 1, n) + 1 <= 64)


if __name__ == "__main__":
    positions()
    normalize()
    equality()
