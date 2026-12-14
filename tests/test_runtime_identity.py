"""Externally supplied release identity cannot be replaced by a self snapshot."""

import pytest
from rastropy_test_identity import assert_runtime_identity


def test_externally_trusted_digest_is_enforced(monkeypatch):
    monkeypatch.setenv("RASTROPY_EXPECT_NATIVE_SHA", "0" * 64)
    with pytest.raises(AssertionError, match="externally trusted digest"):
        assert_runtime_identity()


def test_externally_trusted_package_root_is_enforced(monkeypatch, tmp_path):
    monkeypatch.setenv("RASTROPY_EXPECT_PACKAGE_ROOT", str(tmp_path))
    with pytest.raises(AssertionError, match="externally trusted root"):
        assert_runtime_identity()
