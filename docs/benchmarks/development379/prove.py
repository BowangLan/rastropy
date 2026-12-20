"""Exact-integer and byte layout lemmas, independent of the Python or Rust process."""

import z3 as z

from docs.benchmarks.development279.prove import prove


def integers():
    # Exact binary64 representation for every signed integer in the closed
    # interval. For each bin find a normalized 53-bit significand and a
    # normal exponent. Check reconstruction over mathematical integers.
    x = z.Int("x")
    a = z.If(x < 0, -x, x)
    inside = [-(2**53) <= x, x <= 2**53]
    bins = [z.And(2**e <= a, a < 2 ** (e + 1)) for e in range(54)]
    prove("absolute bound and bin coverage", inside, z.Or(x == 0, *bins))
    for e, bounds in enumerate(bins):
        shift = 52 - e
        sig = a * (1 << shift) if shift >= 0 else a / 2
        signed = z.If(x < 0, -sig, sig)
        prove(
            f"integer binary64 bin {e}",
            [*inside, bounds],
            z.And(
                2**52 <= sig,
                sig < 2**53,
                1 <= e + 1023 < 2047,
                x * 2**52 == signed * 2**e,
            ),
        )
    # Check the guard including the sentinel -1 for 64-bit overflow.
    n, out, overflow = z.Ints("n out overflow")
    fits = z.And(-(2**63) <= n, n < 2**63)
    conversion = z.If(
        fits, z.And(out == n, overflow == 0), z.And(out == -1, overflow == z.If(n < 0, -1, 1))
    )
    accepted = z.And(overflow == 0, -(2**53) <= out, out <= 2**53)
    prove("signed conversion guard", [conversion], accepted == z.And(-(2**53) <= n, n <= 2**53))
    prove("accepted conversions preserve the integer", [conversion, accepted], out == n)


def memory():
    # No floating-point operation, including on NaN payloads and signed zero.
    bits = z.BitVec("bits", 64)
    octets = [z.Extract(8 * i + 7, 8 * i, bits) for i in range(8)]
    prove("binary64 little-endian store and load", [], z.Concat(*reversed(octets)) == bits)
    index = z.Int("index")
    # One 0-d ndarray slot. Buffer existence and size come from the NumPy C API.
    prove(
        "byte inside one binary64 value",
        [0 <= index, index < 8],
        z.And(0 <= index * 8, index * 8 + 7 < 64),
    )
    for width in (4, 8):
        re, im = z.BitVecs("real imag", width * 8)
        full = z.Concat(im, re)
        prove(
            f"complex{width * 16} component offsets",
            [],
            z.And(
                z.Extract(width * 8 - 1, 0, full) == re,
                z.Extract(width * 16 - 1, width * 8, full) == im,
            ),
        )


if __name__ == "__main__":
    integers()
    memory()
