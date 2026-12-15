"""Prevent delegated timings or partial survey checks for unit system reuse."""

import numpy as np
import pytest
from astropy.units import CompositeUnit

import rastropy as r
from benchmarks import run
from benchmarks.unit_system import GRID, NEBULA, SIZES, SYSTEM_CASES
from benchmarks.workloads import build


@pytest.mark.parametrize("case", [k for k in SYSTEM_CASES if k != NEBULA])
def test_storage_reference_and_dispatch(case):
    work = build(case, "smoke", seed=123)
    assert work.fixture_metadata["project_votes"] == 0
    assert work.rtol == work.atol == 0
    ref = work.reference()
    assert ref.dtype == np.uint8 and ref.size == 8 * work.elements
    with r.capture_dispatch() as calls:
        run.assert_parity(work.candidate(), ref, 0, 0)
    assert sum(n for (_, b, _), n in calls.items() if b == "cache") == 3
    if case != GRID:
        run.assert_parity(work.controls["hoist_unit"](), ref, 0, 0)
    else:
        assert work.fixture_metadata != build(case, "smoke", seed=124).fixture_metadata
    with r.use_backend("astropy"), pytest.raises(RuntimeError, match="Expected one unit"):
        work.candidate()
    assert not {"cgs", "si"}.intersection(vars(CompositeUnit))


@pytest.mark.parametrize("case", SYSTEM_CASES)
def test_input_rejections(case, tmp_path):
    with pytest.raises(ValueError, match="fixed shapes"):
        build(case, "smoke", rows=9)
    fake = tmp_path / "bad.gz"
    fake.write_bytes(b"wrong catalog")
    with pytest.raises(ValueError, match="compressed|catalog"):
        build(case, "smoke", sdss_dr7=fake)


@pytest.mark.parametrize("tier", SIZES)
def test_grid_memory_and_scale(tier):
    searches, models, z = SIZES[tier]
    mb, expensive = run._estimate(GRID, tier)
    assert mb > 8 * models * z / 2**20
    assert expensive == (models >= 96)
    assert run._estimate("unit_search_si", tier)[1] == (searches >= 1024)
    if tier in ["huge", "extreme"]:
        assert mb > 2048
