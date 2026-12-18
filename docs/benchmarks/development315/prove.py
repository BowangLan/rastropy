"""Finite-word and integer lemmas for image packing. No FFT is modeled."""

from z3 import UGE, ULT, And, BitVec, Bool, Extract, If, Ints, Not, Or, Solver, unsat


def prove(name, assumptions, claim):
    s = Solver()
    s.set(timeout=10000)
    s.add(*assumptions, Not(claim))
    if s.check() != unsat:
        raise AssertionError((name, s))
    print("No counterexample for", name)


def main():
    n, p, i = Ints("length padded position")
    begin = p / 2 - n / 2
    end = p / 2 + (n + 1) / 2
    prove(
        "centering on either axis",
        [0 < n, n <= p, i >= 0, i < n],
        And(end == begin + n, begin >= 0, end <= p, begin + i >= 0, begin + i < end),
    )
    r, c, s, t, h, w = Ints("r c s t h w")
    bounds = [h > 0, w > 0, h * w <= 2**22, r >= 0, r < h, c >= 0, c < w]
    prove(
        "destination address",
        bounds,
        And(r * w + c >= 0, r * w + c < h * w, 16 * (r * w + c) + 15 < 2**31),
    )
    prove(
        "distinct output cells",
        [*bounds, s >= 0, s < h, t >= 0, t < w, Or(s != r, c != t)],
        r * w + c != s * w + t,
    )
    for width, exponent, mantissa, limit in (
        (32, 8, 23, 0x7F800000),
        (64, 11, 52, (1023 + 128) << 52),
    ):
        x = BitVec("word", width)
        mag = x & (2 ** (width - 1) - 1)
        exp = Extract(width - 2, mantissa, x)
        bits = Extract(mantissa - 1, 0, x)
        special = exp == 2**exponent - 1
        inf = (2**exponent - 1) << mantissa
        qnan = inf + (1 << (mantissa - 1))
        signaling = And(special, bits != 0, Extract(mantissa - 1, mantissa - 1, x) == 0)
        prove(f"{width}-bit invalid classification", [], UGE(mag, inf) == special)
        prove(
            f"{width}-bit signaling exclusion",
            [],
            (And(UGE(mag, inf), mag != inf, ULT(mag, qnan))) == signaling,
        )
        prove(f"{width}-bit finite scan", [], ULT(mag, limit) == ULT(exp, limit >> mantissa))
        y = BitVec("other", width)
        maximum = If(UGE(mag, y), mag, y)
        prove(
            f"{width}-bit maximum reduction step",
            [],
            ULT(maximum, limit) == And(ULT(mag, limit), ULT(y, limit)),
        )
    a, b = BitVec("flag_a", 8), BitVec("flag_b", 8)
    prove("all-clear scan step", [], ((a | b) == 0) == And(a == 0, b == 0))
    stale = Bool("previous_invalid")
    missing = Bool("nonfinite")
    mask = Bool("masked")
    accepted = If(Or(mask, missing), 1, 0) == If(stale, 1, 0)
    prove("weight input equality", [accepted], If(stale, 0, 1) == If(Or(mask, missing), 0, 1))


if __name__ == "__main__":
    main()
