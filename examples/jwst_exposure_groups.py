"""Select JWST NIRSpec fixed-slit exposures by primary-header metadata.

Example inspired by the STScI NIRSpec fixed-slit tutorial. Supply local rate
files from one observation. The functions preserve input order. They do not
run the JWST reduction pipeline or create association files.
"""

from astropy.io import fits

SETTING = ("DETECTOR", "FILTER", "GRATING", "FXD_SLIT")
DEFAULT = ("NRS2", "F170LP", "G235M", "S200A1")


def _reader(read_once):
    if not read_once:
        return fits.getval
    # For the alternative Astropy implementation, retain each parsed Header
    # for this operation only. Callers must keep their inputs unchanged.
    headers = {}

    def lookup(path, key):
        if path not in headers:
            headers[path] = fits.getheader(path, do_not_scale_image_data=True)
        return headers[path][key]

    return lookup


def _select(paths, configuration, lookup):
    regular, imprint = [], []
    for path in paths:
        if lookup(path, "EXP_TYPE") != "NRS_FIXEDSLIT":
            continue
        actual = tuple(lookup(path, key) for key in SETTING)
        if actual != configuration:
            continue
        try:
            marked = lookup(path, "IS_IMPRT")
        except KeyError:
            marked = False
        (imprint if marked else regular).append(path)
    return regular, imprint


def select(paths, configuration=DEFAULT, *, read_once=False):
    """Return science and imprint paths for one complete instrument setting."""
    return _select(paths, configuration, _reader(read_once))


def groups(paths, *, read_once=False):
    """For each science file, return nod position and both exposure lists."""
    lookup = _reader(read_once)
    paths = tuple(paths)
    result = []
    for source in paths:
        program = lookup(source, "PROGRAM")
        if lookup(source, "EXP_TYPE") != "NRS_FIXEDSLIT":
            continue
        configuration = tuple(lookup(source, key) for key in SETTING)
        pattern = lookup(source, "PATTTYPE")
        position = (lookup(source, "PATT_NUM") - 1) // lookup(source, "SUBPXPTS")
        ordinary, imprints = _select(paths, configuration, lookup)
        result.append((source, program, configuration, pattern, position, ordinary, imprints))
    return result
