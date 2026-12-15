"""Prevent fast scores on unverified or accidentally delegated proposal grids."""

import numpy as np
import pytest
from astropy.cosmology import FlatLambdaCDM

from benchmarks import model_grid, run
from benchmarks.workloads import build
from rastropy import use_backend


def test_proposal_sizes_and_cost_guard():
    for tier, count in model_grid.SIZES.items():
        mb, expensive = run._estimate(model_grid.CASE, tier)
        assert mb >= 400 + count / 8
        assert expensive == (count >= 1024)
    for option in ("catalog_fits", "rows", "sdss_dr7"):
        with pytest.raises(ValueError, match="cosmology proposals"):
            build(model_grid.CASE, "smoke", **{option: 3})


def test_ensemble_fixture_seed_reuse_and_exact_gate(monkeypatch):
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    work = build(model_grid.CASE, "smoke", seed=41)
    assert work.fixture_metadata == build(model_grid.CASE, "smoke", seed=41).fixture_metadata
    assert (
        work.fixture_metadata["sha256"]
        != build(model_grid.CASE, "smoke", seed=42).fixture_metadata["sha256"]
    )
    assert work.rtol == work.atol == 0
    assert work.fixture_metadata["project_votes"] == 0
    ref = work.reference()
    assert ref.shape == (4, 40) and ref.dtype == np.uint8
    with use_backend("auto"):
        assert work.candidate().tobytes() == ref.tobytes()
        assert work.controls["local_import"]().tobytes() == ref.tobytes()
    with use_backend("astropy"), pytest.raises(RuntimeError, match="Expected one CGS search"):
        work.candidate()
    assert "critical_density0" not in vars(FlatLambdaCDM)


def test_ensemble_refuses_disabled_measurement(monkeypatch):
    monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
    with pytest.raises(RuntimeError, match="Expected one CGS search"):
        build(model_grid.CASE, "smoke").candidate()
