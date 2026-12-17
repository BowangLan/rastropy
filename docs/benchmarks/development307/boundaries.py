"""Mixed unit and precision controls for wrapped and near-polar coordinates."""

import itertools
import warnings
from collections import Counter

import astropy.coordinates as ac
import numpy as np
from astropy import units as u
from run import require

import rastropy as rt

EVENT = ("coordinates.SkyCoord.spherical_offsets_to", "rust", "sky offset frame")
N = 530


def sky(lon, lat, layout, frame):
    def angle(x, unit, dtype):
        return (x if unit is u.deg else np.deg2rad(x)).astype(dtype)

    units, types = layout
    a, b = [angle(*row) for row in zip((lon, lat), units, types, strict=True)]
    return ac.SkyCoord(a, b, unit=units, frame=frame)


def coordinates(mode):
    x = np.array(
        [
            0.0,
            -0.0,
            1e-18,
            -1e-19,
            0.001,
            1e-140,
            45.0,
            89.0,
            90.0,
            120.0,
            180.0,
            179.99,
            185.0,
            270.0,
            319.0,
            359.99999,
        ]
    )
    y = np.array(
        [
            -90.0,
            -89.9999,
            -89.0,
            -85.0,
            -60.0,
            -45.0,
            -1e-8,
            0.0,
            -0.0,
            1e-15,
            33.0,
            45.0,
            60.0,
            88.0,
            89.99,
            90.0,
        ]
    )
    if mode == "near":
        y = y[1:-1]
    if mode == "grid":
        x = np.linspace(0, 360, N, endpoint=False)
        y = np.linspace(-89.9, 89.9, N)
    return np.resize(x, N), np.resize(y, N)


def observe(a, b):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        pair = a.spherical_offsets_to(b)
    require(type(pair) is tuple and len(pair) == 2, "tuple")
    return (
        [(type(x), x.shape, x.strides, x.dtype, x.unit, x.value.tobytes()) for x in pair],
        [(w.category, str(w.message)) for w in seen],
    )


def main():
    layouts = list(
        itertools.product(
            itertools.product((u.deg, u.rad), repeat=2), itertools.product(("f4", "f8"), repeat=2)
        )
    )
    count = Counter()
    for frame, mode, paired in itertools.product(
        ("icrs", "galactic"), ("poles", "near", "grid"), (False, True)
    ):
        x, y = coordinates(mode)
        for first, second in itertools.product(layouts, repeat=2):
            a = sky(np.roll(x, 7), np.roll(y, 3), first, frame)
            if not paired:
                a = a[0]
            b = sky(x, y, second, frame)
            expected = observe(a, b)
            with rt.accelerate_geometry(), rt.capture_dispatch() as calls:
                result = observe(a, b)
            require(result == expected, f"{frame} {mode} {paired} {first} {second}")
            count[calls[EVENT]] += 1
    require(count == {1: 2560, 0: 512}, "route totals")
    print(f"{sum(count.values())} mixed layouts matched with {count[1]} native calls")


if __name__ == "__main__":
    main()
