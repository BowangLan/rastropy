"""Quality checks for HESS DL3 DR1, H.E.S.S. collaboration, 2018.

Use the data only for software development under its published terms.
"""

import argparse
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.table import Table


def audit_one(path):
    """Count usable events and check the three response grids in a run."""
    with fits.open(path, memmap=False) as hdus:
        events = hdus["EVENTS"]
        times = events.data["TIME"]
        energy = events.data["ENERGY"]
        good = hdus["GTI"].data
        live = np.zeros(len(times), dtype=bool)
        for start, stop in zip(good["START"], good["STOP"], strict=True):
            live |= (times >= start) & (times < stop)
        valid = live & np.isfinite(energy) & (energy > 0)
        valid &= np.isfinite(events.data["RA"]) & np.isfinite(events.data["DEC"])
        report = {
            "obs_id": events.header["OBS_ID"],
            "events": len(times),
            "valid": int(valid.sum()),
            "energy_unit": events.columns["ENERGY"].unit,
            "gti_seconds": float(np.sum(good["STOP"] - good["START"])),
        }
        for extension, field in (("AEFF", "EFFAREA"), ("EDISP", "MATRIX"), ("PSF", "RPSF")):
            table = hdus[extension]
            values = table.data[field]
            prefix = extension.lower()
            report[prefix + "_shape"] = "x".join(map(str, values.shape))
            report[prefix + "_unit"] = table.columns[field].unit or ""
            report[prefix + "_cells"] = values.size
            report[prefix + "_nonfinite"] = int(values.size - np.count_nonzero(np.isfinite(values)))
    return report


def audit(paths, output):
    rows = [audit_one(path) for path in paths]
    Table(rows=rows).write(output, format="ascii.ecsv")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Directory of HESS DL3 DR1 observation files")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    inputs = sorted(args.folder.glob("hess_dl3_dr1_obs_id_*.fits.gz"))
    if not inputs:
        parser.error("No H.E.S.S. observations found")
    audit(inputs, args.output)
