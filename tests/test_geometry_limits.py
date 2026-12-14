"""A declined scalar limit must be converted exactly once, by Astropy."""

import warnings
from contextlib import nullcontext

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import Angle

import rastropy

CASES = [
    ("f8", 1.0e308, u.deg),
    ("f4", np.finfo("f4").max, u.rad),
    ("f8", np.array(0x7FF0000000000042, dtype="u8").view("f8"), u.deg),
    ("f8", np.array(0xFFF0000000000021, dtype="u8").view("f8"), u.rad),
    ("f8", np.inf, u.deg),
    ("f8", np.nan, u.rad),
    ("f8", 0.0, u.deg),
    ("f8", -1.0e308, u.rad),
    ("f8", np.nextafter(0.0, 1.0), u.rad),
    ("f4", 180.0, u.deg),
]


@pytest.mark.parametrize("dtype,value,unit", CASES)
@pytest.mark.parametrize("inplace", [True, False])
@pytest.mark.parametrize("filter_action", ["always", "error"])
@pytest.mark.parametrize("target", [u.arcsec, u.rad])
def test_limit_preflight(dtype, value, unit, inplace, filter_action, target):
    def observe(enabled):
        a = Angle(np.linspace(-1.0, 4.0, 4096), target)
        limit = Angle(value, unit, dtype=dtype)
        initial = np.asarray(limit).tobytes()
        with (
            warnings.catch_warnings(record=True) as caught,
            rastropy.capture_dispatch() as calls,
            rastropy.accelerate_geometry() if enabled else nullcontext(),
        ):
            warnings.simplefilter(filter_action)
            try:
                result = a.wrap_at(limit, inplace=inplace)
            except (Warning, ValueError, TypeError) as exc:
                out = (type(exc), str(exc))
            else:
                out = (
                    None if result is None else (type(result), result.unit, result.value.tobytes())
                )
            assert np.asarray(limit).tobytes() == initial
        assert not any(key[1] == "rust" for key in calls)
        return out, a.value.tobytes(), [(w.category, str(w.message)) for w in caught]

    original = observe(False)
    assert observe(True) == original
