import numpy as np
import pytest
from astropy.io import fits

from benchmarks.image_blocks import BLOCK_CASES, estimate, routes
from benchmarks.workloads import build
from rastropy import capture_dispatch


def compare(work):
    ref = work.reference()
    with capture_dispatch() as counts:
        actual = work.candidate()
    assert counts == routes(work.name)
    assert work.rtol == work.atol == 0
    for value in (actual, work.controls["numpy"]()):
        assert value.shape == ref.shape and value.dtype == ref.dtype
        assert value.tobytes() == ref.tobytes()
        assert value.flags.num == ref.flags.num and value.strides == ref.strides
    assert work.fixture_metadata["io_in_clock"] is False
    assert work.fixture_metadata["project_votes"] == 0


@pytest.mark.parametrize("case", BLOCK_CASES)
@pytest.mark.parametrize("side", [17, 128, 257])
def test_simulated(case, side):
    job = build(case, "smoke", image_side=side)
    compare(job)
    assert job.elements == side**2 and not job.fixture_metadata["observed"]
    assert estimate((side, side))[1] is False


@pytest.mark.parametrize("dtype", ["i2", "u2", "i4", "u4"])
@pytest.mark.parametrize("case", ["image_block_flux", "image_block_restore"])
def test_observed(tmp_path, dtype, case):
    data = np.arange(13 * 17).reshape(13, 17).astype(dtype)
    path = tmp_path / "trimmed.fits"
    fits.writeto(path, data)
    original = path.read_bytes()
    job = build(case, "medium", image_fits=path)
    compare(job)
    assert job.fixture_metadata["observed"] and job.elements == data.size
    assert path.read_bytes() == original


def test_bounds():
    assert estimate((16384, 16384))[1]
    for kwargs in (
        {"image_side": 16385},
        {"rows": 1000},
        {"image_side": 1},
        {"image_fits": "absent", "image_side": 4},
    ):
        with pytest.raises(ValueError):
            build("image_block_flux", "medium", **kwargs)
    with pytest.raises(ValueError):
        build("image_block_missing", "medium", image_fits="absent")
