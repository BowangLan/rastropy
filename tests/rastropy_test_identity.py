"""Portable test origin guards, with optional externally trusted release pins.

Without RASTROPY_EXPECT_NATIVE_SHA, the digest captured at initial import only
detects binary changes during the tests. It is not independent build provenance.
Release/wheel validation supplies the trusted digest and optional package root.
"""

import hashlib
import importlib
import os
from pathlib import Path

import pytest

_package = importlib.import_module("rastropy")
_native = importlib.import_module("rastropy._native")
PACKAGE_ROOT = Path(_package.__file__).resolve().parent
PACKAGE_PARENT = PACKAGE_ROOT.parent
NATIVE_PATH = Path(_native.__file__).resolve()
INITIAL_NATIVE_SHA256 = hashlib.sha256(NATIVE_PATH.read_bytes()).hexdigest()


def assert_runtime_identity():
    package = importlib.import_module("rastropy")
    native = importlib.import_module("rastropy._native")
    assert Path(package.__file__).resolve() == PACKAGE_ROOT / "__init__.py"
    assert Path(native.__file__).resolve() == NATIVE_PATH
    assert NATIVE_PATH.is_relative_to(PACKAGE_ROOT)
    current = hashlib.sha256(NATIVE_PATH.read_bytes()).hexdigest()
    assert current == INITIAL_NATIVE_SHA256, "native binary changed since initial test import"
    expected_sha = os.environ.get("RASTROPY_EXPECT_NATIVE_SHA")
    if expected_sha is not None:
        assert current == expected_sha, "native binary differs from externally trusted digest"
    expected_root = os.environ.get("RASTROPY_EXPECT_PACKAGE_ROOT")
    if expected_root is not None:
        assert PACKAGE_ROOT == Path(expected_root).resolve(), (
            "package differs from externally trusted root"
        )


@pytest.fixture(scope="module", autouse=True)
def package_runtime_identity():
    assert_runtime_identity()
    yield
    assert_runtime_identity()


assert_runtime_identity()
