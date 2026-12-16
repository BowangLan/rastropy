"""Local bit-vector obligations for conversion, padding, selection and bounds."""

import z3 as z

from docs.benchmarks.development285.prove import show


def unpack(x, i):
    return z.LShR(x, 7 - i) & 1


def native(bits):
    if len(bits) == 8:
        word = z.Concat(*reversed(bits))
        return z.Extract(63, 56, word * 0x8040201008040201)
    byte = z.BitVecVal(0, 8)
    for i, bit in enumerate(bits):
        byte |= bit << (7 - i)
    return byte


def astropy(bits):
    out = z.BitVecVal(0, 8)
    for bit in bits:
        out = (out << 1) + bit
    return out << (8 - len(bits))


def bits():
    v, a, b = z.BitVecs("v a b", 8)
    show("Byte OR checks canonical storage", [], z.ULE(a | b, 1) == z.And(z.ULE(a, 1), z.ULE(b, 1)))
    for i in range(8):
        stock = z.If((v & (128 >> i)) != 0, z.BitVecVal(1, 8), z.BitVecVal(0, 8))
        show(f"Expansion in lane {i}", [], unpack(v, i) == stock)
    for n in range(1, 9):
        row = [z.BitVec(f"bit_{j}", 8) for j in range(n)]
        domain = [z.ULE(x, 1) for x in row]
        out = native(row)
        show(f"Packed {n} lanes equal Astropy", domain, out == astropy(row))
        show(
            f"Recover {n} logical values",
            domain,
            z.And(*(unpack(out, i) == x for i, x in enumerate(row))),
        )
        projection = native([unpack(v, i) for i in range(n)])
        show(f"Clear only unused bits after {n} lanes", [], projection == (v & (255 << (8 - n))))
    cls, kind = z.BitVecs("cls kind", 32)
    show(
        "Pass 8 SOURCE and FRONT tests",
        [],
        z.And(unpack(z.Extract(7, 0, cls), 0) == 1, unpack(z.Extract(7, 0, kind), 7) == 1)
        == z.And(cls & 128 != 0, kind & 1 != 0),
    )


def layout():
    width, byte, i, stride = z.Ints("width byte i stride")
    cols = (width + 7) / 8
    bounds = [1 <= width, width <= 4096]
    show(
        "Stored row length",
        bounds,
        z.And(
            cols == (width - 1) / 8 + 1, cols <= 512, 0 <= 8 * cols - width, 8 * cols - width < 8
        ),
    )
    show(
        "Each logical position belongs to one byte",
        [*bounds, 0 <= i, i < width],
        z.And(0 <= i / 8, i / 8 < cols, 8 * (i / 8) + i % 8 == i, 0 <= i % 8, i % 8 < 8),
    )
    show(
        "Leave adjacent records untouched",
        [*bounds, stride >= cols, 0 <= byte, byte < cols],
        byte < stride,
    )
    raw, logical, size, length, j = z.Ints("raw logical size length j")
    show(
        "Separate raw and logical buffers",
        [
            raw >= 0,
            logical >= 0,
            0 <= i,
            i < size,
            0 <= j,
            j < length,
            z.Not(z.And(raw < logical + length, logical < raw + size)),
        ],
        raw + i != logical + j,
    )
    row, rows = z.Ints("row rows")
    show(
        "Strided row within checked span",
        [*bounds, 0 <= row, row < rows, 0 <= byte, byte < cols, stride >= cols],
        z.And(0 <= row * stride + byte, row * stride + byte < (rows - 1) * stride + cols),
    )


if __name__ == "__main__":
    bits()
    layout()
