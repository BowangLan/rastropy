"""Read the primary and first extension of every installed Astropy .fits data file."""

from pathlib import Path

import astropy
from astropy.io import fits
from astropy.utils import data

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development370.observations import capture, snapshot

ORIGINAL = fits.getheader


def read(fn, path, ext):
    h = fn(path, ext)
    start = snapshot(h)
    result = capture(lambda: h.tostring())
    return start, result, snapshot(h)


def check():
    data.conf.allow_internet = False
    files = sorted(Path(astropy.__file__).resolve().parent.rglob("*.fits"))
    require(files, "no installed examples")
    errors = warnings = 0
    with rt.capture_dispatch() as routes, rt.accelerate_fits_getheader():
        require(fits.getheader is not ORIGINAL, "activation")
        for path in files:
            for ext in (0, 1):
                stock = capture(lambda: read(ORIGINAL, path, ext))
                actual = capture(lambda: read(fits.getheader, path, ext))
                require(stock == actual, (path.name, ext, stock[1], actual[1]))
                errors += int(stock[0][0] == "error")
                warnings += len(stock[1])
    print(len(files), "files,", errors, "exceptions,", warnings, "warnings", dict(routes))
    require(
        sum(routes.values()) == 2 * len(files) and any(k[1] == "rust" for k in routes), "routes"
    )
    require(fits.getheader is ORIGINAL, "restoration")


if __name__ == "__main__":
    check()
