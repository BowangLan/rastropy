"""Contracted BLS arithmetic can change the peak. Unsupported ARM builds must fall back."""

import hashlib
import platform
import sys
from types import SimpleNamespace

import numpy as np
import pytest
from astropy.stats import bayesian_blocks
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import _impl, methods

import rastropy as rt
from rastropy import _native, _profile
from rastropy import _timeseries_checks as checks
from rastropy.stats import bayesian_blocks as fast


def witness():
    t = np.arange(32) / 32.0
    t[29] = 0.501
    y = np.random.default_rng(15).integers(-4, 12, size=len(t)).astype(float)
    p = np.linspace(0.07, 0.14, 8)
    return t, y, np.ones_like(y), p, np.array([0.003, 0.001]), 1, True


def test_peak_depends_on_the_reference_arithmetic():
    args = witness()
    original = methods.bls_impl
    expected = original(*args)
    with rt.accelerate_transit_search(workers=1) as scope:
        actual = methods.bls_impl(*args)
    assert scope.restored and methods.bls_impl is original
    if checks.arm_bls_issue(_native, _impl):
        assert (scope.accepted, scope.declined) == (0, 1)
    else:
        assert (scope.accepted, scope.declined) == (1, 0)
        assert np.argmax(expected[0]) == (4 if checks.ARM64 else 1)
    for x, y in zip(expected, actual, strict=True):
        assert type(x) is type(y)
        assert x.dtype == y.dtype and x.shape == y.shape and x.strides == y.strides
        assert x.tobytes() == y.tobytes()


def test_arm_probe_never_enables_a_different_architecture():
    if platform.machine().lower() not in ("aarch64", "arm64"):
        assert not _native.arm_timeseries_fp_supported()
    else:
        assert not _native.short_stack_fp_supported()


def test_check_file_and_recheck_fp_on_each_call(monkeypatch, tmp_path):
    path = tmp_path / "a binary"
    payload = b"demo"
    path.write_bytes(payload)
    expected = hashlib.sha256(payload).hexdigest()
    monkeypatch.setattr(checks, "ARM64", True)
    monkeypatch.setattr(checks, "_ARM_BLS", {sys.platform: expected})
    impl = SimpleNamespace(__file__=str(path))
    active = True
    native = SimpleNamespace(arm_timeseries_fp_supported=lambda: active)
    assert checks.arm_bls_issue(native, impl) is None
    active = False
    assert "floating-point" in checks.arm_bls_issue(native, impl)
    active = True
    assert checks.arm_bls_issue(native, impl) is None
    assert "floating-point" in checks.arm_bls_issue(SimpleNamespace(), impl)
    for bad in (None, [], str(tmp_path / "missing"), str(tmp_path), "x\0x"):
        assert "verified" in checks.arm_bls_issue(native, SimpleNamespace(__file__=bad))
    monkeypatch.setattr(checks, "_ARM_BLS", {})
    assert "verified" in checks.arm_bls_issue(native, impl)
    monkeypatch.setattr(checks, "_ARM_BLS", {sys.platform: "0" * 64})
    assert "verified" in checks.arm_bls_issue(native, impl)


@pytest.mark.parametrize("fp", [True, False])
def test_unknown_reference_and_changed_control_word_restore_and_explain(monkeypatch, fp):
    t, y, _, p, widths, *_ = witness()
    trial = BoxLeastSquares(t, y)
    original = methods.bls_impl
    expected = trial.power(p, widths, oversample=1)
    reference = bayesian_blocks(t, y, fitness="measures")
    monkeypatch.setattr(checks, "ARM64", True)
    monkeypatch.setattr(_profile, "ARM64", True)
    monkeypatch.setattr(checks, "_ARM_BLS", {sys.platform: "0" * 64})
    monkeypatch.setattr(_native, "arm_timeseries_fp_supported", lambda: fp)
    status = _profile._environment()["issues"]
    message = status["transit-search"]
    assert ("verified" if fp else "floating-point") in message
    with rt.capture_dispatch(details=True) as routes, rt.accelerate_transit_search() as scope:
        actual = trial.power(p, widths, oversample=1)
    assert (scope.accepted, scope.declined, scope.last_workers, scope.restored) == (0, 1, 0, True)
    assert methods.bls_impl is original
    assert routes == {("BoxLeastSquares.power", "astropy", message): 1}
    for key, value in expected.items():
        if key == "objective":
            assert value == actual[key]
        else:
            assert value.tobytes() == actual[key].tobytes()
    if fp:
        assert status["bayesian-blocks"] is None
    else:
        assert status["bayesian-blocks"] == message
        with rt.capture_dispatch(details=True) as calls:
            assert fast(t, y, fitness="measures").tobytes() == reference.tobytes()
        assert calls == {("stats.bayesian_blocks", "astropy", message): 1}
