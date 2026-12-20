"""Conditional byte, tile and owner invariants for the record gather."""

import z3 as z

from docs.benchmarks.development279.prove import prove
from docs.benchmarks.development362.prove import intervals
from docs.benchmarks.development364.prove import ownership, publication


def byte_mapping():
    n, i, width, stride, byte = z.Ints("n i w stride byte")
    domain = [
        2 <= n,
        n <= 2**24,
        0 <= i,
        i < n,
        1 <= width,
        width <= 512,
        width <= stride,
        stride <= 65536,
        0 <= byte,
        byte < width,
    ]
    src = i * stride + byte
    dst = i * width + byte
    span = (n - 1) * stride + width
    prove("Last input byte is inside a checked span", domain, z.And(0 <= src, src < span))
    prove("Last output byte is inside a dense field", domain, z.And(0 <= dst, dst < n * width))
    prove(
        "All within-field offsets fit signed 64-bit",
        domain,
        z.And(n * width <= span, span <= 2**40),
    )
    prove("A dense whole-buffer copy uses the same offsets", [*domain, stride == width], src == dst)
    k, unit, j, b = z.Ints("count unit position part")
    cell = [*domain, k >= 1, unit >= 1, k * unit == width, 0 <= j, j < k, 0 <= b, b < unit]
    prove(
        "The vector byte lies inside its cell", cell, z.And(0 <= j * unit + b, j * unit + b < width)
    )
    prove(
        "C order has the same vector byte position",
        cell,
        (i * k + j) * unit + b == i * width + j * unit + b,
    )
    r, c = z.Ints("other_row other_byte")
    other = [*domain, 0 <= r, r < n, 0 <= c, c < width, z.Or(r < i, z.And(r == i, c < byte))]
    earlier = r * width + c
    prove("Distinct earlier bytes have smaller write offsets", other, earlier < dst)
    old = z.Array("input", z.IntSort(), z.BitVecSort(8))
    current = z.Array("output", z.IntSort(), z.BitVecSort(8))
    after = z.Store(current, dst, old[src])
    prove(
        "A write extends an equal byte prefix",
        [*other, earlier < dst, current[earlier] == old[r * stride + c]],
        z.And(after[dst] == old[src], after[earlier] == old[r * stride + c]),
    )
    total = z.Int("running_bytes")
    prove(
        "The accumulation guard includes exactly 3 GiB",
        [*domain, 0 <= total, total <= 3 * 2**30],
        (total + n * width <= 3 * 2**30) == (total <= 3 * 2**30 - n * width),
    )
    prove(
        "Even the first rejected sum fits 64-bit arithmetic",
        [*domain, 0 <= total, total <= 3 * 2**30],
        total + n * width < 2**34,
    )


def tiles():
    stride, t, q, r, n, i, k = z.Ints("stride tile quotient remainder n i k")
    candidate = 524288 / stride
    actual = z.If(candidate < 64, 64, z.If(candidate > 256, 256, candidate))
    prove(
        "The adaptive step is positive and bounded",
        [1 <= stride, stride <= 65536],
        z.And(64 <= actual, actual <= 256),
    )
    # Euclidean division i = q*t + r with 0 <= r < t.
    base = [
        64 <= t,
        t <= 256,
        2 <= n,
        n <= 2**24,
        0 <= i,
        i < n,
        q >= 0,
        0 <= r,
        r < t,
        i == q * t + r,
    ]
    lo = q * t
    hi = z.If(lo + t < n, lo + t, n)
    prove(
        "Each row is visited, including the short last tile",
        base,
        z.And(0 <= lo, lo <= i, i < hi, hi <= n, lo + t < 2**25),
    )
    prove(
        "No two tile indices visit the same row", [*base, k >= 0, k * t <= i, i < k * t + t], q == k
    )


def order():
    # An address sort permutes (reader, writer) pairs together. The
    # interval check establishes that neither write can affect either read.
    a, b, c, d = z.Ints("read_a write_a read_b write_b")
    data = z.Array("bytes", z.IntSort(), z.BitVecSort(8))
    pair = [b != d, b != a, b != c, d != a, d != c]
    first = z.Store(data, b, data[a])
    second = z.Store(data, d, data[c])
    prove(
        "Permuting two byte copies preserves all results",
        pair,
        z.Store(first, d, first[c]) == z.Store(second, b, second[a]),
    )
    prove(
        "Repeated reads can feed disjoint outputs",
        [*pair, a == c],
        z.And(z.Store(first, d, first[c])[b] == data[a], second[d] == data[a]),
    )


if __name__ == "__main__":
    intervals()
    ownership()
    publication()
    byte_mapping()
    tiles()
    order()
