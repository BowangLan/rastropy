"""The real survey must be identified and the generated shapes must be reproducible."""

import json

import pytest

import rastropy
from benchmarks.fixed_width import OBSERVED, SIZES, estimate, synthetic
from benchmarks.parity_artifacts import save_gate_outputs
from benchmarks.workloads import build


@pytest.mark.parametrize("name", ["read_fixed", "read_projected"])
def test_scaled_catalogue(name, tmp_path):
    work = build(name, "smoke")
    assert work.elements == SIZES["smoke"]
    assert work.fixture_metadata["project_votes"] == 0
    expected = work.reference()
    with rastropy.capture_dispatch() as counts:
        output = work.candidate()
        repeated = work.candidate()
    assert [(k[:2], v) for k, v in counts.items()] == [(("table.read", "rust"), 2)]
    assert list(output) == work.fixture_metadata["selected"] == list(expected)
    for key in expected:
        assert output[key].tobytes() == expected[key].tobytes() == repeated[key].tobytes()
    folder = tmp_path / "outputs"
    save_gate_outputs(folder, {"astropy": expected, "rastropy": output}, metadata={"case": name})
    results = json.loads((folder / "manifest.json").read_bytes())["outputs"]
    assert results["astropy"] == results["rastropy"]
    assert estimate(name, "super")[1]
    assert estimate(name, "huge")[0] > 4096
    with pytest.raises(ValueError):
        build(name, "huge")
    with pytest.raises(ValueError):
        build(name, "medium", rows=12)
    with pytest.raises(ValueError):
        build(name, "medium", sdss_dr7=tmp_path)


@pytest.mark.parametrize("case", list(OBSERVED))
def test_pinned_survey_required(tmp_path, case):
    wrong = tmp_path / "fake.dat.gz"
    wrong.write_bytes(b"untrusted")
    with pytest.raises(ValueError, match="pinned"):
        build(case, "medium", sdss_dr7=wrong)
    for tier, path in [("super", wrong), ("medium", None)]:
        with pytest.raises(ValueError, match="complete survey"):
            build(case, tier, sdss_dr7=path)


def test_seed_and_offsets():
    data, options = synthetic(1000, 18, True)
    assert synthetic(1000, 18, True)[0] == data != synthetic(1000, 22, True)[0]
    assert options["col_starts"] == [0, 10, 22, 34, 43, 52]
    assert {len(row) for row in data.splitlines()} == {55}
