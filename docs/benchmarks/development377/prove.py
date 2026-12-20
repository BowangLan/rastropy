"""IEEE NaN classification and integer layout lemmas for the packed FITS masks."""

import z3 as z

from docs.benchmarks.development279.prove import prove


def ieee():
    for width, fp, inf in [(4, z.Float32(), 0x7F800000), (8, z.Float64(), 0x7FF0000000000000)]:
        bits = width * 8

        def missing(v, inf=inf, bits=bits):
            return z.UGT(v & (2 ** (bits - 1) - 1), inf)

        def ieee_nan(v, fp=fp):
            return z.fpIsNaN(z.fpBVToFP(v, fp))

        # The concatenation is in storage order, high byte first.
        x, y = (z.Concat(*(z.BitVec(f"{word}{i}", 8) for i in range(width))) for word in "xy")
        prove(f"IEEE {bits} numeric element", [], missing(x) == ieee_nan(x))
        prove(
            f"IEEE {bits} pair masks if either component is NaN",
            [],
            z.Or(missing(x), missing(y)) == z.Or(ieee_nan(x), ieee_nan(y)),
        )


def positions():
    n, i, k, size = z.Ints("n i k size")
    for step in [4, 8, 16]:
        # size is the count of elements, including any vector repeat.
        bounds = [0 < n, 0 < k, k * step <= 4096, n * k * step <= 3 << 30, size == n * k]
        r, j = z.Ints("r j")
        cell = [*bounds, 0 <= j, j < k, 0 <= r, r < n]
        idx = r * k + j
        prove(f"{step} byte element index", cell, z.And(0 <= idx, idx < size, idx < 2**30))
        prove(f"{step} byte next row", cell, (r * k + k) == (r + 1) * k)
    bits = (size + 7) / 8
    prove(
        "packed byte and bit are in bounds",
        [0 < size, size <= (3 << 30) // 4, 0 <= i, i < size],
        z.And(0 <= i / 8, i / 8 < bits, bits <= 96 << 20, i == 8 * (i / 8) + i % 8),
    )
    for bit in range(8):
        byte = z.BitVec("byte", 8)
        updated = byte | (0x80 >> bit)
        prove(
            f"element {bit} sets only its MSB-first position",
            [],
            z.And(
                *[
                    z.Extract(7 - j, 7 - j, updated)
                    == (1 if j == bit else z.Extract(7 - j, 7 - j, byte))
                    for j in range(8)
                ]
            ),
        )


def tiles():
    stride, off, width, start, last, index = z.Ints("stride off width start last index")
    # A partial final tile ends at a full row, since the byte length and
    # every full tile length are multiples of stride.
    layout = [
        0 < stride,
        stride <= 2**20,
        0 <= off,
        0 < width,
        off + width <= stride,
        0 <= start,
        start <= index,
        index < last,
        last * stride <= 3 << 30,
    ]
    loc = start * stride + (index - start) * stride + off
    prove("same address as scalar row walk", layout, loc == index * stride + off)
    prove(
        "complete field in tile", layout, z.And(start * stride <= loc, loc + width <= last * stride)
    )
    delta, count, item = z.Ints("delta count item")
    prove(
        "complete record element",
        [*layout, item > 0, count > 0, width == item * count, 0 <= delta, delta < count],
        z.And(loc <= loc + delta * item, loc + (delta + 1) * item <= loc + width),
    )


if __name__ == "__main__":
    ieee()
    positions()
    tiles()
