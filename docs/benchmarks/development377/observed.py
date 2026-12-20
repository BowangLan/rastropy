"""Record Astropy-only state that the raw FITS reference cannot decide."""

import argparse
import gc
import sys
import warnings
from pathlib import Path
from tempfile import TemporaryDirectory

from astropy.utils import data

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.development377.oracle import truth
from docs.benchmarks.development377.outcome import projection
from docs.benchmarks.development377.tasks import CATALOGS
from examples.catalog_counts import read_table, write_map


def observed(folder, tier):
    case = CATALOGS[tier]
    src = folder / case.filename
    with TemporaryDirectory() as td, warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        table = read_table(src, case.hdu)
        dest = Path(td) / "sky.fits"
        total = write_map(table, dest, case.ra, case.dec)
        return projection(table, total, dest, tier, truth(tier), notes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", type=Path)
    parser.add_argument("--cases", choices=CATALOGS, nargs="+", default=list(CATALOGS))
    args = parser.parse_args()
    data.conf.allow_internet = False
    for tier in args.cases:
        record = observed(args.inputs, tier)
        require("rastropy" not in sys.modules, "Astropy-only reference")
        print(canonical({tier: record}).decode(), flush=True)
        gc.collect()
