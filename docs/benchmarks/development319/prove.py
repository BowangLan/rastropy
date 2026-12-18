"""Check the integer invariants of the packed median and row batching."""

from z3 import ULE, And, BitVec, BitVecVal, Extract, If, Ints, Not, Solver, ZeroExt, unsat


def prove(label, assumptions, claim):
    solver = Solver()
    solver.set(timeout=30000)
    solver.add(*assumptions, Not(claim))
    if solver.check() != unsat:
        raise AssertionError(label)
    print("Verified", label)


def main():
    # Any row prefix that can accept one more draw has counts <= 126.
    packed = BitVec("counts", 128)
    ones = BitVecVal((2**128 - 1) // 255, 128)
    flags = ones * 128
    target = BitVec("target", 8)

    def lane(word, j):
        return Extract(8 * j + 7, 8 * j, word)

    valid = [ULE(lane(packed, j), 126) for j in range(16)]
    for rank in range(16):
        updated = packed + (ones << (8 * rank))
        prove(
            f"rank {rank} increments only its suffix",
            valid,
            And([lane(updated, j) == lane(packed, j) + int(j >= rank) for j in range(16)]),
        )

    hit = ((packed | flags) - ones * ZeroExt(120, target)) & flags
    prove(
        "select all lanes at or above threshold without a cross-byte borrow",
        [ULE(lane(packed, j), 127) for j in range(16)] + [ULE(1, target), ULE(target, 127)],
        And(
            [
                lane(hit, j) == If(ULE(target, lane(packed, j)), BitVecVal(128, 8), BitVecVal(0, 8))
                for j in range(16)
            ]
        ),
    )
    w, base, i, k = Ints("width base i k")
    prove(
        "block size",
        [1 <= w, w <= 65536],
        And(1 <= 524288 / w, w * (524288 / w) <= 524288),
    )
    prove(
        "global row-major draw ordinal",
        [1 <= w, 0 <= base, 0 <= i, 0 <= k, k < w],
        base * w + (i * w + k) == (base + i) * w + k,
    )
    prove(
        "middle ranks exist and differ by at most one",
        [w >= 1],
        And((w - 1) / 2 >= 0, w / 2 < w, w / 2 - (w - 1) / 2 == 1 - w % 2),
    )


if __name__ == "__main__":
    main()
