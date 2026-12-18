"""Select all bands of each target by catalog name, in target-list order."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from astropy.table import Table


def export(path, *, direct=False):
    # Build a local FITS fixture with two measurements per object.
    names = np.array([f"source-{i:05d}" for i in range(10_000)])
    catalog = Table(dict(name=np.repeat(names, 2), band=np.tile(["g", "r"], len(names))))
    with TemporaryDirectory() as tmp:
        source = Path(tmp) / "photometry.fits"
        catalog.write(source)
        visits = Table.read(source)
        visits.add_index("name")
        targets = names[500:200:-1]
        if direct:
            selected = visits.loc[targets]
        else:
            positions = visits.loc_indices[targets]
            selected = visits[positions]
        if list(selected["name"]) != np.repeat(targets, 2).tolist():
            raise ValueError("Unexpected catalog order")
        selected.write(path, format="fits")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--direct", action="store_true", help="Select the table using Table.loc")
    args = cli.parse_args()
    export(args.output, direct=args.direct)
