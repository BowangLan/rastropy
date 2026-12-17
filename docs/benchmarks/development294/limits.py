"""Check the field, header and repeat boundaries without allocating table payloads."""

import io
from contextlib import nullcontext

from astropy.io import fits
from qualify import definitions, require

import rastropy
from rastropy import _native


def block(cards):
    header = "".join(line.ljust(80) for line in [*cards, "END"])
    return header.ljust(2880 * ((len(header) + 2879) // 2880)).encode("ascii")


def empty_file(n, length, repeat):
    base = [
        "XTENSION= 'BINTABLE'",
        "BITPIX  =                    8",
        "NAXIS   =                    2",
        f"NAXIS1  = {n * repeat * 8:20d}",
        "NAXIS2  =                    0",
        "PCOUNT  =                    0",
        "GCOUNT  =                    1",
        f"TFIELDS = {n:20d}",
    ]
    for i in range(n, 0, -1):
        base.extend([f"{'TFORM' + str(i):8s}= '{repeat}D'", f"{'TTYPE' + str(i):8s}= 'col_{i}'"])
    base.extend(["COMMENT arbitrary padding"] * (length - len(base)))
    require(len(base) == length, "wrong header length")
    return block(
        [
            "SIMPLE  =                    T",
            "BITPIX  =                    8",
            "NAXIS   =                    0",
            "EXTEND  =                    T",
        ]
    ) + block(base)


def observe(raw, n, length, scope):
    with scope, fits.open(io.BytesIO(raw)) as hdul:
        tab = hdul[1]
        require(len(tab.header) == length, "card count")
        require(len(tab.columns) == n, "field count")
        require(tab.columns.names == [f"col_{i}" for i in range(1, n + 1)], "field order")
        return definitions(tab, True)


def main():
    for n, length, repeat, expected in [
        (1, 10, 1, True),
        (998, 2004, 2, True),
        (999, 2006, 2, True),
        (2, 16383, 1, True),
        (2, 16384, 1, True),
        (2, 16385, 1, False),
        (1, 10, 99_999_999, True),
        (1, 10, 100_000_000, False),
    ]:
        raw = empty_file(n, length, repeat)
        baseline = observe(raw, n, length, nullcontext())
        with rastropy.capture_dispatch() as calls:
            current = observe(raw, n, length, rastropy.accelerate_fits_columns())
        require(baseline == current, "header and delayed columns")
        require(calls["fits.columns", "rust", "binary header"] == int(expected), "dispatch")
        print(n, length, repeat, "native" if expected else "delegated", baseline)
    for excluded in (0, 1000):
        require(_native.fits_column_cards(b" " * 160, excluded) is None, "field guard")


if __name__ == "__main__":
    main()
