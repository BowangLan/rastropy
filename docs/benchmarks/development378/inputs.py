"""Pinned inputs and preparation, outside the measured call sequence."""

import json

import numpy as np
from astropy import units as u
from astropy.io import fits

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development373.inputs import files, names
from docs.benchmarks.development377.tasks import CATALOGS, check_file
from docs.benchmarks.development378.tasks import CASES, HERE, SAMPLE, STARS

LITERALS = HERE.parent / "development299/literals.json"
DR12 = CATALOGS["medium"]


def paths(folder, group):
    if group == "words":
        return [LITERALS]
    if group == "dr12":
        return [folder / DR12.filename]
    return [folder / p for p in names(group)]


def identity(folder, group):
    paths_in = paths(folder, group)
    if group == "dr12":
        return {DR12.filename: check_file(paths_in[0], DR12)}
    expected = files()
    result = {}
    for path in paths_in:
        spec = dict(bytes=path.stat().st_size, sha256=sha(path))
        if group != "words":
            require(spec == {k: expected[path.name][k] for k in spec}, path.name)
        else:
            require(
                spec["sha256"]
                == "f0d00f147013eea4f2493356b9c51470a0b5e0b56bcabba1baf8e3e33186a5d1",
                "literal source",
            )
        result[path.name] = spec
    return result


def prepare(folder, tier):
    case = CASES[tier]
    files_in = paths(folder, case.group)
    if case.group == "words":
        values = [row[3] for row in json.loads(files_in[0].read_text())]
        require(len(values) == 102 and all(type(v) is str for v in values), "unit literal set")
        return (values,)
    if tier == "read":
        return (files_in[0],)
    if tier == "wcs":
        return ([fits.getheader(p, i) for p in files_in for i in (1, 2)],)
    if case.group != "dr12":
        return (files_in,)
    data = fits.getdata(files_in[0], 1, memmap=True)
    require(len(data) == STARS, "catalog rows")
    if tier == "table":
        return (data,)
    if tier == "sky":
        return tuple(np.array(data[k], dtype="f8") * u.deg for k in ("RA", "DEC"))
    values = np.asarray(data["RA"][:SAMPLE], dtype="f8").tolist()
    if tier == "collect":
        return ([u.Quantity(v, u.deg) for v in values],)
    require(tier == "scalar", "case")
    return (values,)
