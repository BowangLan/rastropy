"""Check all pinned header states, public edits and example outputs before timing."""

import json
import sys
import warnings
from contextlib import nullcontext
from pathlib import Path

from astropy.io import fits

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.development370.inputs import HERE, files, identity, names
from docs.benchmarks.development370.observations import disjoint, transition
from docs.benchmarks.development370.outcome import action, projection


def check(directory):
    ref = json.loads((HERE / "reference.json").read_bytes())
    require(identity(directory, full=False) == ref["inputs"], "file identity")
    pairs = {}
    before = fits.getheader
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        for name in files():
            path = directory / name
            for ext in (0, 1):
                pairs[name, ext] = transition(fits.getheader(path, ext))
        require(not notes, "original warnings")
        for key, scope in (
            ("prior", rt.accelerate_fits),
            ("current", rt.accelerate_fits_getheader),
            ("once", nullcontext),
        ):
            with scope(), rt.capture_dispatch() as log:
                for name in files():
                    path = directory / name
                    if key == "once":
                        with fits.open(path) as hdus:
                            pair = hdus[0].header, hdus[1].header
                    else:
                        pair = fits.getheader(path), fits.getheader(path, 1)
                    for ext, h in enumerate(pair):
                        other = fits.getheader(path, ext=ext)
                        disjoint(h, other)
                        require(transition(h) == pairs[name, ext], (key, name, ext, "change"))
                        require(transition(other) == pairs[name, ext], (key, name, ext, "other"))
                require(not notes, (key, "header warnings"))
            require(fits.getheader is before, "restoration")
            if key == "current":
                require(
                    log
                    == {
                        ("fits.getheader", "rust", "primary"): 58,
                        ("fits.getheader", "rust", "image"): 30,
                        ("fits.getheader", "rust", "binary table"): 28,
                    },
                    "scoped headers",
                )
            print(key, dict(log), flush=True)
        for task, answer in ref["answer"].items():
            paths = tuple(str(directory / n) for n in names(task))
            for key, scope in (
                ("stock", nullcontext),
                ("once", nullcontext),
                ("prior", rt.accelerate_fits),
                ("current", rt.accelerate_fits_getheader),
            ):
                with rt.capture_dispatch() as log, scope():
                    result = action(task, paths, key == "once")
                observed = projection(task, result)
                require(canonical(observed) == canonical(answer), (task, key, "result"))
                require(not notes, (task, key, "warnings"))
                require(fits.getheader is before, "restoration")
                print(task, key, dict(log), flush=True)
    require(identity(directory, full=False) == ref["inputs"], "input drift")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
