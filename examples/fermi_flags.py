"""Export a diagnostic FITS table of Fermi LAT SOURCE-class FRONT events.

The output omits the GTI, response and full analysis metadata. Use the
original product and mission tools for scientific exposure calculations.
"""

import argparse
from pathlib import Path

from astropy.io import fits


def select(source):
    """FITS X stores the highest bit first. SOURCE is bit 7, FRONT is bit 0."""
    with fits.open(source, memmap=True) as hdus:
        events = hdus["EVENTS"].data
        classes = events["EVENT_CLASS"]
        types = events["EVENT_TYPE"]
        keep = classes[:, 24] & types[:, 31]
        return {
            name: events[name][keep]
            for name in ("RUN_ID", "EVENT_ID", "TIME", "ENERGY", "EVENT_CLASS", "EVENT_TYPE")
        }


def write(selected, output):
    column = fits.Column
    fields = [
        column(name="RUN_ID", format="J", array=selected["RUN_ID"]),
        column(name="EVENT_ID", format="J", array=selected["EVENT_ID"]),
        column(name="TIME", format="D", unit="s", array=selected["TIME"]),
        column(name="ENERGY", format="E", unit="MeV", array=selected["ENERGY"]),
        column(name="EVENT_CLASS", format="32X", array=selected["EVENT_CLASS"]),
        column(name="EVENT_TYPE", format="32X", array=selected["EVENT_TYPE"]),
    ]
    fits.BinTableHDU.from_columns(fields, name="EVENTS").writeto(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    results = select(args.source)
    write(results, args.output)
    print(len(results["ENERGY"]), "events")
