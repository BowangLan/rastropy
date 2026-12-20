"""Read frozen SDSS records by byte offset and integrate each redshift with SciPy."""

import argparse
import math
import sys
import tempfile
import warnings
from collections import Counter
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.cosmology import LambdaCDM
from scipy.integrate import quad

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.development357.run import INPUTS
from docs.benchmarks.development366.outcomes import (
    check_file,
    contents,
    model_state,
    results,
    sample,
    source_info,
)
from docs.benchmarks.development366.study import METHODS, TASKS, TRIALS
from examples.sdss_cosmic_time import Sample, save

# Data start, record width, projected column names, raw field formats and offsets.
LAYOUTS = {
    "medium": (
        17280,
        212,
        ["Z_VI", "Z_PIPE"],
        [">i4", ">i4", ">i4", ">f8", ">f4"],
        [38, 42, 46, 50, 58],
    ),
    "large": (34560, 2290, ["Z"], [">i4", ">i4", ">i2", ">f8"], [34, 38, 42, 140]),
    "super": (20160, 1723, ["Z_PIPE"], [">i4", ">i4", ">i2", ">f8"], [34, 38, 42, 162]),
}


def raw(path, case):
    start, step, fields, formats, offsets = LAYOUTS[case.source]
    ids = ["PLATE", "MJD", "FIBERID"]
    dtype = np.dtype(dict(names=ids + fields, formats=formats, offsets=offsets, itemsize=step))
    n = INPUTS[case.source][3]
    data = np.memmap(path, mode="r", offset=start, dtype=dtype, shape=(n,))
    rows = np.arange(n, dtype="i8")
    for field in fields:
        z = data[field][rows]
        rows = rows[(0.0 < z) & (z <= 6.0)]
    rows = rows[: case.options["limit"]]
    require(len(rows) == case.rows, "row count")
    columns = [data[name][rows].astype("i4") for name in ids]
    return Sample(rows, *columns, data[case.field][rows].astype("f8"))


def scalar_grid(cosmology, z):
    # Independent callbacks. Use the model's public coefficients and Hubble
    # scales. Do not call its vector methods or its Cython inverse function.
    om, ode, ok, radiation = map(
        float, (cosmology.Om0, cosmology.Ode0, cosmology.Ok0, cosmology.Ogamma0 + cosmology.Onu0)
    )
    require((om, ode, ok, radiation) == cosmology._inv_efunc_scalar_args, "coefficient order")

    def inv(x):
        t = 1.0 + x
        return math.pow(((radiation * t + om) * t + ok) * (t * t) + ode, -0.5)

    def time(x):
        return inv(x) / (1.0 + x)

    def path(x):
        return math.pow(1.0 + x, 2.0) * inv(x)

    def solve(f, x):
        v, e, details = quad(f, 0.0, float(x), full_output=True)
        require(e <= 1.49e-8 * max(1, abs(v)), "unmet tolerance")
        return v, details["neval"]

    totals = {}
    # Preserve multiplicities in the status counts. Independent quadrature
    # need only run once per distinct endpoint and integrand.
    endpoints = np.unique(z)
    idx = np.searchsorted(endpoints, z)
    require(endpoints[idx].tobytes() == z.tobytes(), "endpoint grouping")
    columns = []
    for method, f in zip(METHODS, (time, inv, path), strict=True):
        vals = np.empty(endpoints.size)
        calls = np.empty(endpoints.size, dtype="i8")
        for i, x in enumerate(endpoints):
            vals[i], calls[i] = solve(f, x)
        totals[method] = {str(k): v for k, v in Counter(calls[idx].tolist()).items()}
        require(set(totals[method]) <= {"21", "63"}, "adaptive reference")
        columns.append(vals[idx])
    # Scale after quadrature. The output must be an ordinary Quantity view.
    elapsed = (columns[0] * cosmology.hubble_time.to_value(u.Gyr)) << u.Gyr
    distance = (columns[1] * cosmology.hubble_distance.to_value(u.Mpc)) << u.Mpc
    return (elapsed, distance, columns[2]), totals, len(endpoints), contents(endpoints)


def reference(folder, tier):
    case = TRIALS[tier]
    file = folder / case.name
    inputs = source_info(folder, case)
    obs = raw(file, case)
    m = LambdaCDM(70.0, 0.3, 0.65, Tcmb0=2.7255)
    before = list(vars(m))
    values, counts, num, unique = scalar_grid(m, obs.z)
    source = sample(obs)
    output = results(values, case.rows)
    state = model_state(m, before)
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "reference.fits"
        save(dest, file, case.field, case.options["paired"], m, obs, values)
        fits = check_file(dest, case, source, output)
    return dict(
        file=case.name,
        inputs=inputs,
        options=case.options,
        sample=source,
        distinct=num,
        unique=unique,
        outputs=output,
        state=state,
        neval=counts,
        fits=fits,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("tier", nargs="?", choices=TASKS)
    args = parser.parse_args()
    require("rastropy" not in sys.modules, "original packages only")
    prior = None
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for tier in [args.tier] if args.tier else TASKS:
            entry = reference(args.folder, tier)
            if tier == "visual":
                prior = entry["sample"]["spectra"]
            if prior and tier == "pipeline":
                require(entry["sample"]["spectra"] == prior, "paired spectra")
            print(canonical({tier: entry}).decode(), flush=True)
    require("rastropy" not in sys.modules, "original packages only")
