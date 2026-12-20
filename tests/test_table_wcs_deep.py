"""Canonical forwarding regressions; Astropy/local class identity gaps remain.

Deep paths must expose the SAME existing public hybrid classes/functions. The
local subclasses still differ from the original Astropy classes; this change
does not alter their defining modules, reference registries or serialization.
"""

import importlib  # noqa: I001 -- exercise deep imports before parent class bindings
import json
import os
import subprocess
import sys
import warnings
from pathlib import Path

import astropy.table as reference_table
import astropy.units as u
import astropy.wcs as reference_wcs
import numpy as np
import pytest
from rastropy_test_identity import (
    INITIAL_NATIVE_SHA256,
    PACKAGE_PARENT,
    PACKAGE_ROOT,
    package_runtime_identity,  # noqa: F401
)

from rastropy.table.operations import hstack, join, unique, vstack
from rastropy.table.table import QTable as DeepQTable
from rastropy.table.table import Table as DeepTable
from rastropy.wcs.wcs import WCS as DeepWCS

from rastropy import capture_dispatch, use_backend
from rastropy.table import QTable, Table
from rastropy.wcs import WCS

EXPECTED_NATIVE = INITIAL_NATIVE_SHA256


def captured(call):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            output, error = call(), None
        except Exception as exc:
            output, error = None, (type(exc), str(exc))
    return output, error, [(item.category, str(item.message)) for item in caught]


def assert_table(actual, expected):
    assert type(actual) is type(expected)
    assert actual.colnames == expected.colnames
    assert actual.meta == expected.meta and actual.masked == expected.masked
    for name in expected.colnames:
        left, right = actual[name], expected[name]
        assert type(left) is type(right)
        assert left.dtype == right.dtype and left.shape == right.shape
        assert left.info.unit == right.info.unit
        for attr in ("format", "description", "meta"):
            assert getattr(left.info, attr) == getattr(right.info, attr)
        np.testing.assert_array_equal(left, right)
        if hasattr(right, "mask"):
            np.testing.assert_array_equal(left.mask, right.mask)
    np.testing.assert_array_equal(actual.groups.indices, expected.groups.indices)


@pytest.mark.parametrize(
    "local_name,reference_name,overrides",
    [
        ("rastropy.table.table", "astropy.table.table", {"Table": Table, "QTable": QTable}),
        (
            "rastropy.table.operations",
            "astropy.table.operations",
            {"hstack": hstack, "join": join, "unique": unique, "vstack": vstack},
        ),
        ("rastropy.wcs.wcs", "astropy.wcs.wcs", {"WCS": WCS}),
    ],
)
def test_deep_attributes_all_dir_and_reference_metadata(local_name, reference_name, overrides):
    reference = importlib.import_module(reference_name)
    metadata = (
        reference.__name__,
        reference.__package__,
        reference.__file__,
        reference.__loader__,
        reference.__spec__,
        reference.__spec__.name,
        reference.__spec__.origin,
    )
    local = importlib.import_module(local_name)
    assert local is not reference
    assert Path(local.__file__).resolve().is_relative_to(PACKAGE_ROOT)
    assert local.__name__ == local_name and local.__spec__.name == local_name
    exports = getattr(reference, "__all__", [n for n in vars(reference) if not n.startswith("_")])
    assert local.__all__ == list(exports)
    assert set(dir(reference)) <= set(dir(local))
    for name in vars(reference):
        if name.startswith("__") or name in overrides:
            continue
        assert getattr(local, name) is getattr(reference, name), name
    for name, value in overrides.items():
        assert getattr(local, name) is value
    namespace = {}
    exec(f"from {local_name} import *", namespace)
    assert set(namespace) - {"__builtins__"} == set(exports)
    for name in exports:
        assert namespace[name] is overrides.get(name, getattr(reference, name))
    assert metadata == (
        reference.__name__,
        reference.__package__,
        reference.__file__,
        reference.__loader__,
        reference.__spec__,
        reference.__spec__.name,
        reference.__spec__.origin,
    )


def test_class_and_function_identity_boundaries_are_explicit():
    assert DeepTable is Table and DeepQTable is QTable and DeepWCS is WCS
    assert join is importlib.import_module("rastropy.table").join
    assert unique is importlib.import_module("rastropy.table").unique
    assert vstack is importlib.import_module("rastropy.table").vstack
    assert vstack.__wrapped__ is reference_table.vstack
    assert hstack is importlib.import_module("rastropy.table").hstack
    assert hstack.__wrapped__ is reference_table.hstack
    assert Table is not reference_table.Table and issubclass(Table, reference_table.Table)
    assert QTable is not reference_table.QTable and issubclass(QTable, reference_table.QTable)
    assert WCS is not reference_wcs.WCS and issubclass(WCS, reference_wcs.WCS)
    assert Table.__module__ == QTable.__module__ == "rastropy.table"
    assert WCS.__module__ == "rastropy.wcs"
    assert reference_table.Table.__module__ == "astropy.table.table"
    assert reference_wcs.WCS.__module__ == "astropy.wcs.wcs"


@pytest.mark.parametrize("order", ["deep_first", "root_first", "astropy_first", "mixed"])
def test_fresh_import_orders_preserve_reference_objects(order):
    script = r"""
import hashlib, importlib, json, pathlib
order = ORDER
snapshots = originals = None

def metadata(modules):
    return [(m.__name__, m.__package__, m.__file__,
             id(m.__loader__), id(m.__spec__), m.__spec__.name) for m in modules]

if order == "astropy_first":
    import astropy.table.table as at
    import astropy.table.operations as ao
    import astropy.wcs.wcs as aw
    snapshots = metadata([at, ao, aw])
    originals = (at.Table, at.QTable, ao.hstack, ao.join, ao.unique, ao.vstack, aw.WCS)
if order == "deep_first":
    from rastropy.wcs.utils import pixel_to_pixel
    from rastropy.table.table import Table, QTable
    from rastropy.table.operations import hstack, join, unique, vstack
    from rastropy.wcs.wcs import WCS
elif order == "root_first":
    import rastropy.table, rastropy.wcs
elif order == "astropy_first":
    import astropy.io.fits, astropy.table, astropy.wcs
    import rastropy
    import rastropy.units
else:
    import rastropy.wcs.wcs
    import rastropy.table.operations
    import rastropy.table.table
import rastropy
import rastropy.table as rt
import rastropy.table.table as dt
import rastropy.table.operations as do
import rastropy.wcs as rw
import rastropy.wcs.wcs as dw
import rastropy.wcs.utils as du
import astropy
import astropy.table.table as at
import astropy.table.operations as ao
import astropy.wcs.wcs as aw
assert pathlib.Path(rastropy.__file__).resolve().is_relative_to(pathlib.Path(PACKAGE_ROOT))
assert dt.Table is rt.Table and dt.QTable is rt.QTable
assert do.join is rt.join and do.unique is rt.unique and dw.WCS is rw.WCS
assert do.vstack is rt.vstack and do.vstack.__wrapped__ is ao.vstack
assert do.hstack is rt.hstack and do.hstack.__wrapped__ is ao.hstack
assert du is rw.utils and du.__spec__.name == "rastropy.wcs.utils"
assert du.pixel_to_pixel.__wrapped__ is astropy.wcs.utils.pixel_to_pixel
assert du.pixel_to_skycoord is astropy.wcs.utils.pixel_to_skycoord
if originals is not None:
    assert (at.Table, at.QTable, ao.hstack, ao.join, ao.unique, ao.vstack, aw.WCS) == originals
    assert snapshots == metadata([at, ao, aw])
for module, name in [(at, "astropy.table.table"),
                     (ao, "astropy.table.operations"), (aw, "astropy.wcs.wcs")]:
    assert module.__name__ == module.__spec__.name == name
assert astropy.table.Table is at.Table and astropy.wcs.WCS is aw.WCS
assert at.Table.__module__ == "astropy.table.table"
assert aw.WCS.__module__ == "astropy.wcs.wcs"
from rastropy import _native
assert hashlib.sha256(pathlib.Path(_native.__file__).read_bytes()).hexdigest() == EXPECTED_NATIVE
print(json.dumps({"order": order, "identities": True, "reference_metadata": "unchanged"}))
"""
    script = script.replace("ORDER", repr(order)).replace("PACKAGE_ROOT", repr(str(PACKAGE_ROOT)))
    script = script.replace("EXPECTED_NATIVE", repr(EXPECTED_NATIVE))
    environment = dict(os.environ, PYTHONPATH=str(PACKAGE_PARENT), PYTHONDONTWRITEBYTECODE="1")
    completed = subprocess.run(
        [sys.executable, "-B", "-c", script],
        env=environment,
        cwd=PACKAGE_PARENT,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    assert json.loads(completed.stdout)["identities"] is True


def test_tiny_join_preserves_units_metadata_warnings_and_inputs():
    left = DeepTable({"id": [2, 1, 2], "flux": [1.5, 3.0, 4.5] * u.Jy}, meta={"survey": "A"})
    right = DeepTable({"id": [1, 2], "z": [0.2, 0.3]}, meta={"survey": "B"})
    left["flux"].info.description = "calibrated flux"
    left["flux"].info.format = ".2f"
    left["flux"].info.meta = {"calibration": "r1"}
    saved_left, saved_right = left.copy(), right.copy()
    expected, error, expected_warnings = captured(
        lambda: reference_table.join(left, right, keys="id")
    )
    with capture_dispatch() as dispatch:
        actual, actual_error, actual_warnings = captured(lambda: join(left, right, keys="id"))
    assert error == actual_error is None and actual_warnings == expected_warnings
    assert_table(actual, expected)
    assert_table(left, saved_left)
    assert_table(right, saved_right)
    assert {backend for _, backend, _ in dispatch} == {"astropy"}


def test_tiny_qtable_unique_preserves_quantity_and_order():
    table = DeepQTable({"id": [2, 1, 2], "flux": [1.0, 3.0, 5.0] * u.Jy}, meta={"survey": ["A"]})
    expected = reference_table.unique(table, keys="id", keep="last")
    with capture_dispatch() as dispatch:
        actual = unique(table, keys="id", keep="last")
    assert_table(actual, expected)
    assert {backend for _, backend, _ in dispatch} == {"astropy"}


@pytest.mark.parametrize("operation", ["missing_unique_key", "bad_join_type"])
def test_tiny_deep_failures_match_reference(operation):
    table = DeepTable({"id": [2, 1]})
    if operation == "missing_unique_key":
        calls = (
            lambda: unique(table, keys="missing"),
            lambda: reference_table.unique(table, keys="missing"),
        )
    else:
        calls = (
            lambda: join(table, table, keys="id", join_type="invalid"),
            lambda: reference_table.join(table, table, keys="id", join_type="invalid"),
        )
    actual, expected = (captured(call) for call in calls)
    assert actual[0] is expected[0] is None
    assert actual[1:] == expected[1:]


def test_one_4096_row_deep_integer_group_reaches_existing_native_class():
    ids = np.tile(np.asarray([2**60 + 1, -7, 0, 2**60], dtype=np.int64), 1024)
    table = DeepTable(
        {"id": ids, "row": np.arange(4096, dtype=np.int64)}, meta={"survey": "tiny-native"}
    )
    with use_backend("astropy"):
        expected = table.group_by("id")
    with capture_dispatch() as dispatch:
        actual = table.group_by("id")
    assert_table(actual, expected)
    assert_table(actual.groups.keys, expected.groups.keys)
    assert {backend for _, backend, _ in dispatch} == {"rust"}
    for first, last in zip(actual.groups.indices[:-1], actual.groups.indices[1:]):
        assert np.all(np.diff(actual["row"][first:last]) > 0)


def wcs_pair():
    output = []
    for cls in (DeepWCS, reference_wcs.WCS):
        wcs = cls(naxis=2)
        wcs.wcs.ctype = ["RA---TAN", "DEC--TAN"]
        wcs.wcs.crpix = [256.25, 255.75]
        wcs.wcs.crval = [180.0, 45.0]
        wcs.wcs.cdelt = [-0.01, 0.01]
        wcs.wcs.set()
        output.append(wcs)
    return output


def test_tiny_deep_wcs_fallback_and_errors():
    actual, expected = wcs_pair()
    pixels = np.asarray([[255.0, 256.0], [264.0, 240.0]], dtype=np.float64)
    with capture_dispatch() as dispatch:
        got = actual.all_pix2world(pixels.copy(), 1)
    np.testing.assert_array_equal(got, expected.all_pix2world(pixels.copy(), 1))
    assert {backend for _, backend, _ in dispatch} == {"astropy"}
    assert actual.to_header_string() == expected.to_header_string()
    got_error = captured(lambda: actual.all_pix2world(np.ones((2, 3)), 1))
    expected_error = captured(lambda: expected.all_pix2world(np.ones((2, 3)), 1))
    assert got_error[0] is expected_error[0] is None
    assert got_error[1:] == expected_error[1:]


def test_one_8192_row_deep_wcs_reaches_existing_native_class():
    actual, expected = wcs_pair()
    pixels = np.random.default_rng(9201).uniform(128, 384, (8192, 2))
    with capture_dispatch() as dispatch:
        got = actual.all_pix2world(pixels.copy(), 1)
    np.testing.assert_allclose(got, expected.all_pix2world(pixels.copy(), 1), rtol=0, atol=1e-10)
    assert {backend for _, backend, _ in dispatch} == {"rust"}
    assert actual.to_header_string() == expected.to_header_string()
