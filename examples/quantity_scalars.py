"""Build independent measurements, collect a series, or keep a single column."""

import numpy as np
from astropy import units as u
from astropy.io import fits

from examples.common_calls import collect_degrees, scalar_degrees


def named_degrees(values):
    return [u.Quantity(value, unit="deg") for value in values]


def days(values):
    return [u.Quantity(value, u.d) for value in values]


def dimensionless(values):
    return [u.Quantity(value) for value in values]


def magnitudes(rows):
    return [u.Quantity(row, u.mag) for row in rows]


def literals(sites):
    """Replay only the constructors, without running any downloaded code."""
    points = []
    for form, value, unit in sites:
        if form == "keyword":
            point = u.Quantity(value, unit=unit)
        elif form == "single":
            point = u.Quantity(value)
        else:
            point = u.Quantity(value, unit)
        points.append(point)
    return points


def make_series(values):
    return collect_degrees(scalar_degrees(values))


def vector_degrees(values):
    return u.Quantity(values, u.deg)


def read_points(path):
    catalog = fits.getdata(path, 1, memmap=True)
    values = np.asarray(catalog["RA"], dtype="f8").tolist()
    return scalar_degrees(values)
