"""Regression cases for the catalogue measurements and stored outputs."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

import rastropy as r
from benchmarks.parity_artifacts import save_gate_outputs
from benchmarks.run import _estimate, assert_parity
from benchmarks.sky_search import OBSERVED, SCALED, SDSS_SHA, SIZES, read_observed
from benchmarks.workloads import build


@pytest.mark.parametrize("case", list(SCALED))
def test_scaled_query_output_and_saved_types(case, tmp_path):
    workload = build(case, "smoke")
    assert workload.elements == SIZES["smoke"][0]
    assert workload.fixture_metadata["original_cached_tree"]
    assert workload.fixture_metadata["project_votes"] == 0
    ref = workload.reference()
    with r.capture_dispatch() as log:
        first = workload.candidate()
        second = workload.candidate()
    assert len(first["first"]) > 0
    assert sum(count for (_, route, _), count in log.items() if route == "rust") == 2
    for output in (first, second):
        assert_parity(output, ref, 0.0, 0.0)
        for k, x in ref.items():
            assert type(output[k]) is type(x)
            assert np.asarray(output[k]).tobytes() == np.asarray(x).tobytes()
    reference = workload.reference()
    with r.use_backend("astropy"), r.capture_dispatch() as log:
        assert_parity(workload.candidate(), reference, 0.0, 0.0)
    assert all(route == "astropy" for _, route, _ in log)
    folder = tmp_path / "gate"
    save_gate_outputs(folder, {"astropy": ref, "rastropy": first}, metadata={"case": case})
    manifest = json.loads((folder / "manifest.json").read_bytes())
    assert manifest["outputs"]["astropy"] == manifest["outputs"]["rastropy"]
    observed = manifest["outputs"]["astropy"]["items"]
    assert observed["angle"]["class"] == "astropy.coordinates.angles.core.Angle"
    assert observed["angle"]["unit"] == "deg"
    if case == "space_variable":
        assert observed["physical"]["class"] == "astropy.coordinates.distances.Distance"
        assert observed["physical"]["unit"] == "kpc"
    for k, item in observed.items():
        path = folder / manifest["blobs"][item["blob"]]["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == item["blob"]
        assert np.load(path, allow_pickle=False).tobytes() == np.asarray(first[k]).tobytes()
    assert _estimate(case, "super")[1] and _estimate(case, "super")[0] > 3000
    assert _estimate(case, "huge")[0] > 1e8
    with pytest.raises(ValueError):
        build(case, "medium", rows=17)
    with pytest.raises(ValueError):
        build(case, "huge")


@pytest.mark.parametrize("case", list(OBSERVED))
def test_observed_rejects_missing_or_replaced_data(case, tmp_path):
    with pytest.raises(ValueError, match="sdss-dr7"):
        build(case, "medium")
    source = tmp_path / "foreign.dat.gz"
    source.write_bytes(b"not an SDSS catalogue")
    with pytest.raises(ValueError, match="pinned"):
        build(case, "medium", sdss_dr7=source)
    with pytest.raises(ValueError, match="tier medium"):
        build(case, "large", sdss_dr7=source)


def test_sdss_extraction_against_published_fixed_width_fields():
    import gzip
    import os

    path = (
        Path(__file__).resolve().parents[1]
        / "docs/benchmarks/development210/inputs/sdss-dr7qso.dat.gz"
    )
    if "RASTROPY_BENCHMARK_SDSS_DR7" in os.environ:
        path = Path(os.environ["RASTROPY_BENCHMARK_SDSS_DR7"])
    elif not path.exists():
        pytest.skip("Set RASTROPY_BENCHMARK_SDSS_DR7 to the original DR7 quasar catalog")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == SDSS_SHA
    ra, dec, z, radius = read_observed(path)
    assert len(z) == 105783 and np.all(np.isfinite(radius.value))
    with gzip.open(path) as stream:
        for _ in range(80):
            next(stream)
        coords = np.array(
            [(float(row[18:29]), float(row[29:40]), float(row[40:47])) for row in stream]
        )
    np.testing.assert_array_equal(np.column_stack((ra, dec, z)), coords)
