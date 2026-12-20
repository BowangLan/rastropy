"""Untimed file-level differential gate. Run with the installed release wheel."""

import sys
import warnings
from pathlib import Path

from astropy.io import fits

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.development369.inputs import files, identity, oracle
from examples.jwst_exposure_groups import groups, select


def observe(fn, path, key):
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        try:
            value = fn(path, key)
        except KeyError as e:
            outcome = type(e), e.args, str(e)
        else:
            outcome = type(value), value.hex() if type(value) is float else value
        return outcome, [(e.category, str(e.message)) for e in notes]


def check(directory):
    truth = oracle(directory)
    original = fits.getval
    paths = [directory / name for name in files()]
    reference = {}
    for path in paths:
        h = fits.getheader(path, do_not_scale_image_data=True)
        names = [key for key in h if key]
        require(len(names) == len(set(names)) == 183, "header")
        for key in names + ["IS_IMPRT"]:
            reference[path, key] = observe(original, path, key)
            value, notes = reference[path, key]
            require(
                not notes and ((value[0] is KeyError) == (key == "IS_IMPRT")), "reference value"
            )
    for fixed in (False, True):
        with rt.accelerate_fits_getval(assume_immutable=fixed), rt.capture_dispatch() as log:
            for (path, key), expected in reference.items():
                require(observe(fits.getval, path, key) == expected, (path.name, key))
            require(
                log
                == {
                    ("fits.getval", "rust", "text"): 1350,
                    ("fits.getval", "rust", "card"): 1395,
                    ("fits.getval", "rust", "missing"): 15,
                },
                "warm field routes",
            )
        require(fits.getval is original, "restoration")
        print("fixed" if fixed else "ordinary", dict(log))
    # Read the files once per operation with the original library as a separate
    # algorithm control. Repeated paths refer to these same staged inputs.
    for action in (select, groups):
        result = action([str(p) for p in paths], read_once=True)

        def names(value):
            if isinstance(value, (list, tuple)):
                return [names(v) for v in value]
            if isinstance(value, str) and value.endswith(".fits"):
                return Path(value).name
            return value

        require(canonical(names(result)) == canonical(truth[action.__name__]), "read once")
    require(identity(directory) == truth["inputs"], "input drift")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
