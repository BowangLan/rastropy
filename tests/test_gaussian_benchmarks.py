"""Validate the input contract, byte gates and mandatory native routes."""

import numpy as np
import pytest

import rastropy
from benchmarks import run
from benchmarks.gaussian import CATALOG, GRID, GUIDE, SIZES, _positions
from benchmarks.photutils_aperture import _blocks
from benchmarks.workloads import build


@pytest.mark.parametrize("name", [GRID, CATALOG])
def test_model_image_exact_dispatch(name):
    if name == CATALOG:
        pytest.importorskip("photutils")
    case = build(name, "smoke")
    assert case.rtol == case.atol == 0 and not case.fixture_metadata["observations"]
    expected = case.reference()
    assert expected.dtype == np.uint8 and expected.size == case.elements * 8
    with rastropy.capture_dispatch() as calls:
        run.assert_parity(case.candidate(), expected, 0, 0)
    assert sum(calls.values()) == 1 and next(iter(calls))[1] == "rust"
    with rastropy.use_backend("astropy"), pytest.raises(RuntimeError, match="one native Gaussian"):
        case.candidate()


def test_invalid_limits_and_data(tmp_path):
    path = tmp_path / "untrusted.rst"
    sentinel = tmp_path / "executed"
    path.write_text(f">>> open({str(sentinel)!r},'w').close()\\n")
    with pytest.raises(ValueError, match="SHA-256"):
        _blocks(path)
    assert not sentinel.exists()
    with pytest.raises(ValueError, match="pinned"):
        build(GUIDE, "medium")
    with pytest.raises(ValueError, match="fixed shape"):
        build(GUIDE, "large", photutils_guide=path)
    with pytest.raises(ValueError, match="specific"):
        build(GRID, "smoke", photutils_guide=path)
    with pytest.raises(ValueError, match="fixed shapes"):
        build(GRID, "medium", rows=12)
    with pytest.raises(ValueError, match="SDSS"):
        build(GRID, "medium", sdss_dr7=path)
    with pytest.raises(ValueError, match="pinned SDSS"):
        _positions(path, 2, 77)


@pytest.mark.parametrize("tier", SIZES)
def test_render_costs(tier):
    h, w, n = SIZES[tier]
    for name in (GRID, CATALOG):
        mib, slow = run._estimate(name, tier)
        assert mib > 8 * h * w / 2**20
        assert slow == (name == CATALOG and n > 1024)
        if tier in ("huge", "extreme"):
            assert mib > 2048
