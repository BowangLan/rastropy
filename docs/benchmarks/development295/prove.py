"""Check the conditional prediction rewrite and its numerical range obligations."""

import z3 as z

from docs.benchmarks.development281.prove import lookup, prove


def bounds():
    # Outward enclosures. The Rust 1e-10 threshold exceeds 1e-11 exactly.
    # First prove a normal exact product, then allow a factor of two in
    # either direction to enclose its nearest binary64 rounding.
    d, s, delta, scale, ds1, ds2, luminosity = z.Reals("d s delta scale ds1 ds2 luminosity")
    lo, hi = z.RealVal("1e-11"), z.RealVal("1e9")
    domain = [z.And(lo <= a, a <= hi) for a in (d, s, delta)]
    domain.extend([1 <= scale, scale <= 13])
    for name, raw, rounded in (
        ("deflector product", scale * d, ds1),
        ("source product", ds1 * s, ds2),
        ("time delay", ds2 / delta, None),
        ("squared scale", scale * scale, luminosity),
        ("log input", luminosity * z.If(s < z.RealVal("1e-5"), z.RealVal("1e-5"), s), None),
    ):
        prove(name, domain, z.And(z.RealVal("1e-34") < raw, raw < z.RealVal("1e32")))
        if rounded is not None:
            domain.extend([raw / 2 <= rounded, rounded <= 2 * raw])


def sharing():
    # Uninterpreted operations on *bits*. Addition here represents the
    # reference's promotion to double followed by one rounded operation.
    bits = z.BitVecSort(64)
    d, s, a = (z.Const(k, bits) for k in ("lens", "source", "anchor"))
    lookup, plus_one, clamp, log5 = (
        z.Function(name, bits, bits) for name in ("lookup", "plus_one", "clamp", "log5")
    )
    mul, sub, div = (z.Function(name, bits, bits, bits) for name in ("mul", "sub", "div"))

    def angular(redshift):
        return div(lookup(redshift), plus_one(redshift))

    def magnitude(redshift, distance):
        k = plus_one(redshift)
        return log5(mul(mul(k, k), clamp(distance)))

    # The original three helpers separately query the same source.
    dd = angular(d)
    dds = div(sub(lookup(s), lookup(d)), plus_one(s))
    stock = (
        clamp(div(mul(mul(plus_one(d), dd), angular(s)), dds)),
        clamp(dd),
        sub(magnitude(s, angular(s)), magnitude(a, angular(a))),
    )
    # Independent variables for values retained by predict(). Bind each
    # just once to the interpolated bits at that redshift.
    cd, cs, ca = (z.Const(k, bits) for k in ("cd", "cs", "ca"))
    bindings = [cd == lookup(d), cs == lookup(s), ca == lookup(a)]
    lens = div(cd, plus_one(d))
    source = div(cs, plus_one(s))
    anchor = div(ca, plus_one(a))
    denominator = div(sub(cs, cd), plus_one(s))
    current = (
        clamp(div(mul(mul(plus_one(d), lens), source), denominator)),
        clamp(lens),
        sub(magnitude(s, source), magnitude(a, anchor)),
    )
    prove(
        "prediction bits under shared operations",
        bindings,
        z.And(*(x == y for x, y in zip(stock, current, strict=True))),
    )

    # At lens and source redshifts 1 and 3 with comoving distances
    # 2e-6 and 8, applying the floor before the delay changes the result.
    small = z.RealVal("1e-6")
    floor = z.RealVal("1e-5")
    ds, dds = z.RealVal(2), (8 - 2 * small) / 4
    right, wrong = 2 * small * ds / dds, 2 * floor * ds / dds
    prove("early clamp changes a delay", [], z.And(right < floor, floor < wrong))


if __name__ == "__main__":
    lookup()
    bounds()
    sharing()
