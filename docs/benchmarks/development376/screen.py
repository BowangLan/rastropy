"""Mutate both scale fields, check lazy header state and measure installed FITS coverage."""

import sys
from collections import Counter
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import astropy
from astropy.io import fits
from astropy.utils import data

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development370.observations import capture
from docs.benchmarks.development370.screen import BLOCK, PRIMARY, VALUES, pad
from docs.benchmarks.development373.installed import observe
from docs.benchmarks.development373.screen import BODY
from rastropy import _fits_getdata as impl

ORIGINAL = fits.getdata


def image(bits, scale, offset, primary):
    where = "SIMPLE  =                    T" if primary else "XTENSION= 'IMAGE   '"
    extra = [] if primary else ["PCOUNT  =                    0", "GCOUNT  =                    1"]
    return pad(
        where,
        f"BITPIX  = {bits:>20}",
        "NAXIS   =                    2",
        "NAXIS1  =                   10",
        "NAXIS2  =                   20",
        *extra,
        f"BSCALE  = {scale:>20} / integer scale",
        f"BZERO   = {offset:>20} / unsigned zero",
        "FILTER  = 'i'      ' / bandpass" if primary else "EXTNAME = 'DQ      '",
    )


def compare(path, args, kw, key):
    def call(fn):
        return capture(lambda: observe(fn, path, args, kw))

    stock = call(ORIGINAL)
    direct = call(fits.getdata)
    require(stock == direct, (key, str(stock)[:120], str(direct)[:120]))
    return stock


def damaged(path):
    counts = Counter()
    layouts = [
        (16, "1.0000000000000000", "32768.000000000000", True),
        (16, "1.0000000E+00", "32768.", True),
        (32, "1", "2147483648", False),
        (64, "1", "9223372036854775808", False),
    ]
    for bit, scale, zero, primary in layouts:
        h = image(bit, scale, zero, primary)
        head = b"" if primary else PRIMARY
        ext = int(not primary)
        buf = bytearray(head + h + BODY)
        start = len(head)
        end = start + h.index(b"END     ")
        first = start + h.index(b"BSCALE  ")
        # Probe each form's structural and scale cards, including END and padding.
        indices = [*range(first, end + 8), start + BLOCK - 1]
        if bit != 16 or scale.endswith("00") and "E" in scale:
            indices.extend(range(start, first))
        with rt.capture_dispatch() as hits:
            for i in indices:
                old = buf[i]
                for c in VALUES:
                    if c == old:
                        continue
                    buf[i] = c
                    plan = impl._locate(BytesIO(buf), len(buf), ext, True, unsigned=True)
                    if plan is None or impl._CARDS(plan[-1]) is None:
                        counts["declined"] += 1
                        continue
                    path.write_bytes(buf)
                    result = compare(
                        path, (ext,), dict(header=True, memmap=False), (bit, scale, i, c)
                    )
                    require(result[0][0] == "ok", "fast result")
                    counts["visited"] += 1
                buf[i] = old
        require(hits and all(k[1] == "rust" for k in hits), "admitted paths")
        counts["private"] += hits["fits.getdata", "rust", "unsigned private read"]
        counts["ordinary"] += hits["fits.getdata", "rust", "image and header"]
        print(bit, scale, dict(counts), flush=True)
    require(counts["visited"] == counts["private"] + counts["ordinary"], "route totals")


def installed():
    files = sorted(Path(astropy.__file__).resolve().parent.rglob("*.fits"))
    counts = Counter()
    with rt.capture_dispatch() as hits:
        for path in files:
            for args, kw in (
                ((), {}),
                ((), dict(header=True, memmap=False)),
                ((0,), dict(header=True)),
                ((1,), dict(header=True)),
                ((1,), dict(memmap=True)),
                ((), dict(ext=2, header=True)),
                ((), dict(header=True, memmap=True)),
                ((), dict(ext=3, memmap=False)),
            ):
                result, warnings = compare(path, args, kw, (path.name, args, kw))
                counts[result[0]] += 1
                counts["warnings"] += len(warnings)
    require(files and sum(hits.values()) == 8 * len(files), "all visits")
    require({key[1] for key in hits} == {"astropy", "rust"}, "dispatch branches")
    print(len(files), dict(counts), dict(hits))


if __name__ == "__main__":
    data.conf.allow_internet = False
    with TemporaryDirectory() as d, rt.accelerate_fits_getdata(unsigned=True):
        require(fits.getdata is not ORIGINAL and impl._unsigned_live(), "activation")
        if "--installed" in sys.argv:
            installed()
        else:
            damaged(Path(d) / "image.fits")
    require(fits.getdata is ORIGINAL, "restore")
