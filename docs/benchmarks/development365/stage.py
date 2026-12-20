"""Prepare same-order finite Gaia DR3 subsets outside the measurements."""

import sys
from pathlib import Path

import numpy as np
from astropy.io import fits

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development363.stage import checksum
from docs.benchmarks.development365.gaia import PARTS, verified
from docs.benchmarks.development365.study import SIZES, TASKS
from examples.gaia_motion import COLUMNS, validate


def stage(cache, output, tasks):
    require(set(tasks) <= set(TASKS) and len(set(tasks)) == len(tasks) > 0, "tiers")
    output.mkdir(exist_ok=True, parents=True)
    count = max(SIZES[k] for k in tasks)
    columns = [np.empty(count, dtype="i8" if key == "SOURCE_ID" else "f8") for key in COLUMNS]
    total = 0
    for k in PARTS:
        values, info = verified(cache, k)
        n = min(count - total, info["finite"])
        for col, part in zip(columns, values, strict=True):
            col[total : total + n] = part[:n]
        total += n
        if total == count:
            break
    require(total == count and np.unique(columns[0]).size == count, "count or duplicate IDs")
    for tier in tasks:
        size = SIZES[tier]
        path = output / f"{tier}.fits"
        cols = [
            fits.Column(name=name, format=fmt, unit=unit, array=array[:size])
            for (name, (fmt, unit)), array in zip(COLUMNS.items(), columns, strict=True)
        ]
        hdu = fits.BinTableHDU.from_columns(cols, name="GAIA")
        hdu.header.update(RADESYS="ICRS", TIMESYS="TCB", REFEPOCH=2016.0)
        hdu.writeto(path)
        del hdu, cols
        with fits.open(path, memmap=True) as hdus:
            hdu = hdus["GAIA"]
            require(validate(hdu).jyear == 2016.0, "input epoch")
            for name, col in zip(COLUMNS, columns, strict=True):
                a = hdu.data[name].astype(col.dtype)
                require(np.array_equal(a.view("u8"), col[:size].view("u8")), name)
        del a, hdu
        print(tier, size, checksum(path), flush=True)


if __name__ == "__main__":
    stage(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:] or TASKS)
