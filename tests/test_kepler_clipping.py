"""Benchmark inputs, numerical contracts and exclusion of unsupported controls."""

import hashlib

import numpy as np
import pytest
from astropy import units as u

import rastropy as r
from benchmarks import kepler_clipping as kepler
from benchmarks.run import assert_parity
from benchmarks.workloads import build


def test_kepler_products_are_all_required(tmp_path, monkeypatch):
    assert len(kepler._PRODUCTS) == 17
    with pytest.raises(ValueError, match="--kepler-dir"):
        kepler.kepler_inputs(None)
    actual = b"example"
    sha = hashlib.sha256(actual).hexdigest()
    names = ["quarter-1.fits", "quarter-2.fits"]
    monkeypatch.setattr(kepler, "_PRODUCTS", dict.fromkeys(names, (len(actual), sha)))
    (tmp_path / names[0]).write_bytes(actual)
    path = tmp_path / names[1]
    for data, error in ((None, "wrong size"), (b"x", "wrong size"), (b"Example", "changed")):
        if data is not None:
            path.write_bytes(data)
        with pytest.raises(ValueError, match=error + ".*quarter-2"):
            kepler.kepler_inputs(tmp_path)
    path.write_bytes(actual)
    files = kepler.kepler_inputs(tmp_path)
    assert list(files) == names
    assert files[path.name] == dict(path=str(path), bytes=len(actual), sha256=sha)


@pytest.mark.parametrize("name", kepler.KEPLER_CASES)
@pytest.mark.parametrize("key", ["rows", "image_fits", "catalog_fits"])
def test_cannot_relabel_another_dataset_as_kepler(name, key):
    with pytest.raises(ValueError, match="complete 17"):
        build(name, "medium", **{key: 1})


@pytest.mark.parametrize(("name", "dtype"), [("flux_clip32", ">f4"), ("flux_clip64", "<f8")])
@pytest.mark.parametrize("backend", ["auto", "astropy"])
def test_generated_flux_is_reproducible_and_exercises_dispatch(name, dtype, backend):
    case = build(name, "medium", rows=16385)
    assert case.fixture_metadata["observations"] is False
    assert case.fixture_metadata["project_votes"] == 0
    assert case.rtol == case.atol == 0
    expected = case.reference()
    assert expected["data"].dtype == np.dtype(dtype)
    assert (
        expected["data"].unit == expected["low"].unit == expected["high"].unit == u.electron / u.s
    )
    assert expected["mask"][::701].all() and expected["mask"][::97].all()
    with r.use_backend(backend), r.capture_dispatch() as log:
        actual = case.candidate()
    assert [(op, target, count) for (op, target, _), count in log.items()] == [
        ("stats.sigma_clip", "rust" if backend == "auto" else backend, 1)
    ]
    for other in [actual, case.reference(), build(name, "medium", rows=16385).reference()]:
        assert_parity(other, expected, 0, 0)
        for k, value in other.items():
            assert np.asarray(value).tobytes() == np.asarray(expected[k]).tobytes()
