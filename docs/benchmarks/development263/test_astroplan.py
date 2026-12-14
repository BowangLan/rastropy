"""Optional tests against the unmodified Astroplan 0.10.1 constraint."""

import warnings

import numpy as np
import pytest
from astroplan import Observer, SunSeparationConstraint
from astropy import units as u
from astropy.coordinates import EarthLocation, SkyCoord
from astropy.time import Time
from astropy.utils import iers

import rastropy as r


def sample(lower, upper, location):
    observer = Observer(location=EarthLocation.from_geodetic(*location))
    targets = SkyCoord(np.linspace(0, 359, 513), np.linspace(-40, 25, 513), unit="deg")
    times = Time(57000.0 + np.resize([0.1, 0.2, 0.3, 0.7], 513), format="mjd")
    constraint = SunSeparationConstraint(min=lower, max=upper)
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            mask = constraint(observer, targets, times=times)
        except ValueError as exc:
            result = type(exc), str(exc)
        else:
            result = type(mask), mask.dtype.str, mask.shape, mask.strides, mask.tobytes()
    return (
        result,
        [(w.category, str(w.message)) for w in seen],
        times.jd1.tobytes(),
        times.jd2.tobytes(),
        sorted((k, sorted(map(str, v))) for k, v in times.cache.items()),
        targets.ra.value.tobytes(),
        targets.dec.value.tobytes(),
    )


@pytest.mark.parametrize(
    "location",
    [
        (-155.47 * u.deg, 19.82 * u.deg, 4139 * u.m),
        (-70.4 * u.deg, -24.6 * u.deg, 2600 * u.m),
    ],
)
@pytest.mark.parametrize(
    "bounds", [(40 * u.deg, 125 * u.deg), (30 * u.deg, None), (None, 1 * u.rad), (None, None)]
)
def test_solar_constraint(location, bounds):
    with iers.conf.set_temp("auto_download", False):
        reference = sample(*bounds, location)
        with r.accelerate_observing(), r.capture_dispatch() as calls:
            actual = sample(*bounds, location)
    assert actual == reference
    assert [k.__name__ for k, msg in actual[1]] == ["NonRotationTransformationWarning"]
    if bounds == (None, None):
        assert actual[0] == (ValueError, "No max and/or min specified in SunSeparationConstraint.")
    else:
        assert actual[0][2] == (513,)
        assert 0 < sum(actual[0][-1]) < 513
    assert calls["coordinates.icrs_to_gcrs", "rust", "exposures"] == 1
