"""Coverage for controlled and streaming nearest-neighbor measurement."""

import numpy as np
import pytest

from benchmarks.run import assert_parity
from benchmarks.sky_match import BATCH_SIZE, BATCHES, SIZES, build_match, estimate, generated
from benchmarks.workloads import build
from rastropy import capture_dispatch


@pytest.mark.parametrize("case", ["match_mutable", "match_immutable", "match_stream"])
def test_timed_roles_and_cache_history(case):
    w = build(case, "smoke")
    with capture_dispatch() as seen:
        result = w.candidate()
    assert_parity(result, w.reference(), 0, 0)
    assert_parity(result, w.controls["vectorized"](), 0, 0)
    assert result["index"].shape == (BATCH_SIZE * BATCHES,)
    assert result["within_one"].sum() == 192
    cold = int(case == "match_stream")
    scans = 4 if case == "match_mutable" else 1
    assert seen[("coordinates.match_coordinates_sky", "astropy", "reference sky match")] == cold
    for k, n in [("rust", scans), ("cache", 4 - scans - cold)]:
        assert (
            seen[("coordinates.match_coordinates_sky", k, "finite unit sphere with cached KDTree")]
            == n
        )
    with capture_dispatch() as seen:
        assert_parity(result, w.candidate(), 0, 0)
    if case == "match_immutable":
        assert (
            seen[
                (
                    "coordinates.match_coordinates_sky",
                    "cache",
                    "finite unit sphere with cached KDTree",
                )
            ]
            == 4
        )


def test_reproducibility_and_budget():
    for x, y in zip(generated("smoke", 12), generated("smoke", 12), strict=True):
        np.testing.assert_array_equal(x, y)
    for tier, m in SIZES.items():
        memory, costly = estimate("match_stream", tier)
        assert memory * 2**20 > m * 140
        assert costly == (tier in ["large", "super"])
    assert estimate("match_stream", "extreme")[1]


@pytest.mark.parametrize("case", ["match_sdss", "match_sdss_stream"])
def test_untrusted_data_and_unsupported_tiers(tmp_path, case):
    bad = tmp_path / "survey.dat.gz"
    bad.write_bytes(b"wrong")
    for t, p in [("medium", None), ("medium", bad), ("large", bad)]:
        with pytest.raises(ValueError, match="complete pinned"):
            build_match(case, t, 123, p)
    with pytest.raises(ValueError):
        build("match_stream", "medium", rows=1)
    with pytest.raises(ValueError):
        build_match("match_immutable", "large", 123, bad)
