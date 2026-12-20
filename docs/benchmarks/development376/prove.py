"""Unsigned FITS word, address and example output invariants. No FITS parser model."""

import z3 as z

from docs.benchmarks.development279.prove import prove
from docs.benchmarks.development372.prove import windows
from docs.benchmarks.development373.prove import selection, shapes, workflows


def words():
    for width in (2, 4, 8):
        bits = width * 8
        offset = 1 << (bits - 1)
        raw = [z.BitVec(f"b{i}", 8) for i in range(width)]
        stored = z.Concat(*raw)
        # Astropy casts the signed word to unsigned and subtracts in place.
        numpy = stored - offset
        physical = z.SignExt(1, stored) + offset
        prove(f"{bits} exact physical value", [], z.ZeroExt(1, numpy) == physical)
        # decode mutates byte zero before reversing. pixels reads in reverse
        # order, toggling only when the source index is zero.
        private = list(reversed([raw[0] ^ 128, *raw[1:]]))
        copied = [raw[j] ^ (128 if j == 0 else 0) for j in reversed(range(width))]
        little = z.Concat(*reversed(copied))
        prove(f"{bits} copy equals unsigned subtraction", [], little == numpy)
        prove(f"{bits} in place equals copy", [], z.Concat(*private) == z.Concat(*copied))
        prove(f"{bits} invertible with no rounding", [], little ^ offset == stored)
        n, i, j, k, a, b = z.Ints("n i j k a b")
        bounds = [0 < n, width * n <= 2**30, 0 <= i, i < n, 0 <= k, k < width]
        rev = width * i + (width - 1 - k)
        prove(
            f"{bits} reversal confined to one word",
            bounds,
            z.And(0 <= rev, rev < n * width, rev / width == i, rev < 2**30),
        )
        prove(
            f"{bits} later word untouched",
            [*bounds, i < j, j < n],
            rev < j * width,
        )
        size = width * n
        prove(
            f"{bits} separate byte intervals",
            [*bounds, a >= 0, b >= 0, z.Or(a - b >= size, b - a >= size)],
            z.Or(a + size <= b, b + size <= a),
        )
    q = z.BitVec("jwst_dq", 32)
    for flag in (1, 256):
        prove(
            f"JWST bit {flag} unaffected by unsigned encoding",
            [],
            ((q ^ (1 << 31)) & flag) == (q & flag),
        )


if __name__ == "__main__":
    windows()
    shapes()
    selection()
    workflows()
    words()
