"""Deliberately damage one local result at a time. Leave the input catalog untouched."""

import sys
import warnings
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from astropy.table import MaskedColumn

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development377.oracle import truth
from docs.benchmarks.development377.outcome import projection
from docs.benchmarks.development377.study import expected
from docs.benchmarks.development377.tasks import CATALOGS, check_file
from examples.catalog_counts import read_table, write_map


def exercise(folder):
    tier = "fibers"
    case = CATALOGS[tier]
    source = folder / case.filename
    check_file(source, case)
    ref = truth(tier)
    correct = expected(tier)
    changes = (
        "mask",
        "fill",
        "row",
        "metadata",
        "column",
        "name",
        "position",
        "count",
        "header",
        "pixel",
        "truncate",
        "extra",
        "warning",
        "reference",
    )
    for change in ("original", *changes):
        with TemporaryDirectory() as td, warnings.catch_warnings(record=True) as notes:
            warnings.simplefilter("always")
            dest = Path(td) / "sky.fits"
            result = read_table(source, case.hdu)
            total = write_map(result, dest, case.ra, case.dec)
            data = bytearray(dest.read_bytes())
            field = next(c for c in result.itercols() if isinstance(c, MaskedColumn))
            raw = deepcopy(ref)
            if change == "mask":
                field.mask[0] = not field.mask[0]
            elif change == "fill":
                field.fill_value = b"?"
            elif change == "row":
                result[case.ra][0] += 1.0
            elif change == "metadata":
                result.meta["TEST"] = 1
            elif change == "column":
                result[case.ra].description = "different"
            elif change == "name":
                result.rename_column(case.ra, "longitude")
            elif change == "position":
                result = result[::-1]
            elif change == "count":
                total += 1
            elif change in ("header", "pixel"):
                data[20 if change == "header" else -1] ^= 1
                dest.write_bytes(data)
            elif change == "truncate":
                dest.write_bytes(data[:-1])
            elif change == "extra":
                dest.write_bytes(data + b"!")
            elif change == "warning":
                warnings.warn("unexpected", UserWarning)
            elif change == "reference":
                raw["columns"][0]["offset"] += 1
            else:
                require(change == "original", "unknown mutation")
            try:
                info = projection(result, total, dest, tier, raw, notes)
                require(info == correct, "state or file differed")
            except ValueError:
                require(change != "original", "correct result rejected")
            else:
                require(change == "original", f"accepted a change to {change}")
    check_file(source, case)
    return len(changes)


if __name__ == "__main__":
    print(exercise(Path(sys.argv[1])), "changed results rejected")
