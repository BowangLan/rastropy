"""Replay a deterministic mix of scalar spellings, ambiguous records and mutations."""

import hashlib
import json
import random
import struct
import warnings
from collections import Counter
from contextlib import nullcontext

from astropy.io import fits

import rastropy as rt

SEED = 3392026
N = 20000


def generate():
    rng = random.Random(SEED)

    def digits(n):
        return "".join(rng.choices("0123456789", k=n))

    for i in range(N):
        name = rng.choice(("A", "Z", "Q7", "TUNIT24", "OBJECT", "NAXIS1", "TEST", "LONGNAME"))
        sep = " " * rng.randrange(5)
        comment = " / " + rng.choice(("", "a / b", "S/N", "[e-]", "integration time", "!", "'x'"))
        sign = rng.choice(("-", "+", ""))
        mantissa = digits(rng.randint(1, 35))
        if i % 5 == 0:
            v = sign + mantissa
        elif i % 5 == 1:
            p = rng.randrange(len(mantissa) + 1)
            exp = (
                rng.choice(("D", "e", "E", "d"))
                + rng.choice(("", "+", "-"))
                + digits(rng.randint(1, 5))
            )
            v = sign + mantissa[:p] + "." + mantissa[p:] + rng.choice(("", exp))
        elif i % 5 == 2:
            v = rng.choice(("T", "F", "''", "'x   '", "'AXIS.1: 1'", "'A / B'", "''/'", "'a''b'"))
        elif i % 5 == 3:
            v = "'" + "".join(chr(rng.randrange(32, 127)) for _ in range(rng.randrange(52))) + "'"
        else:
            v = "".join(rng.choices("001.EeDdT+-' /", k=rng.randrange(1, 45)))
        text = (name.ljust(8) + "= " + sep + v + sep + comment).ljust(80)[:80]
        yield text, rng.choice((0, 1, 2, 3, -1, -4, slice(None, None, -1))), rng.randrange(4)


def encode(x):
    if isinstance(x, tuple):
        return tuple(map(encode, x))
    if type(x) is float:
        return ("float", struct.pack(">d", x).hex())
    if x is fits.card.UNDEFINED:
        return ("undefined",)
    return type(x).__name__, repr(x)


def trial(work, active):
    digest = hashlib.sha256()
    groups = Counter()
    with rt.capture_dispatch() as log, rt.accelerate_fits_cards() if active else nullcontext():
        for image, idx, pre in work:
            c = fits.Card.fromstring(image)
            row = []
            with warnings.catch_warnings(record=True) as messages:
                warnings.simplefilter("always")
                try:
                    if pre:
                        getattr(c, ("keyword", "value", "comment")[pre - 1])
                except Exception as exc:
                    row.append([type(exc).__name__, str(exc)])
                for op in (idx, slice(None)):
                    try:
                        result = encode(c[op])
                        groups["success"] += 1
                    except Exception as exc:
                        result = [type(exc).__name__, str(exc)]
                        groups[type(exc).__name__] += 1
                    row.append([result, [(k, encode(v)) for k, v in vars(c).items()]])
                row.append([(w.category.__name__, str(w.message)) for w in messages])
            digest.update(json.dumps(row, ensure_ascii=True, separators=(",", ":")).encode())
    return dict(digest=digest.hexdigest(), outcomes=dict(groups)), {
        "|".join(k): v for k, v in log.items()
    }


def main():
    work = list(generate())
    report = {}
    for strip in (False, True):
        with (
            fits.conf.set_temp("strip_header_whitespace", strip),
            fits.conf.set_temp("enable_record_valued_keyword_cards", True),
        ):
            stock, control = trial(work, False)
            current, calls = trial(work, True)
            if (
                stock != current
                or control
                or calls.get("fits.Card.__getitem__|rust|scalar fields", 0) == 0
            ):
                raise RuntimeError((stock, current, calls))
            report[str(strip)] = dict(**stock, dispatch=calls)
    print(json.dumps(dict(seed=SEED, images=N, settings=report), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
