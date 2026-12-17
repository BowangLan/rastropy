"""Validate the guide and detector admission, observer and algorithm control."""

import logging

import numpy as np
import pytest

import rastropy as r
from benchmarks import run
from benchmarks.ccd_reduction import (
    FRAME,
    GUIDE,
    SHAPES,
    _blocks,
    _frame_input,
    _guide_run,
)
from benchmarks.workloads import build


def test_untrusted_guide_and_wrong_frame_are_rejected(tmp_path):
    file = tmp_path / "untrusted.rst"
    marker = tmp_path / "executed"
    payload = f">>> open({str(marker)!r}, 'w').close()\n".encode()
    file.write_bytes(payload.ljust(21284))
    with pytest.raises(ValueError, match="SHA-256"):
        _blocks(file)
    assert not marker.exists()
    with pytest.raises(ValueError, match="pinned"):
        _blocks(None)
    alias = tmp_path / "alias"
    alias.symlink_to(file)
    with pytest.raises(ValueError, match="invalid"):
        _blocks(alias)
    with pytest.raises(ValueError, match="invalid"):
        _frame_input("large", file)
    with file.open("wb") as f:
        f.truncate(17179200)
    with pytest.raises(ValueError, match="SHA-256"):
        _frame_input("large", file)
    with pytest.raises(ValueError, match="up to super"):
        _frame_input("extreme", file)


def test_invalid_workload_options(tmp_path):
    with pytest.raises(ValueError, match="specific"):
        build(FRAME, "medium", ccdproc_guide=tmp_path)
    with pytest.raises(ValueError, match="fixed shapes"):
        build(GUIDE, "medium", rows=27)
    with pytest.raises(ValueError, match="fixed shapes"):
        build(FRAME, "large", image_side=12)
    for tier, (h, w) in SHAPES.items():
        memory, expensive = run._estimate(FRAME, tier)
        assert memory > h * w * 128 / (1024**2)
        assert expensive == (tier in ("large", "super"))
    assert run._estimate(GUIDE, "medium") == (600, False)


def test_generator_and_logging_restored_even_after_failure():
    before = np.random.get_state()
    default_rng = np.random.default_rng
    handlers = list(logging.getLogger().handlers)
    with pytest.raises(ValueError, match="sentinel"):
        _guide_run([(compile("raise ValueError('sentinel')", "test", "exec"), None)])
    after = np.random.get_state()
    assert np.random.default_rng is default_rng
    assert before[0] == after[0] and before[2:] == after[2:]
    np.testing.assert_array_equal(before[1], after[1])
    assert handlers == logging.getLogger().handlers


def test_residual_and_trim_with_both_controls(monkeypatch):
    cp = pytest.importorskip("ccdproc")
    if cp.__version__ != "2.5.1" or np.__version__ != "2.5.5":
        pytest.skip("requires CCDProc median profile")
    a = np.random.default_rng(267).uniform(1800, 1850, (32, 64))
    a[10, 18] = 62000
    a.flags.writeable = False
    before = a.tobytes()
    monkeypatch.setattr("benchmarks.ccd_reduction._frame_input", lambda *_: a)
    w = build(FRAME, "smoke")
    expected = w.reference()
    assert len(expected) == 8 and expected["clean.mask"].any()
    assert expected["trim.data"].size == 32 * 32 * 8
    assert expected["log"].tobytes().startswith(b"WARNING:root:")
    run.assert_parity(w.controls["single_scipy"](), expected, 0, 0)
    with r.capture_dispatch() as calls:
        run.assert_parity(w.candidate(), expected, 0, 0)
    expected_calls = {("ccdproc.cosmicray_median", "rust", "reflected spatial median"): 1}
    from rastropy import _native

    if _native.short_stack_fp_supported():
        expected_calls["ccdproc.cosmicray_median", "rust", "residual and mask"] = 1
    assert calls == expected_calls
    with r.use_backend("astropy"), pytest.raises(RuntimeError, match="one native"):
        w.candidate()
    assert a.tobytes() == before
