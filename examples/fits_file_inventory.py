"""Inspect FITS extensions without loading any data columns or image arrays."""

import argparse
from pathlib import Path

from astropy.io import fits


def display(paths):
    """Use the default output stream, just like an interactive notebook."""
    for path in paths:
        fits.info(path)


def summaries(paths):
    """Return a separate list of HDU tuples for every path in input order."""
    return [fits.info(path, output=False) for path in paths]


def save_report(paths, output):
    """Write the same human-readable summaries into a new UTF-8 file."""
    with Path(output).open("x", encoding="utf-8", newline="\n") as stream:
        for path in paths:
            fits.info(path, output=stream)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+")
    parser.add_argument("--output", type=Path, help="write a new text report instead of stdout")
    args = parser.parse_args()
    if args.output is None:
        display(args.files)
    else:
        save_report(args.files, args.output)
