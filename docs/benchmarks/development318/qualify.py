"""Independent differential sweep of fresh degree pairs and scalar equinoxes."""

import json
import warnings
from itertools import permutations, product

import numpy as np
from astropy import units as u
from astropy.coordinates import FK5, ICRS, Galactic
from astropy.time import Time
from astropy.visualization.wcsaxes.transforms import CoordinateTransform

import rastropy as rt

ORIGINAL = CoordinateTransform.transform
POLES = (
    (0.0, 0.0),
    (192.85948, 27.12825),
    (12.85948, -27.12825),
    (266.4051, -28.936175),
    (122.93192, 27.12825),
    (302.93192, -27.12825),
)


def nearby(x):
    return (np.nextafter(x, -np.inf), x, np.nextafter(x, np.inf))


def border():
    pairs = list(
        product(
            [
                -360.0,
                -180.0,
                -1.0e-17,
                -0.0,
                0.0,
                *nearby(180.0),
                *nearby(360.0),
                719.9999999999999,
            ],
            [-90.0, np.nextafter(-90.0, 0.0), -0.0, 0.0, np.nextafter(90.0, 0.0), 90.0],
        )
    )
    for x, y in POLES:
        pairs.extend(product(nearby(x), nearby(y)))
    return np.array(pairs)


def inputs(rng):
    for n in (1, 2, 7, 31, 32, 33, 63, 64, 65, 512, 1000, 8193, 65536):
        yield rng.uniform([-360.0, -90.0], [720.0, 90.0], (n, 2))
    yield border()


def snapshot(x):
    return (type(x), x.dtype.str, x.shape, x.strides, x.flags.num, x.tobytes())


def sweep(epoch, rng):
    counts = {"trials": 0, "pairs": 0}
    with (
        warnings.catch_warnings(record=True) as seen,
        rt.capture_dispatch() as log,
        rt.accelerate_wcs_overlays(),
    ):
        warnings.simplefilter("always")
        for a, b in permutations((FK5(equinox=epoch), Galactic(), ICRS()), 2):
            transform = CoordinateTransform(a, [u.deg] * 2, b, [u.deg] * 2)
            for i, values in enumerate(inputs(rng)):
                for order in ("C", "F"):
                    p = np.array(values, order=order)
                    p.flags.writeable = i % 2 == 0
                    before = snapshot(p)
                    expected = ORIGINAL(transform, p)
                    actual = transform.transform(p)
                    assert snapshot(actual) == snapshot(expected)
                    assert snapshot(p) == before and not np.shares_memory(actual, p)
                    counts["trials"] += 1
                    counts["pairs"] += len(p)
        assert not seen
    assert CoordinateTransform.transform is CoordinateTransform.transform_non_affine is ORIGINAL
    assert sum(log.values()) == counts["trials"]
    counts["rust"] = sum(v for (_, route, _), v in log.items() if route == "rust")
    assert counts["rust"] == counts["trials"] - 6
    return counts


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    rng = np.random.default_rng(3182026)
    result = [
        sweep(Time(d1, d2, format="jd", scale="tt"), rng)
        for d1, d2 in [
            (2400000.0, -0.5),
            (2451545.0, 0.0),
            (2451545.0, 1e-12),
            (2460676.0, 0.5),
            (2500000.0, 0.5),
        ]
    ]
    print(json.dumps({k: sum(v[k] for v in result) for k in result[0]}, sort_keys=True))
