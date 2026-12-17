"""Conditional proofs for lane packing, exponent reconstruction and fixed-matter reuse."""

import z3 as z
from table import table

from docs.benchmarks.development281.prove import prove


def lanes():
    i, n = z.Ints("i n")
    for w in (4, 8):
        start = (i / w) * w
        lane = i % w
        prove(
            f"{w}-lane query and output offsets",
            [3 <= n, n <= 1024, 0 <= i, i < n],
            z.And(
                0 <= lane,
                lane < w,
                0 <= start,
                start < n,
                start + lane == i,
                2 * (start + lane) + 1 < 2 * n,
                (n + w - 1) / w > (i / w),
            ),
        )
        block, j = z.Ints("block j")
        prove(
            f"unique owner at width {w}",
            [0 <= i, i < n, n <= 1024, 0 <= block, 0 <= j, j < w, block * w + j == i],
            z.And(block == i / w, j == lane),
        )


def scale_words():
    # In the [2^52, 2^53) binade, consecutive integer values have
    # consecutive encodings. Let k be the signed offset from 1.5 * 2^52.
    k = z.BitVec("k", 64)
    biased = 0x4338000000000000 + k
    index = biased & 127
    significand = z.BitVec("fraction", 64)
    domain = [k >= -94549, k <= 0, z.ULT(significand, 1 << 52)]
    high = (1023 << 52) + significand
    stored = high - (index << 45)
    reconstructed = stored + (biased << 45)
    prove(
        "wrapped table and exponent adjustment",
        domain,
        z.And(
            z.ULT(index, 128),
            index == z.URem(k, 128),
            reconstructed == high + ((k >> 7) << 52),
            z.LShR(reconstructed, 52) == 1023 + (k >> 7),
            z.UGE(z.LShR(reconstructed, 52), 284),
            z.ULE(z.LShR(reconstructed, 52), 1023),
            reconstructed & ((1 << 52) - 1) == significand,
        ),
    )
    rows = table(100)
    if rows != table(180) or len(rows) != 128:
        raise AssertionError("unstable table")
    for i, (head, tail) in enumerate(rows):
        if (head + (i << 45)) >> 52 != 1023 or (tail >> 52) & 2047 > 970:
            raise AssertionError((i, head, tail))
    print("128 scale words and tail exponents checked")


def range_reduction():
    x, step = z.Reals("x rounded_index")
    # Exact represented double, including the factor of 128.
    ratio = z.RealVal(0x171547652B82FE) / (1 << 45)
    biased = x * ratio + 6755399441055744
    prove("reduction binade", [-512 <= x, x <= 0], z.And(2**52 + 1 < biased, biased < 2**53 - 1))
    prove(
        "nearest integer offset",
        [
            -512 <= x,
            x <= 0,
            step >= x * ratio - z.RealVal("0.5"),
            step <= x * ratio + z.RealVal("0.5"),
            z.IsInt(step),
        ],
        z.And(step >= -94549, step <= 0),
    )


def density():
    # Both operations round the same exact real. Signed zero and the
    # IEEE implementation of each operation are separate assumptions.
    square = z.Real("rounded_square")
    prove(
        "exact input to binary64 rounding",
        [0 <= square, square <= 10**122],
        -square / 2 == square * z.RealVal("-0.5"),
    )
    words = z.BitVecSort(64)
    prefix, total, weight, scale, arg, vector = (
        z.Const(k, words) for k in ("prefix", "total", "weight", "scale", "argument", "vector_exp")
    )
    exp = z.Function("scalar_exp", words, words)
    add = z.Function("rounded_add", words, words, words)
    mul = z.Function("rounded_mul", words, words, words)
    prove(
        "ordered sample induction conditional on equal exp bits",
        [prefix == total, vector == exp(arg)],
        add(prefix, mul(weight, mul(vector, scale)))
        == add(total, mul(weight, mul(exp(arg), scale))),
    )


def grid():
    # Equal input words for each operation, including the rounded prefix.
    bits = z.BitVecSort(64)
    node, cached, om, fixed, scale, current, ref = (
        z.Const(k, bits) for k in ("z", "cached", "matter", "fixed", "scale", "prefix", "original")
    )
    cube = z.Function("plus_one_then_pow3", bits, bits)
    rule = z.Function("same_panel", bits, bits, bits)
    mul = z.Function("multiply", bits, bits, bits)
    add = z.Function("add", bits, bits, bits)
    prove(
        "interval scaling induction",
        [cached == cube(node), om == fixed, current == ref],
        add(current, mul(scale, rule(cached, fixed))) == add(ref, mul(scale, rule(cube(node), om))),
    )


if __name__ == "__main__":
    lanes()
    range_reduction()
    scale_words()
    density()
    grid()
