import numpy as np
import pytest

from benchmarks.coordinate_text import SIZES, build_text, estimate, fixed_digits, generated
from benchmarks.run import assert_parity
from benchmarks.workloads import build
from rastropy import capture_dispatch


def test_match_results_against_both_implementations():
    work = build("sky_names_match", "smoke")
    with capture_dispatch() as events:
        actual = work.candidate()
    truth = work.reference()
    control = work.controls["fixed_digits"]()
    assert_parity(actual, truth, 0, 0)
    assert_parity(actual, control, 0, 0)
    assert events[("coordinates.SkyCoord.__init__", "rust", "ICRS sexagesimal pairs")] == 1
    assert set(actual) == {"index", "ra_deg", "dec_deg", "distance", "within_one", "separation"}
    assert 175 < actual["within_one"].sum() < 220
    assert all(len(a) == 256 for a in actual.values())


def test_digits_signed_zero_and_nontrivial_fractions():
    a, b = fixed_digits(np.array(["J235959.99-000000.0", "J000006.53+003055.2"]))
    assert np.signbit(b[0]) and b[0] == 0
    assert a[0] == 23 + 59 / 60 + 59.99 / 3600 and b[1] == 30 / 60 + 55.2 / 3600
    assert a[1] == 6.53 / 3600


def test_seed_and_limits():
    first = generated(100, 700, 123)
    for pair in zip(first, generated(100, 700, 123), strict=True):
        np.testing.assert_array_equal(*pair)
    assert not np.array_equal(first[0], generated(100, 700, 124)[0])
    for tier, (n, m) in SIZES.items():
        memory, expensive = estimate("sky_names_match", tier)
        assert memory * 2**20 > m * 16 + n * 80
        assert expensive == (tier in ("large", "super"))
    assert estimate("sky_names_match", "extreme")[1]


@pytest.mark.parametrize("case", ["sky_names_sdss", "sky_names_galactic"])
def test_observed_requires_the_complete_survey(tmp_path, case):
    f = tmp_path / "names.gz"
    f.write_bytes(b"untrusted")
    for tier, path in [("medium", None), ("large", f), ("medium", f)]:
        with pytest.raises(ValueError):
            build_text(case, tier, 0, path)
    with pytest.raises(ValueError):
        build("sky_names_match", "medium", rows=1)
    with pytest.raises(ValueError):
        build_text("sky_names_match", "medium", 0, f)
