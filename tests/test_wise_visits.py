"""Visit snapshots retain the actual numerical inputs of the two-band WISE example."""

import hashlib
import math

import numpy as np
import pytest

from docs.benchmarks.infrared_survey import check, convert
from docs.benchmarks.wise_platform import scores
from examples import infrared_search as survey
from examples import wise_visits


def exposures():
    p = np.array([2, 7, 9], dtype="i8")
    r = np.zeros(14, dtype=survey.FIELDS)
    r["parent"] = [7] * 3 + [2] * 11
    r["mjd"] = [4, 6, 5, 200, 201, 202, 300, 301, 302, 303, 400, 401, 402, 403]
    r["cc"], r["quality"], r["frame"], r["qi"] = b"00", b"AA", 1, 1
    r["w1"], r["w2"] = 10.0, 12.0
    r["w2"][7:10] = 13.25
    r["e1"], r["e2"] = 0.01, 0.04
    return p, r


@pytest.mark.parametrize("empty", [True, False])
def test_offline_roundtrip_empty_sources_singletons_and_duplicate_file(tmp_path, empty):
    p, r = exposures()
    if empty:
        r["qi"] = 0
    source = tmp_path / "visits.fits"
    convert.build(source, p, r)
    visits, _ = survey.prepare(p, r)
    dest = tmp_path / "saved.npz"
    checksum = wise_visits.pack(source, dest)
    assert checksum == hashlib.sha256(dest.read_bytes()).hexdigest()
    copy = wise_visits.load(dest, checksum)
    assert copy.offsets.tolist() == ([0] * 4 if empty else [0, 3, 4, 4])
    assert check.arrays(*visits) == check.arrays(*copy)
    with np.load(dest, allow_pickle=False) as saved:
        assert set(saved.files) == set(survey.Visits._fields)
    choices, _ = survey.detect(visits, survey.fit(visits))
    for mode in [False, True]:
        path = tmp_path / f"test-{mode}.csv"
        assert wise_visits.run(dest, path, expected=checksum, rust=mode) == choices
        before = path.read_bytes()
        with pytest.raises(FileExistsError):
            wise_visits.run(dest, path, rust=mode)
        assert path.read_bytes() == before
    with pytest.raises(FileExistsError):
        wise_visits.pack(source, dest)
    assert checksum == hashlib.sha256(dest.read_bytes()).hexdigest()


@pytest.mark.parametrize(
    "field,value",
    [
        ("times", np.array([2.0, 62.0, 200.0, 3.0])),
        ("times", np.array([2.0, 63.0, 59945.0, 3.0])),
        ("times", np.array([2.0, math.nan, 200.0, 3.0])),
        ("times", np.zeros(4, dtype="f4")),
        ("parents", np.array([2, 2, 9])),
        ("parents", np.array([2, 1, 9])),
        ("offsets", np.array([0, 4, 3, 4])),
        ("offsets", np.array([0, 3, 4, 5])),
        ("counts", np.array([3, 4, 3, 2])),
        ("flux", np.ones((3, 4))),
        ("errors", np.zeros((2, 4))),
        ("flux", np.full((2, 4), math.inf)),
    ],
)
def test_reject_corrupt_inputs_before_creating_output(tmp_path, field, value):
    v, _ = survey.prepare(*exposures())
    data = v._asdict()
    data[field] = value
    np.savez(tmp_path / "bad.npz", **data)
    with pytest.raises(ValueError):
        wise_visits.run(tmp_path / "bad.npz", tmp_path / "result.csv")
    assert not (tmp_path / "result.csv").exists()


def test_file_identity_before_reading_and_no_pickled_objects(tmp_path):
    target = tmp_path / "changed.npz"
    target.write_bytes(b"not an npz")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        wise_visits.load(target, expected="0" * 64)
    with target.open("wb") as f:
        np.save(f, np.ones(2))
    with pytest.raises(ValueError, match="archive"):
        wise_visits.load(target)
    np.savez(target, unknown=np.zeros(2))
    with pytest.raises(ValueError, match="fields"):
        wise_visits.load(target)
    v, _ = survey.prepare(*exposures())
    np.savez(target, **v._replace(parents=v.parents.astype(object))._asdict())
    with pytest.raises(ValueError, match="Object arrays"):
        wise_visits.load(target)


def test_replay_all_823_sources(tmp_path):
    path = scores.HERE / "visits.npz"
    stock = tmp_path / "stock.csv"
    fast = tmp_path / "fast.csv"
    a = wise_visits.run(path, stock, expected=scores.VISITS)
    b = wise_visits.run(path, fast, expected=scores.VISITS, rust=True)
    assert len(a) == 823 and a == b
    archived = scores.reconstruct.index()["flux-ubuntu-24.04-arm"]["files"]["3.12/native.csv"]
    assert (
        stock.read_bytes()
        == fast.read_bytes()
        == (scores.HERE / "records" / (archived + ".csv")).read_bytes()
    )
