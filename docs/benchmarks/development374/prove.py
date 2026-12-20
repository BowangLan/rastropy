"""Bounded preview, cursor and disjoint view obligations for delayed images."""

import z3 as z

from docs.benchmarks.development279.prove import prove
from docs.benchmarks.development373.prove import shapes, workflows

BLOCK = 2880


def preview():
    start, size, used, offset = z.Ints("start size used offset")
    remaining = size - start
    limit = z.If(remaining < 16 * BLOCK, remaining, 16 * BLOCK)
    first = z.If(limit < 8 * BLOCK, limit, 8 * BLOCK)
    valid = [
        start >= 0,
        start % BLOCK == 0,
        remaining >= BLOCK,
        size % BLOCK == 0,
    ]
    prove(
        "preview sizes are aligned and bounded",
        valid,
        z.And(
            first >= BLOCK,
            first <= 8 * BLOCK,
            limit >= first,
            limit <= 16 * BLOCK,
            start + limit <= size,
            first % BLOCK == 0,
            limit % BLOCK == 0,
        ),
    )
    header = [*valid, used >= BLOCK, used <= limit, used % BLOCK == 0]
    byte = [*header, 0 <= offset, offset < used]
    part = z.If(offset < first, offset, offset - first)
    base = z.If(offset < first, start, start + first)
    prove(
        "a preview byte belongs to exactly one read at the same file position",
        byte,
        z.And(
            part >= 0,
            part < z.If(offset < first, first, limit - first),
            base + part == start + offset,
            z.Xor(offset < first, z.And(offset >= first, offset < limit)),
        ),
    )
    block = offset / BLOCK
    index = offset % BLOCK
    prove(
        "the block comparisons cover every header byte",
        byte,
        z.And(
            0 <= block,
            block < used / BLOCK,
            0 <= index,
            index < BLOCK,
            start + block * BLOCK + index == base + part,
        ),
    )
    i, j = z.Ints("i j")
    prove(
        "no other block or in-block position can name the same byte",
        [*byte, i >= 0, j >= 0, j < BLOCK, i * BLOCK + j == offset],
        z.And(block == i, index == j),
    )
    # The cursor model assumes successful full block reads from the same start.
    for n in range(1, 17):
        cursor = start
        for _ in range(n):
            cursor += BLOCK
        prove(
            f"{n} sequential reads consume exactly the admitted header",
            [*header, used == n * BLOCK],
            z.And(cursor == start + used, cursor <= start + limit),
        )


def intervals():
    start, used, span, payload, size, other, header, end = z.Ints(
        "start used span payload size other header end"
    )
    domain = [
        start >= 0,
        used >= BLOCK,
        payload >= 0,
        span >= used + payload,
        start + span <= size,
    ]
    offset = start + used
    padded = span - used
    prove(
        "delayed data offset and size preserve the next HDU boundary",
        domain,
        z.And(offset + padded == start + span, padded >= payload, offset + padded <= size),
    )
    x, y = z.Ints("x y")
    prove(
        "distinct ordered images cannot share a pixel byte even on one mapping",
        [
            *domain,
            other >= start + span,
            header >= BLOCK,
            other + header < end,
            end <= size,
            offset <= x,
            x < offset + payload,
            other + header <= y,
            y < end,
        ],
        z.And(0 <= x, x < y, y < size),
    )


def quality():
    # FITS signed storage, NumPy uint32 conversion with wrap, and raw byte oracle.
    word = z.BitVec("quality", 32)
    widened = z.SignExt(1, word) + z.BitVecVal(1 << 31, 33)
    converted = word - z.BitVecVal(1 << 31, 32)
    toggled = word ^ z.BitVecVal(1 << 31, 32)
    for sign in (0, 1):
        prove(
            f"JWST quality word with sign {sign} and exact 2**31 offset",
            [z.Extract(31, 31, word) == sign],
            z.And(widened == z.ZeroExt(1, converted), converted == toggled),
        )


if __name__ == "__main__":
    preview()
    intervals()
    quality()
    shapes()
    workflows()
