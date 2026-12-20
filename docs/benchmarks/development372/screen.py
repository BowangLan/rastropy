"""Change one header byte at a time and compare admitted rows to public Astropy."""

from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from astropy.io import fits

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development370.observations import capture
from docs.benchmarks.development370.screen import BLOCK, IMAGE, PRIMARY, TABLE, VALUES, pad
from rastropy import _native

ORIGINAL = fits.info
NAMED = pad(
    "SIMPLE  =                    T",
    "BITPIX  =                    8",
    "NAXIS   =                    0",
    "EXTEND  =                    T",
    "EXTNAME = 'PRIMARY '",
    "EXTVER  =                    1",
    "PARALLAX=                      / optional value",
    "CHECKSUM= '1234567890abcdef'",
)
DQ = pad(
    "XTENSION= 'IMAGE   '",
    "BITPIX  =                   32",
    "NAXIS   =                    2",
    "NAXIS1  =                    2",
    "NAXIS2  =                    3",
    "PCOUNT  =                    0",
    "GCOUNT  =                    1",
    "EXTNAME = 'DQ      '",
    "BZERO   =           2147483648",
    "BSCALE  =                    1",
)


def admits(raw):
    offset = 0
    while offset < len(raw):
        n = len(raw) - offset
        plan = _native.fits_info_hdu(raw[offset:], n, offset == 0)
        if plan is None:
            return False
        size = plan[0]
        require(BLOCK <= size <= n and size % BLOCK == 0, "progress")
        offset += size
    return offset == len(raw)


def check(path):
    counts = Counter()
    for label, body, n, ext in (
        ("primary", PRIMARY, 9, 0),
        ("kepler", NAMED, 9, 0),
        ("table", PRIMARY + TABLE, 13, 1),
        ("image", PRIMARY + IMAGE + bytes(BLOCK), 12, 1),
        ("dq", PRIMARY + TABLE + DQ + bytes(BLOCK), 11, 2),
    ):
        raw = bytearray(body)
        for pos in [*range(80 * n), 80 * n, BLOCK - 1]:
            offset = pos + ext * BLOCK
            for value in VALUES:
                raw[offset] = value
                data = bytes(raw)
                if not admits(data):
                    counts["declined"] += 1
                    continue
                path.write_bytes(data)
                expected = capture(lambda: ORIGINAL(path, output=False))
                actual = capture(lambda: fits.info(path, output=False))
                require(actual == expected, (label, pos, value, expected, actual))
                counts[label] += 1
            raw[offset] = body[offset]
        print(label, dict(counts), flush=True)
    return counts


if __name__ == "__main__":
    with TemporaryDirectory() as d, rt.capture_dispatch() as log, rt.accelerate_fits_info():
        counts = check(Path(d) / "observation.fits")
    total = sum(counts.values())
    require(log == {("fits.info", "rust", "HDU summaries"): total - counts["declined"]}, "route")
    print(total, "positions and byte choices", dict(counts), dict(log))
