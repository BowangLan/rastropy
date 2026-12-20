"""Protect the distinction between a surveyed name, a signature and a measured result."""

from collections import Counter
from contextlib import nullcontext

import numpy as np
import pytest
from astropy import units as u
from astropy.io import fits

import rastropy as rt
from docs.benchmarks.development275.schedule import ROOT
from docs.benchmarks.development378.bindings import bindings, restored, scope
from docs.benchmarks.development378.selection import select, signatures
from docs.benchmarks.development378.study import ARMS, expected, orders, route, validate_block
from docs.benchmarks.development378.tasks import PRIMARY, TASKS
from examples import common_calls as calls


def test_selected_signatures():
    measured = signatures()
    assert tuple(measured) == TASKS
    assert sum(measured[t]["hits"] for t in PRIMARY) == 890
    assert measured["scalar"]["form"] == measured["collect"]["form"] == "2 positional"
    assert route("current", "scalar") == {}
    assert route("current", "collect")
    assert not any(route("stock", t) for t in TASKS)


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("Table.read(path)", "Table.read(path, format='fits')"),
        ("fits.getheader(path, 1)", "fits.getheader(path, ext=1)"),
        ("SkyCoord(ra=ra, dec=dec)", "SkyCoord(ra, dec)"),
        ("u.Unit(word)", "u.Unit(word, parse_strict='silent')"),
    ],
)
def test_different_form_does_not_get_counted(before, after):
    source = (ROOT / "examples/common_calls.py").read_text()
    assert source.count(before) == 1
    with pytest.raises(ValueError, match="signature"):
        select(source.replace(before, after))


def test_examples_reject_shadowed_imports():
    source = (ROOT / "examples/common_calls.py").read_text()
    with pytest.raises(ValueError, match="shadowed import"):
        select(source.replace("def read_catalog(path):", "def read_catalog(path, Table):"))


def test_predeclared_visit_order_and_outcomes():
    assert len(TASKS) == 12 and len(PRIMARY) == 11 and len(ARMS) == 4
    for tier in TASKS:
        schedule = orders(tier)
        assert len(schedule) == 48
        for offset in range(0, 48, 4):
            block = schedule[offset : offset + 4]
            validate_block(block)
            with pytest.raises(ValueError, match="positions"):
                validate_block([block[0]] * 4)
        outcome = expected(tier)
        assert (outcome["derived"] is not None) == (tier == "wcs")
        assert (outcome["chars"] > 0) == (tier == "info")
        assert outcome["warnings"] == {"read": 21, "wcs": 20}.get(tier, 0)
    assert len(Counter(tuple(map(tuple, orders(t))) for t in TASKS)) == len(TASKS)


@pytest.mark.parametrize("active", [False, True])
def test_original_functions_handle_units_and_failures(active):
    original = bindings()
    values = [0.0, -0.0, 1.25, np.inf, np.nan]
    with scope(rt, "scalar") if active else nullcontext():
        points = calls.scalar_degrees(values)
    restored(original)
    assert type(points) is list and len(set(map(id, points))) == len(points)
    assert all(type(x) is u.Quantity and x.unit is u.deg and x.shape == () for x in points)
    with scope(rt, "collect") if active else nullcontext():
        batch = calls.collect_degrees(points)
    restored(original)
    assert type(batch) is u.Quantity and batch.unit is u.deg
    assert batch.value.tobytes() == np.array(values).tobytes()
    batch[0] = 21 * u.deg
    assert points[0].value == 0
    words = ["s", "rad / s", "invalidzzzz", "m**2"]
    with scope(rt, "unit") if active else nullcontext():
        result = calls.parse_units(words)
    restored(original)
    assert result == calls.parse_units(words)
    assert result[2][0] == "ValueError" and "invalidzzzz" in result[2][1]


@pytest.mark.parametrize("tier", TASKS)
def test_user_exception_restores_bindings(tier):
    original = bindings()
    failure = RuntimeError("exit the scoped calls")
    with pytest.raises(RuntimeError) as exc:
        with scope(rt, tier):
            raise failure
    assert exc.value is failure
    restored(original)


def test_kept_planes_are_private_to_a_file_and_missing_detector_raises(tmp_path):
    path = tmp_path / "pair.fits"
    a = np.array([[0, 1, -1, 2]], dtype="i2")
    fits.HDUList([fits.PrimaryHDU(), fits.ImageHDU(a), fits.ImageHDU(a * 2)]).writeto(path)
    original = bindings()
    with scope(rt, "open"):
        left, right = calls.open_images([path])
    restored(original)
    left[0, 1] = 11
    assert right[0, 1] == 2 and fits.getdata(path, 1)[0, 1] == 1
    with pytest.raises(KeyError) as stock:
        calls.detectors([path])
    with pytest.raises(KeyError) as fast, scope(rt, "getval"):
        calls.detectors([path])
    restored(original)
    assert stock.value.args == fast.value.args
