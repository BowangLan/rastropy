"""Exercise the recognizer's acceptances against Astropy's unmodified parser."""

import random
import warnings

from astropy.units.format import FITS, Generic

from rastropy import _native, _unit_text


def product(r):
    words = "cm km s GeV m g Hz erg sr nm pix K ct eV TeV h Angstrom".split()
    exponents = [
        "",
        "",
        "+2",
        "-1",
        "+1",
        "0",
        "2",
        "**(0)",
        "^-2",
        "**(+1)",
        " ** 1",
        "^2",
        "**-1",
        "**(+0)",
    ]

    def factor():
        return r.choice(words) + r.choice(exponents)

    text = factor()
    for _ in range(r.randrange(3)):
        text += r.choice(["  ", " * ", "*", " "]) + factor()
    return r.choice([text, text, text, "(" + text + ")"])


def observe(unit):
    return (
        type(unit),
        tuple(vars(unit)),
        type(unit.scale),
        repr(unit.scale),
        tuple(map(id, unit.bases)),
        [(type(p), repr(p)) for p in unit.powers],
        repr(unit),
    )


def exercise(r, cls):
    scales = [
        "",
        "",
        "10-17 ",
        "10**3 ",
        "10**(+5) ",
        "10**(-9) ",
        "10+9 ",
        "1e-17 ",
        "1E8 ",
        "1.23e+3 ",
        "1 ",
    ]
    accepted = 0
    for _ in range(5000):
        a = product(r)
        s = r.choice(scales) + r.choice([a, a, a + " / " + product(r), "/ (" + a + ")", "/" + a])
        syntax = _native.unit_expression(s, cls is FITS)
        if syntax is None:
            continue
        candidate = _unit_text._evaluate(cls, syntax)
        if candidate is None:
            continue
        actual = observe(candidate)
        try:
            expected = observe(cls.parse(s))
        except Exception as error:
            raise AssertionError((cls.name, s, actual)) from error
        if actual != expected:
            raise AssertionError((cls.name, s, actual, expected))
        accepted += 1
    print(f"{cls.name} {accepted} accepted of 5000, all match")
    if accepted == 0:
        raise AssertionError("empty domain")


def outcome(operation):
    with warnings.catch_warnings(record=True) as messages:
        warnings.simplefilter("always")
        try:
            value = operation()
        except Exception as error:
            result = type(error), str(error)
        else:
            result = observe(value) if value is not None else None
        return result, [(w.category, str(w.message), w.filename, w.lineno) for w in messages]


def sweep(cls):
    accepted = grammar = lookup = 0
    names = sorted(cls._units)
    scale = "1e-17 " if cls is Generic else "10**(-17) "
    for name in names:
        for text in (
            name + "2 / s",
            scale + name + "^-2",
            "(s * " + name + " * m) / (cm s)",
            name + "**(-99)",
        ):
            syntax = _native.unit_expression(text, cls is FITS)
            if syntax is None:
                grammar += 1
                continue
            actual = outcome(lambda expr=syntax: _unit_text._evaluate(cls, expr))
            if actual[0] is None:
                lookup += 1
                continue
            expected = outcome(lambda word=text: cls.parse(word))
            if actual != expected:
                raise AssertionError((cls.name, text, actual, expected))
            accepted += 1
    print(
        f"{cls.name} {len(names)} names, {accepted} matched, "
        f"{grammar} grammar declines, {lookup} lookup declines"
    )
    if accepted == 0 or accepted + grammar + lookup != 4 * len(names):
        raise AssertionError("incomplete registry sweep")


if __name__ == "__main__":
    generator = random.Random(2992026)
    for fmt in (Generic, FITS):
        exercise(generator, fmt)
    for fmt in (Generic, FITS):
        sweep(fmt)
