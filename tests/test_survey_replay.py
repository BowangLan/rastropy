"""Audit all 97 public-wheel searches with independent Astropy outcomes and negative controls."""

from copy import deepcopy

import pytest

from docs.benchmarks.release_replay import verify as v


@pytest.fixture(scope="module")
def run():
    return v.load(v.JOURNAL)


def test_public_wheel_against_measured_reference():
    result = v.verify()
    assert result == dict(
        stars=97, periods=1_219_725_855, native=193, fallback=[("1187117793700269952", "short")]
    )


@pytest.mark.parametrize(
    "field",
    ["script", "sha256", "native", "wheel", "inputs", "python", "astropy", "numpy", "modules"],
)
def test_detect_another_binary_host_or_data(run, field):
    header = deepcopy(run[0])
    header[field] = "changed"
    with pytest.raises(ValueError):
        v.check_header(header)


def test_check_build_and_host(run):
    header = deepcopy(run[0])
    header["build"]["fast_math"] = True
    with pytest.raises(ValueError, match="build"):
        v.check_header(header)
    with pytest.raises(ValueError, match="host"):
        v.check_header(dict(run[0], platform="Linux-arm64"))


@pytest.mark.parametrize(
    "i,key", [(0, "periods"), (32, "science"), (33, "name"), (52, "routes"), (96, "row")]
)
def test_no_dropping_or_replacing_candidates(run, i, key):
    rows = run[1]
    with pytest.raises(ValueError, match="all sources"):
        v.compare(rows[:i] + rows[i + 1 :], rows)
    other = deepcopy(rows)
    other[i][key] = None
    with pytest.raises(ValueError, match="mismatched replay"):
        v.compare(other, rows)


def test_no_reclassifying_a_delegation_or_adding_trials(run):
    rows = deepcopy(run[1])
    assert rows[52]["routes"]["short"] == v.bridge.DELEGATED
    rows[52]["routes"]["short"] = v.bridge.NATIVE
    with pytest.raises(ValueError, match="dispatch"):
        v.compare(rows, rows)
    rows = deepcopy(run[1])
    rows[0]["periods"] += 1
    with pytest.raises(ValueError, match="trial counts"):
        v.compare(rows, rows)


def test_preserve_exact_bytes_and_file_end(tmp_path):
    raw = v.JOURNAL.read_bytes()
    for bad in (raw[0:-1], b" " + raw, raw.replace(b":", b": ", 1)):
        path = tmp_path / "reformatted.jsonl"
        path.write_bytes(bad)
        with pytest.raises(ValueError, match="encoding"):
            v.load(path)
