import numpy as np
import pytest

from benchmarks import sky_distances
from benchmarks.event_coordinates import CASES, ROUTE
from benchmarks.run import assert_parity
from benchmarks.sky_batch import (
    BATCH_CASES,
    DIRECT,
    SEPARATION,
    SHAPES,
    estimate,
    expected_routes,
    simulated,
)
from benchmarks.workloads import build
from rastropy import capture_dispatch


@pytest.mark.parametrize("case", sorted(k for k in BATCH_CASES if "sdss" not in k))
def test_column_and_reference_parity(case):
    w = build(case, "smoke", seed=31)
    expected = w.reference()
    with capture_dispatch() as dispatch:
        actual = w.candidate()
    assert dispatch == expected_routes(case, w.fixture_metadata)
    if case in DIRECT or case == "sky_batch_build":
        assert dispatch[("coordinates.SkyCoord.columns", "rust", "canonical degrees")] == (
            1 if case in DIRECT else SHAPES["smoke"][0]
        )
    assert_parity(actual, expected, 0, 0)
    assert_parity(w.controls["columns"](), expected, 0, 0)
    if case in sky_distances.CASES:
        assert dispatch == {SEPARATION: 32 if case == "sky_distance_fields" else 1}
        assert actual["degrees"].tobytes() == expected["degrees"].tobytes()
        assert not w.fixture_metadata["construction_in_clock"]
        assert w.fixture_metadata["project_votes"] == 0
        assert actual["degrees"].shape == actual["within"].shape == (256,)
        assert actual["within"].dtype == bool
        return
    x, y, cuts = simulated("smoke", 31)
    if case == "sky_batch_columns_f32":
        x, y = x.astype("f4") % np.float32(360), y.astype("f4")
    if case in CASES:
        assert dispatch[ROUTE] == 1
        assert dispatch[SEPARATION] == int(case == "sky_batch_fits_cone")
        dtype = ">f8" if case == "sky_batch_fits_records" else ">f4"
        x, y = x.astype(dtype), y.astype(dtype)
        x[x == 360] = 0.0
        assert actual["ra"].dtype.str == dtype
        assert ("in_field" in actual) == (case == "sky_batch_fits_cone")
    assert x.tobytes() == actual["ra"].tobytes()
    assert y.tobytes() == actual["dec"].tobytes()
    assert w.fixture_metadata["blocks"] == len(cuts) + 1
    assert np.prod(w.fixture_metadata["shape"]) == w.elements
    assert w.fixture_metadata["project_votes"] == 0


def test_reject_incomplete_or_unbudgeted_inputs(tmp_path):
    for case in BATCH_CASES:
        with pytest.raises(ValueError, match="predefined"):
            build(case, "medium", rows=1)
    path = tmp_path / "bad.dat.gz"
    path.write_bytes(b"bad")
    for case in (
        "sky_batch_sdss",
        "sky_batch_sdss_file",
        "sky_batch_sdss_table",
        "sky_batch_sdss_columns",
    ):
        with pytest.raises(ValueError, match="SDSS"):
            build(case, "medium", sdss_dr7=path)
    for tier, (n, m) in SHAPES.items():
        mib, costly = estimate("sky_batch", tier)
        assert mib * 2**20 >= n * m * 160
        assert costly == (tier in ("large", "super", "huge"))
    with pytest.raises(ValueError):
        build("sky_batch", "extreme")
