"""Probe one-byte header edits against an actual Astropy getheader on a regular file."""

from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from astropy.io import fits

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development370.observations import capture, snapshot
from rastropy import _native

ORIGINAL = fits.getheader
BLOCK = 2880
VALUES = (0, 32, 38, 39, 43, 45, 47, 48, 49, 58, 61, 65, 69, 70, 84, 95, 97, 127, 255)


def pad(*cards):
    return "".join(k.ljust(80) for k in (*cards, "END")).ljust(BLOCK).encode("ascii")


PRIMARY = pad(
    "SIMPLE  =                    T",
    "BITPIX  =                   16",
    "NAXIS   =                    0",
    "EXTEND  =                    T",
    "GROUPS  =                    F",
    "EXP_ID  = 'A23' / example",
    "EXP_ID  = 'A56'",
    "HISTORY file",
)
TABLE = pad(
    "XTENSION= 'BINTABLE'",
    "BITPIX  =                    8",
    "NAXIS   =                    2",
    "NAXIS1  =                    4",
    "NAXIS2  =                    0",
    "PCOUNT  =                    0",
    "GCOUNT  =                    1",
    "TFIELDS =                    1",
    "TTYPE1  = 'X       '",
    "TFORM1  = '1J      '",
    "EXTNAME = 'EVENTS  '",
    "EXPTIME =                123.0 / seconds",
)
IMAGE = pad(
    "XTENSION= 'IMAGE   '",
    "BITPIX  =                  -32",
    "NAXIS   =                    2",
    "NAXIS1  =                    2",
    "NAXIS2  =                    3",
    "PCOUNT  =                    0",
    "GCOUNT  =                    1",
    "EXTNAME = 'SCI     '",
    "S_REGION= 'polygon &'",
    "CONTINUE  'with text&'",
    "CONTINUE  '' / footprint",
)


def read(fn, p, ext):
    h = fn(p, ext)
    start = snapshot(h)
    values = [capture(lambda c=c: c.value) for c in h._cards]
    return start, values, snapshot(h)


def check(path):
    counts = Counter()
    for label, body, n, ext in (
        ("primary", PRIMARY, 9, 0),
        ("table", PRIMARY + TABLE, 13, 1),
        ("image", PRIMARY + IMAGE + bytes(BLOCK), 12, 1),
    ):
        raw = bytearray(body)
        for pos in [*range(80 * n), 80 * n, BLOCK - 1]:
            offset = pos + ext * BLOCK
            before = body[offset]
            for value in VALUES:
                raw[offset] = value
                data = bytes(raw)
                plan = _native.fits_local_header(data, len(data), ext)
                if plan is None:
                    counts["declined"] += 1
                    continue
                path.write_bytes(data)
                old = capture(lambda: read(ORIGINAL, path, ext))
                new = capture(lambda: read(fits.getheader, path, ext))
                why = (label, pos, value, old[0][0], new[0][0], old[1], new[1])
                require(old == new, why)
                counts[label] += 1
            raw[offset] = before
    return counts


if __name__ == "__main__":
    with TemporaryDirectory() as root, rt.accelerate_fits_getheader(), rt.capture_dispatch() as log:
        require(fits.getheader is not ORIGINAL, "activation")
        counts = check(Path(root) / "example.fits")
    print(sum(counts.values()), "positions and byte choices", dict(counts), dict(log))
    require(counts == dict(declined=42631, primary=3272, table=2995, image=2896), "admission drift")
    require(sum(log.values()) == sum(counts.values()) - counts["declined"], "dispatch")
    require(all(k[:2] == ("fits.getheader", "rust") for k in log), "fallback")
