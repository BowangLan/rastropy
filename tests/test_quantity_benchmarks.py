import numpy as np
import pytest
from astropy.units import Quantity

from benchmarks.quantity_collection import QUANTITY_CASES, SURVEY, estimate
from benchmarks.run import assert_parity
from benchmarks.workloads import build
from rastropy import capture_dispatch


@pytest.mark.parametrize("case", sorted(QUANTITY_CASES.keys() - SURVEY.keys()))
def test_quantity_pipeline(case):
    work = build(case, "smoke")
    with capture_dispatch() as events:
        actual = work.candidate()
    expected = work.reference()
    control = work.controls["from_numeric_array"]()
    assert type(expected) is Quantity and expected.unit is actual.unit is control.unit
    for output in (actual, control):
        assert_parity(output, expected, 0, 0)
        assert output.value.tobytes() == expected.value.tobytes()
        assert not np.shares_memory(output, expected)
    assert events[("Quantity.stack", "rust", "scaled units")] == 1
    assert work.fixture_metadata["scope_in_clock"]
    assert work.fixture_metadata["project_votes"] == 0
    assert estimate(case, "super")[1] and not estimate(case, "medium")[1]
    with pytest.raises(ValueError, match="predefined shapes"):
        build(case, "smoke", rows=10)
    with pytest.raises(ValueError, match="cannot take a survey"):
        build(case, "smoke", sdss_dr7="missing")


@pytest.mark.parametrize("case", sorted(SURVEY))
def test_survey_gate(case, tmp_path):
    with pytest.raises(ValueError, match="complete survey"):
        build(case, "medium")
    wrong = tmp_path / "fake.gz"
    wrong.write_bytes(b"not survey data")
    with pytest.raises(ValueError, match="pinned SDSS"):
        build(case, "medium", sdss_dr7=wrong)
