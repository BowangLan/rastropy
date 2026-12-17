"""Check the production scanner on decimal stress and original FITS card streams."""

import argparse
import random
import struct
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS
from study import SEED, inputs

from docs.benchmarks.development275.schedule import ROOT, require, sha
from rastropy import _native


def decimal():
    rng = random.Random(SEED)
    spellings = [
        "-0",
        "+0",
        "-0.0",
        "-0E0",
        "-.0E+02",
        "9007199254740992",
        "-9007199254740992",
        "1.7976931348623157E+308",
        "-5E-324",
        "-1E-999",
        "1.00000000000000011102230246251565404236316680908203125",
    ]
    while len(spellings) < 16384:
        x = struct.unpack("<d", rng.randbytes(8))[0]
        if np.isfinite(x):
            spellings.append(format(x, ".36E"))
    head = fits.Header(
        {
            "CTYPE1": "RA---TAN-SIP",
            "CTYPE2": "DEC--TAN-SIP",
            "CRPIX1": 1,
            "CRPIX2": 2,
            "A_ORDER": 9,
            "B_ORDER": 9,
        }
    ).tostring(padding=False, endcard=False)
    coords = [(i, j) for i in range(10) for j in range(10 - i)]
    for offset in range(0, len(spellings), len(coords)):
        batch = spellings[offset : offset + len(coords)]
        s = (
            head
            + "".join(
                (f"A_{i}_{j}   = " + x).ljust(80) for (i, j), x in zip(coords, batch, strict=False)
            )
            + "END"
        )
        h = fits.Header.fromstring(s)
        expected = np.zeros((10, 10))
        for i, j in coords[: len(batch)]:
            expected[i, j] = h[f"A_{i}_{j}"]
        native = _native.wcs_header(s.encode())
        require(
            native is not None and native[-1][0].tobytes() == expected.tobytes(),
            f"decimal {offset}",
        )
    print("SIP decimal values checked", len(spellings))


def streams(task, directory):
    count = 0
    for file, expected in inputs(task).items():
        path = directory / file
        require(sha(path) == expected, "input changed")
        for ext in {"tess": [1, 2], "tiles": [0], "kepler": [2]}[task]:
            header = fits.getheader(path, ext)
            for s in (
                header.tostring(),
                header.tostring().rstrip(),
                header.tostring(padding=False),
            ):
                original = fits.Header.fromstring(s)
                WCS._remove_sip_kw(original)
                model = fits.Header.fromstring(s)
                sip = WCS(naxis=2)._read_sip_kw(model, wcskey=" ")
                WCS._remove_sip_kw(model)
                parsed = _native.wcs_header(s.encode())
                require(parsed is not None, str(path))
                probe, final, shape, center, arrays = parsed
                require(probe == original.tostring().rstrip().encode(), "probe")
                require(final == model.tostring().replace("END".ljust(80), "").encode(), "final")
                require(list(shape) == [model["NAXIS1"], model["NAXIS2"]], "shape")
                require(list(center) == [model["CRPIX1"], model["CRPIX2"]], "center")
                for name, actual in zip(("a", "b", "ap", "bp"), arrays, strict=True):
                    x = getattr(sip, name, None)
                    if x is None:
                        require(actual is None, "spurious SIP")
                    else:
                        require(
                            actual.dtype == x.dtype
                            and actual.shape == x.shape
                            and actual.tobytes() == x.tobytes(),
                            "SIP",
                        )
                count += 1
    print(task, "serialized forms checked", count)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--tess", type=Path)
    p.add_argument("--tiles", type=Path)
    p.add_argument("--kepler", action="store_true")
    opts = p.parse_args()
    decimal()
    if opts.tess:
        streams("tess", opts.tess)
    if opts.tiles:
        streams("tiles", opts.tiles)
    if opts.kepler:
        streams("kepler", ROOT / "docs/benchmarks/development209/raw")
