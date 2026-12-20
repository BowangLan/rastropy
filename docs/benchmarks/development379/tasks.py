"""Whole input sequences and raw FITS reference fields for the Quantity comparison."""

import json
from pathlib import Path
from typing import NamedTuple

import numpy as np
from astropy import units as u
from astropy.io import fits

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development377.tasks import CATALOGS, check_file

HERE = Path(__file__).resolve().parent
SITES = HERE / "sites.json"
DR12 = CATALOGS["medium"]
SMALL = 4096
LARGE = 65536
ALL = 546856


class Case(NamedTuple):
    title: str
    function: str
    size: int
    blocks: int
    group: str = "dr12"


CASES = {
    "scalar": Case("Python floats · right ascension", "scalar_degrees", SMALL, 8),
    "degrees": Case("Text unit · degrees", "named_degrees", SMALL, 8),
    "angles": Case("NumPy float64 · right ascension", "scalar_degrees", LARGE, 6),
    "epochs": Case("NumPy int32 · observing days", "days", LARGE, 6),
    "redshifts": Case("NumPy float32 · redshifts", "dimensionless", SMALL, 8),
    "tiny": Case("Public literals · one pass", "literals", 38, 12, "sites"),
    "public": Case("Public literals · 108 passes", "literals", 4104, 8, "sites"),
    "catalog": Case("FITS file to separate measurements", "read_points", ALL, 4),
    "collect": Case("Collect existing measurements", "collect_degrees", SMALL, 8),
    "packed": Case("Make measurements and collect", "make_series", SMALL, 8),
    "array": Case("Five magnitudes per object", "magnitudes", SMALL, 8),
    "flags": Case("Python booleans · quality flags", "dimensionless", SMALL, 8),
    "column": Case("One array for a whole RA column", "vector_degrees", ALL, 12),
}
TASKS = tuple(CASES)
BIG = ("collect", "packed", "column")
LITERALS = ("tiny", "public")
UNITS = {"epochs": u.d, "flags": u.one, "redshifts": u.one, "array": u.mag}
FIELDS = {
    "epochs": ("MJD", 42, "i4", 1),
    "redshifts": ("Z_PIPE", 58, "f4", 1),
    "flags": ("ZWARNING", 66, "i4", 1),
    "array": ("PSFMAG", 152, "f4", 5),
}
RA = ("RA", 18, "f8", 1)


def identity(folder, group):
    if group == "sites":
        return {SITES.name: {"bytes": SITES.stat().st_size, "sha256": sha(SITES)}}
    require(group == "dr12", "data group")
    return {DR12.filename: check_file(folder / DR12.filename, DR12)}


def literals():
    """All simple numeric literals except the one with a runtime-dependent unit."""
    groups = json.loads(SITES.read_bytes())
    result = []
    attrs = {"u.pc": u.pc, "u.microhertz": u.microhertz, "u.arcmin": u.arcmin, "implicit": None}
    for source in ("notebooks", "packages"):
        for row in groups[source]:
            form, _, value, name = row[4:]
            if type(value) not in (float, int) or name == "dynamic":
                continue
            unit = name[5:] if name.startswith("text:") else attrs[name]
            result.append((form, value, unit))
    require(len(result) == 38, "public literals")
    return result


def prepare(folder, tier):
    n = CASES[tier].size
    if tier in LITERALS:
        return (literals() * (n // 38),)
    path = folder / DR12.filename
    if tier == "catalog":
        return (path,)
    table = fits.getdata(path, 1, memmap=True)
    key, _, dtype, _ = FIELDS.get(tier, RA)
    require(len(table) == ALL, "SDSS rows")
    array = np.array(table[key][:n], dtype=dtype, copy=True, order="C")
    if tier in ("epochs", "angles", "redshifts", "array", "column"):
        return (array,)
    if tier == "flags":
        return ((array == 0).tolist(),)
    values = array.tolist()
    if tier == "collect":
        return ([u.Quantity(v, u.deg) for v in values],)
    return (values,)


def field(folder, tier):
    """Read the fixed offsets independently of Astropy, including the five bands."""
    _, start, dtype, width = FIELDS.get(tier, RA)
    rows = CASES[tier].size
    raw = np.memmap(folder / DR12.filename, mode="r", dtype="u1")
    values = np.ndarray(
        (rows, width),
        dtype=">" + dtype,
        buffer=raw,
        offset=17280 + start,
        strides=(212, np.dtype(dtype).itemsize),
    )
    native = values.astype(dtype, order="C")
    if width == 1:
        native = native[:, 0]
    return native == 0 if tier == "flags" else native
