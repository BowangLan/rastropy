"""Exercise one-byte changes in primary, selected and skipped image metadata."""

from collections import Counter
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from astropy.io import fits

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development370.observations import capture
from docs.benchmarks.development370.screen import BLOCK, IMAGE, PRIMARY, TABLE, VALUES, pad
from docs.benchmarks.development372.screen import DQ
from docs.benchmarks.development373.installed import observe
from rastropy import _fits_getdata as impl

ORIGINAL = fits.getdata
BODY = bytes(range(256)) * 11 + bytes(range(64))
SENSOR = pad(
    "SIMPLE  =                    T",
    "BITPIX  =                   16",
    "NAXIS   =                    2",
    "NAXIS1  =                   24",
    "NAXIS2  =                   60",
    "EXTEND  =                    T",
    "EXTNAME = 'PRIMARY '",
    "EXTVER  =                    1",
    "INSTRUME= 'CCD1    '",
    "COMMENT field",
)


STANDALONE = pad(
    "SIMPLE  =                    T",
    "BITPIX  =                   16",
    "NAXIS   =                    2",
    "NAXIS1  =                   24",
    "NAXIS2  =                   60",
    "CHECKSUM= 'e6Wee6Vec6Vcc6Vc'",
    "DATASUM = '32768   '",
)
HUBBLE = pad(
    "XTENSION= 'IMAGE   '",
    "BITPIX  =                  -32",
    "NAXIS   =                    2",
    "NAXIS1  =                    2",
    "NAXIS2  =                    3",
    "PCOUNT  =                    0",
    "GCOUNT  =                    1",
    "EXTNAME = 'SCI     '",
    "DP1     = 'NAXES: 2'",
    "DP1     = 'AXIS.1: 1'",
    "D2IM2   = 'EXTVER: 1'",
)


def check(path):
    require(len(BODY) == BLOCK, "pixel block")
    counts = Counter()
    visits = (
        ("primary", SENSOR + BODY, 11, 0, None),
        ("empty", PRIMARY + IMAGE + BODY, 9, 0, None),
        ("image", PRIMARY + IMAGE + BODY, 12, 1, 1),
        ("table", PRIMARY + TABLE + IMAGE + BODY, 13, 1, 2),
        ("later", PRIMARY + IMAGE + BODY + DQ + BODY, 11, 3, None),
        ("standalone", STANDALONE + BODY, 8, 0, None),
        ("hubble", PRIMARY + HUBBLE + BODY, 12, 1, 1),
    )
    for label, blob, rows, block, ext in visits:
        args = (ext,) if ext is not None else ()
        kw = dict(header=True)
        data = bytearray(blob)
        for j in [*range(80 * rows), 80 * rows, BLOCK - 1]:
            i = j + block * BLOCK
            for value in VALUES:
                data[i] = value
                plan = impl._locate(BytesIO(data), len(data), ext, True)
                if plan is None or impl._CARDS(plan[-1]) is None:
                    counts["declined"] += 1
                    continue
                path.write_bytes(data)
                wanted = capture(lambda: observe(ORIGINAL, path, args, kw))
                got = capture(lambda: observe(fits.getdata, path, args, kw))
                require(wanted == got, (label, j, value, str(wanted)[:180], str(got)[:180]))
                require(wanted[0][0] == "ok", "fast return")
                counts[label] += 1
            data[i] = blob[i]
        print(label, dict(counts), flush=True)
    return counts


if __name__ == "__main__":
    with TemporaryDirectory() as temp, rt.capture_dispatch() as log, rt.accelerate_fits_getdata():
        counters = check(Path(temp) / "frame.fits")
    n = sum(counters.values())
    require(
        log == {("fits.getdata", "rust", "image and header"): n - counters["declined"]}, "routes"
    )
    print(n, "position and byte pairs", dict(counters), dict(log))
