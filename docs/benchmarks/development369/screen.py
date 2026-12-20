"""One-byte FITS perturbations. Compare each admitted branch with a real Astropy open."""

import io
import warnings
from collections import Counter

from astropy.io import fits
from rastropy._native import PrimaryHeader

from docs.benchmarks.development275.schedule import require


def observe(fn, *args):
    with warnings.catch_warnings(record=True) as events:
        warnings.simplefilter("always")
        try:
            value = fn(*args)
        except Exception as e:
            outcome = ("error", type(e), repr(e.args))
        else:
            outcome = ("ok", type(value), value.hex() if type(value) is float else repr(value))
    return outcome, tuple((w.category, str(w.message)) for w in events)


def decode(selected, key):
    kind, text = selected
    if kind == 0:
        raise KeyError(f"Keyword {key.upper()!r} not found.")
    if kind == 2:
        return fits.Card.fromstring(text).value
    return text


def check():
    hdu = fits.PrimaryHDU()
    hdu.header["KEY"] = "X9:0 /3"
    hdu.header["COUNT"] = 45
    hdu.header[""] = "Anything"
    hdu.header["HISTORY"] = "Comments"
    raw = bytearray(hdu.header.tostring().encode("ascii"))
    require(len(raw) == 2880 and raw[8 * 80 : 8 * 80 + 3] == b"END", "base header")
    stats = Counter()
    reader = PrimaryHeader()
    for offset in [*range(9 * 80), 9 * 80, 2879]:
        key = "COUNT" if offset // 80 == 5 else "KEY"
        previous = raw[offset]
        for byte in [0, *range(32, 127), 127, 255]:
            raw[offset] = byte
            data = bytes(raw)
            selected = reader.lookup(data, key)
            if selected is None:
                stats["fallback"] += 1
                continue
            require(reader.snapshot(key) == selected, "invalid snapshot")
            expected = observe(fits.getval, io.BytesIO(data), key)
            actual = observe(decode, selected, key)
            require(actual == expected, (offset, byte, expected, actual))
            stats[("missing", "text", "card")[selected[0]]] += 1
        raw[offset] = previous
    require(stats == {"fallback": 40501, "text": 28560, "card": 1321, "missing": 374}, stats)
    print(sum(stats.values()), "input positions and byte choices", dict(stats))


if __name__ == "__main__":
    check()
