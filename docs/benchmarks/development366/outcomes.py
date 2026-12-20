"""Observations taken after timing, including result storage and model state."""

import hashlib

import numpy as np
from astropy import units as u

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development357.run import INPUTS
from docs.benchmarks.development366.study import METHODS


def file_sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def source_info(folder, case):
    path = folder / case.name
    target = INPUTS[case.source]
    require(path.stat().st_size == target[1] and file_sha(path) == target[2], "raw SDSS file")
    return {"name": path.name, "bytes": target[1], "sha256": target[2], "rows": target[3]}


def name(t):
    return t.__module__ + "." + t.__qualname__


def contents(a):
    return digest(np.ascontiguousarray(a))


def sample(obs):
    return dict(
        count=len(obs.z),
        spectra=digest(canonical([contents(c) for c in obs[:4]])),
        redshifts=contents(obs.z),
    )


def value(a):
    v = a
    layout = []
    while v is not None:
        require(isinstance(v, np.ndarray) and v.flags.c_contiguous, "storage")
        layout.append(
            [
                name(type(v)),
                str(getattr(v, "unit", None)),
                v.dtype.str,
                list(v.shape),
                list(v.strides),
                v.flags.num,
                list(getattr(v, "__dict__", {})),
            ]
        )
        v = v.base
    return {"layout": layout, "bytes": contents(a)}


def results(values, count):
    out = {}
    for k, a, unit in zip(METHODS, values, (u.Gyr, u.Mpc, None), strict=True):
        require(type(a) is (u.Quantity if unit else np.ndarray), "type")
        require(getattr(a, "unit", None) is unit, "unit")
        require(a.shape == (count,) and a.dtype == float and a.flags.writeable, "vector")
        require(np.isfinite(a).all() and np.min(np.asarray(a)) > 0.0, "positive")
        out[k] = value(a)
    return out


def model_state(obj, before):
    return dict(
        before=before,
        after=list(vars(obj)),
        callback=name(obj._inv_efunc_scalar),
        args=[float(x).hex() for x in obj._inv_efunc_scalar_args],
        quantities={k: value(v) for k, v in vars(obj).items() if isinstance(v, u.Quantity)},
    )


def check_file(dest, case, expected, outputs):
    """Reopen and validate the product in addition to comparing its full hash."""
    from astropy.io import fits

    from examples.sdss_cosmic_time import Sample

    with fits.open(dest, memmap=True) as hdus:
        hdus.verify("exception")
        require(len(hdus) == 2 and hdus[0].data is None, "HDU structure")
        tab = hdus[1]
        meta = tab.header
        keys = ("ROW", "PLATE", "MJD", "FIBERID", "Z", "LOOKBACK", "DC", "X")
        require(tab.name == "DISTANCES" and tuple(tab.columns.names) == keys, "columns")
        require(tuple(tab.columns.formats) == tuple("KJJJDDDD"), "formats")
        require([c.unit for c in tab.columns] == [None] * 5 + ["Gyr", "Mpc", None], "units")
        attrs = dict(
            SOURCE=case.name,
            ZFIELD=case.field,
            PAIRED=case.options["paired"],
            ROWBASE=0,
            MODEL="LambdaCDM",
            H0=70.0,
            OM0=0.3,
            ODE0=0.65,
            TCMB0=2.7255,
            NEFF=3.04,
            MNU=0.0,
        )
        require(all(meta[key] == v for key, v in attrs.items()), "provenance")
        cols = [tab.data[k].astype(dtype) for k, dtype in zip(keys, "qiiidddd", strict=True)]
        require(sample(Sample(*cols[:5])) == expected, "spectra")
        for k, v in zip(METHODS, cols[5:], strict=True):
            require(contents(v) == outputs[k]["bytes"], f"serialized {k}")
    return dict(bytes=dest.stat().st_size, sha256=file_sha(dest))
