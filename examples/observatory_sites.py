"""Export the observatory positions in an Astropy site registry as ECSV."""

import argparse
import json
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.coordinates.sites import SiteRegistry
from astropy.table import Table


def positions(source, destination, *, build=SiteRegistry.from_json):
    """Read one row per registry entry in the original JSON order."""
    records = json.loads(Path(source).read_bytes())
    registry = build(records)
    locations = [registry[code] for code in records]
    names = [site.info.name for site in locations]
    if names != [record["name"] for record in records.values()]:
        raise ValueError("a site alias changed a primary name")
    # The public site API returns independent EarthLocation objects.
    table = Table({"code": list(records), "name": names}, meta=dict(frame="ECEF", datum="WGS84"))
    for key in "xyz":
        table[key] = np.array([getattr(loc, key).to_value(u.m) for loc in locations]) << u.m
    table.write(destination, format="ascii.ecsv")
    return table


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path, help="Astropy coordinates/sites.json")
    p.add_argument("output", type=Path, help="new ECSV file")
    args = p.parse_args()
    result = positions(args.source, args.output)
    print(f"{len(result):,} observatories in registry order")


if __name__ == "__main__":
    main()
