"""Probe the exact accepted keyword spellings with different FITS value types."""

import re
import warnings

from astropy.io import fits
from astropy.wcs import WCS

from docs.benchmarks.development275.schedule import ROOT, require
from rastropy import _native


def names():
    code = (ROOT / "rust/src/wcs_header.rs").read_text()
    fields = code.split("fn standard_field(")[1].split("fn plan(")[0]
    literals = set(re.findall(r'"([A-Z0-9_-]+)"', fields.split("_ => match key.as_bytes()")[0]))
    require(len(literals) > 130, "could not inspect keyword list")
    return sorted(literals)


def check():
    h = fits.Header({"CTYPE1": "RA---TAN", "CTYPE2": "DEC--TAN", "CRPIX1": 1, "CRPIX2": 1})
    accepted = declined = 0
    for name in names():
        for value in ("deg", "", "RAW", 1.25, -1, 0, 1, 2, 1e100, -1000, 91, 180, 361, True):
            h[name] = value
            s = h.tostring()
            del h[name]
            if _native.wcs_header(s.encode()) is None:
                declined += 1
                continue
            accepted += 1
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                WCS(s, fix=False, _do_set=False)
                require(not caught, (name, value, [str(w.message) for w in caught]))
    print(len(names()), "names checked", accepted, "accepted", declined, "delegated")


if __name__ == "__main__":
    check()
