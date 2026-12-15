"""Compare one full DR24 catalog with every object in the prior stock FITS run."""

import argparse
import io
import json
import platform
import warnings
from pathlib import Path

import astropy
import numpy as np
import pyarrow
from astropy.table import Table

import rastropy
from benchmarks import masked_visits as study
from benchmarks.quality_catalog import PYTHON_FILES
from docs.benchmarks.development273 import fits_check, verify_fits
from examples import ztf_catalog
from rastropy import _native
from rastropy.table.lightcurve import LightCurves, read_lightcurves


def reference():
    stock = verify_fits.HERE / "stock.json"
    assert study.digest(stock) == verify_fits.STOCK_HASH
    return verify_fits.read(stock, "fits_reference.py")


def partition(curves, result, batches):
    """Read each reference digest in its own byte order and original batch size."""
    rows = []
    ids = np.asarray(result["objectid"])
    assert np.array_equal(ids, np.sort(curves.ids)) and np.all(ids[1:] > ids[:-1])
    i = j = 0
    for b in batches:
        end, stop = i + b["eligible"], j + b["kept"]
        # This subcatalog contains only eligible records. Its pre-cut
        # totals count their slots, unlike the original file totals.
        part = LightCurves(
            curves.ids[i:end],
            curves.counts[i:end],
            curves.values[j:stop],
            b["kept"],
            b["kept"] - b["masked"],
        )
        assert part.values.mask.sum() == b["masked"]
        starts = np.cumsum(part.counts) - part.counts
        assert np.all(np.add.reduceat(~part.values.mask, starts) >= 20)
        stream = io.BytesIO()
        part.to_table(unit="mag").write(stream, format="fits")
        stream.seek(0)
        reread = Table.read(stream, format="fits", memmap=False)
        repeated = fits_check.accelerated(reread)
        digest = study.state(repeated)
        assert digest == b["fits"]
        positions = np.searchsorted(ids, repeated["objectid"])
        fits_check.equal(repeated, result[positions])
        rows.append(dict(start=b["start"], eligible=b["eligible"], fits=digest))
        i, j = end, stop
    assert i == len(result) and j == len(curves.values)
    return rows


def run(path):
    ref = reference()
    assert study.digest(path) == ref["tile"]
    assert _native.build_info()["profile"] == "release"
    versions = [platform.python_version(), astropy.__version__, np.__version__, pyarrow.__version__]
    assert versions == ref["versions"]
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with rastropy.capture_dispatch() as routes:
            curves = read_lightcurves(path, masked=True, minimum=20)
            result = ztf_catalog.catalog(curves)
        assert routes == {
            ("table.read_lightcurves", "rust", "masked"): 7,
            ("table.group_by", "rust", ""): 1,
            **{("table.groups.aggregate", "rust", fn): 1 for fn in study.CALLS},
        }
        before = study.state(result)
        rows = partition(curves, result, ref["batches"])
        assert study.state(result) == before
    assert study.digest(path) == ref["tile"]
    assert curves.raw_visits == sum(row["raw"] for row in ref["batches"])
    return dict(
        script=study.digest(__file__),
        python_sources={
            name: study.digest(Path(rastropy.__file__).parent / name) for name in PYTHON_FILES
        },
        example=study.digest(ztf_catalog.__file__),
        comparator=study.digest(fits_check.__file__),
        stock=verify_fits.STOCK_HASH,
        tile=ref["tile"],
        native=study.digest(_native.__file__),
        versions=versions,
        raw=curves.raw_visits,
        good=curves.good_visits,
        visits=len(curves.values),
        masked=int(curves.values.mask.sum()),
        sources=len(result),
        catalog=before,
        dispatch=[[*k, n] for k, n in sorted(routes.items())],
        batches=rows,
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tile", type=Path)
    print(json.dumps(run(parser.parse_args().tile), indent=2))
