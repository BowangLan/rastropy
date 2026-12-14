"""Mutation controls for the archived Kepler notebook reader."""

import hashlib
import json

import numpy as np
import pytest

from benchmarks import verify_transit_replay as replay


def test_array_payload_revalidation_includes_signed_zero_and_shape(tmp_path):
    folder = tmp_path / "observations"
    folder.mkdir()
    data = np.array([-0.0, 1.5])
    path = folder / "a.npy"
    np.save(path, data)
    receipt = dict(bytes=path.stat().st_size, sha256=replay.digest(path))
    files = {path.relative_to(folder): receipt}
    row = dict(
        dtype=data.dtype.str,
        shape=[2],
        payload_bytes=data.nbytes,
        payload_sha256=hashlib.sha256(data.tobytes()).hexdigest(),
        blob=dict(file="a.npy", **receipt),
    )
    cache = {}

    def check(entry):
        return replay.checked_arrays({"arrays": [entry]}, tmp_path, files, cache)

    assert check(row) == (1, 0)
    data[0] = 0.0
    for modification in (
        dict(payload_sha256=hashlib.sha256(data.tobytes()).hexdigest()),
        dict(shape=[1, 2]),
        dict(payload_bytes=0),
        dict(dtype="<i8"),
    ):
        with pytest.raises(AssertionError):
            check(row | modification)
    with pytest.raises(AssertionError):
        check(dict(shape=[2], typed_referents=["missing second value"]))


def test_portable_manifest_rejects_changes_and_cannot_replace_supervised_run(tmp_path):
    folder = tmp_path / "observations"
    folder.mkdir()
    result = dict(
        cells=[{} for _ in replay.CELLS],
        units_completed=len(replay.CELLS),
        offline_observation={"restored": True},
        source_rewritten=False,
    )
    path = folder / "result.json"
    path.write_text(json.dumps(result))
    record = dict(path=str(path), bytes=path.stat().st_size, sha256=replay.digest(path))
    terminal = tmp_path / "terminal.json"
    terminal.write_text(json.dumps(dict(portable_replay=True, returncode=0, files=[record])))
    sha = replay.digest(terminal)
    assert replay.verify(tmp_path, sha, portable=True)[0] == result
    with pytest.raises(KeyError, match="process"):
        replay.verify(tmp_path, sha)
    with pytest.raises(AssertionError):
        replay.verify(tmp_path, "0" * 64, portable=True)
    path.write_text(json.dumps(result) + " ")
    with pytest.raises(AssertionError):
        replay.verify(tmp_path, sha, portable=True)
