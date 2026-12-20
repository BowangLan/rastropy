"""Check emitted text, typed rows and failures on every installed Astropy FITS file."""

import io
from contextlib import redirect_stdout
from pathlib import Path

import astropy
from astropy.io import fits
from astropy.utils import data

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development370.observations import capture

ORIGINAL = fits.info


def typed(result):
    if isinstance(result, (list, tuple)):
        return type(result), tuple(typed(x) for x in result)
    return type(result), result


def read(fn, path, style):
    target = io.StringIO()
    with redirect_stdout(io.StringIO()) as stdout:
        if style == "return":
            state = capture(lambda: typed(fn(path, output=False)))
        elif style == "explicit":
            state = capture(lambda: fn(path, output=target))
        else:
            state = capture(lambda: fn(path))
    return state, target.getvalue(), target.tell(), stdout.getvalue()


def check():
    data.conf.allow_internet = False
    files = sorted(Path(astropy.__file__).resolve().parent.rglob("*.fits"))
    require(files, "missing examples")
    errors = warnings = 0
    with rt.capture_dispatch() as routes, rt.accelerate_fits_info():
        require(fits.info is not ORIGINAL, "activation")
        for path in files:
            for style in ("return", "explicit", "stdout"):
                stock = read(ORIGINAL, path, style)
                scoped = read(fits.info, path, style)
                require(scoped == stock, (path.name, style, stock, scoped))
                errors += int(stock[0][0][0] == "error")
                warnings += len(stock[0][1])
    require(sum(routes.values()) == 3 * len(files) and len(routes) == 2, "coverage")
    require(fits.info is ORIGINAL, "restoration")
    print(len(files), "files,", errors, "exceptions,", warnings, "warnings", dict(routes))


if __name__ == "__main__":
    check()
