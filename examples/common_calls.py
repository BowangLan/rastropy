"""Small workloads for the most frequent public Astropy call patterns.

Each function uses the original Astropy API. Supply local observations or
the prepared arguments from docs/benchmarks/development378/inputs.py.
"""

from astropy import units as u
from astropy.coordinates import SkyCoord
from astropy.io import fits
from astropy.table import Table
from astropy.wcs import WCS


def open_images(paths):
    """Keep the science and error arrays after closing each file."""
    images = []
    for path in paths:
        with fits.open(path) as hdus:
            images.extend((hdus[1].data, hdus[2].data))
    return images


def read_catalog(path):
    return Table.read(path)


def unsigned_images(paths):
    return [fits.getdata(path) for path in paths]


def copy_records(records):
    return Table(records)


def science_headers(paths):
    return [fits.getheader(path, 1) for path in paths]


def positions(ra, dec):
    return SkyCoord(ra=ra, dec=dec)


def detectors(paths):
    return [fits.getval(path, "DETECTOR") for path in paths]


def projections(headers):
    return [WCS(header) for header in headers]


def print_summaries(paths):
    for path in paths:
        fits.info(path)


def scalar_degrees(values):
    return [u.Quantity(value, u.deg) for value in values]


def parse_units(words):
    outcomes = []
    for word in words:
        try:
            outcomes.append(u.Unit(word))
        except ValueError as exc:
            outcomes.append((type(exc).__name__, str(exc)))
    return outcomes


def collect_degrees(points):
    """Additional case for the same two-argument Quantity call."""
    return u.Quantity(points, u.deg)
