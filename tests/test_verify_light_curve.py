"""Exercise the standalone comparison on the installed wheel or source build."""

import json
import subprocess
import sys

import numpy as np
import pytest

from examples import verify_light_curve as verify


def observations():
    t = np.arange(128, dtype=float) * 0.078125
    return dict(t=t, y=np.where(t % 2 < 0.25, -1.0, 0.0), dy=np.where(t < 5, 0.25, 0.5))


def trials(count=65):
    return dict(periods=np.linspace(1.5, 2.5, count), durations=np.array([0.125, 0.25]))


def test_standalone_blocks_keeps_observations_local(tmp_path):
    path = tmp_path / "private-star.npz"
    np.savez(path, **observations())
    before = path.read_bytes()
    result = subprocess.run(
        [sys.executable, verify.__file__, "blocks", str(path), "--p0", "0.04"],
        text=True,
        capture_output=True,
        check=True,
        cwd=tmp_path,
        timeout=60,
    )
    record = json.loads(result.stdout)
    assert record["status"] == "matched" and record["backend"] == "rust"
    assert record["p0"] == 0.04 and record["fields"] == ["edges"]
    assert len(record["native_sha256"]) == 64
    assert "private-star" not in result.stdout and "0.078125" not in result.stdout
    assert path.read_bytes() == before


@pytest.mark.parametrize("weighted", [False, True])
def test_full_periodogram_and_short_fallback(tmp_path, capsys, weighted):
    path = tmp_path / "bls.npz"
    arrays = observations()
    if not weighted:
        del arrays["dy"]
    objective = "snr" if weighted else "likelihood"
    for n, status, code in [(65, "matched", 0), (7, "fallback", 3)]:
        np.savez(path, **arrays, **trials(n))
        assert verify.main(["bls", str(path), "--objective", objective]) == code
        record = json.loads(capsys.readouterr().out)
        assert record["status"] == status and record["length"] == n
        assert record["weighted"] is weighted and record["objective"] == objective
        assert set(record["fields"]) == {
            "power",
            "period",
            "depth",
            "depth_err",
            "duration",
            "transit_time",
            "depth_snr",
            "log_likelihood",
        }


def test_forced_reference_is_never_a_rust_match(tmp_path, capsys, monkeypatch):
    path = tmp_path / "curve.npz"
    np.savez(path, **observations())
    monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    assert verify.main(["blocks", str(path)]) == 3
    record = json.loads(capsys.readouterr().out)
    assert record["backend"] == "astropy" and record["status"] == "fallback"


def test_single_changed_bit_away_from_peak_fails(tmp_path, capsys, monkeypatch):
    path = tmp_path / "curve.npz"
    np.savez(path, **observations(), **trials())
    fit = verify.fit

    def changed(args, arrays, accelerated):
        result = fit(args, arrays, accelerated)
        if accelerated:
            result.depth_err.view(np.uint64)[2] ^= np.uint64(1)
        return result

    monkeypatch.setattr(verify, "fit", changed)
    assert verify.main(["bls", str(path)]) == 1
    record = json.loads(capsys.readouterr().out)
    assert record["status"] == "mismatch"
    assert record["field"] == "depth_err" and record["index"] == 2


def test_no_fit_stops_before_unspecified_fields():
    result = {"power": np.array([-np.inf, 1.0])}  # Access to any other field would raise.
    assert verify.compare(result, result, verify.BLS_FIELDS)["status"] == "inconclusive"


@pytest.mark.parametrize(
    "change",
    [
        dict(dy=np.zeros(128)),
        dict(t=np.ones(128)),
        dict(y=np.ones(127)),
        dict(y=np.full(128, np.nan)),
        dict(y=np.ones(128, dtype=object)),
        dict(t=np.arange(128)),
        dict(unused=np.ones(128)),
    ],
)
def test_rejects_ambiguous_or_invalid_observations(tmp_path, change):
    path = tmp_path / "curve.npz"
    np.savez(path, **(observations() | change))
    with pytest.raises(SystemExit) as error:
        verify.main(["blocks", str(path)])
    assert error.value.code == 2


def test_missing_dispatch_cannot_pass_on_equal_arrays(tmp_path, capsys, monkeypatch):
    path = tmp_path / "curve.npz"
    np.savez(path, **observations())
    original = verify.fit

    def always_reference(args, arrays, accelerated):
        return original(args, arrays, False)

    monkeypatch.setattr(verify, "fit", always_reference)
    assert verify.main(["blocks", str(path)]) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out)["status"] == "error"
    assert "missing or ambiguous dispatch" in captured.err
