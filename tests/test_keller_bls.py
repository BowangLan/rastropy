"""Check the eclipse search conventions without repeating the long timing runs."""

import hashlib
import json
import runpy
from pathlib import Path

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares

from benchmarks.keller_bls import grid, j1637_curve, run

STUDY = Path(__file__).resolve().parents[1] / "docs" / "benchmarks" / "keller-bls"


@pytest.mark.parametrize(
    "band, limits, n, widths, ceiling",
    [("short", (0.004, 0.01), 3001, 8, 0.003), ("long", (0.01, 0.1), 18001, 13, 0.008)],
)
def test_frequency_and_duration_grids(band, limits, n, widths, ceiling):
    periods, durations, df = grid(band, 1.0)
    assert len(periods) == n
    assert (periods[-1], periods[0]) == limits
    assert df == 0.0005 / limits[1]
    np.testing.assert_allclose(np.diff(1 / periods), df, rtol=1e-10)
    assert len(durations) == widths
    assert durations[0] == 0.0005
    np.testing.assert_allclose(np.diff(np.log10(durations)), 0.1)
    assert durations[-1] <= ceiling < durations[-1] * 10**0.1


def test_target_photometry():
    times, values = j1637_curve(STUDY / "j1637.csv")
    assert len(times) == len(values) == 837
    assert np.all(np.diff(times) > 0)
    assert 363 < times[-1] < 364
    assert np.isfinite(values).all()


def test_published_pairs():
    report = runpy.run_path(str(STUDY / "verify.py"))["report"]
    assert report(STUDY) in (STUDY / "README.md").read_text()


def test_j1637_tied_peak():
    # A two-period stock Astropy rerun explains the first-index miss.
    record = json.loads((STUDY / "rust-j1637.json").read_text())
    t, y = j1637_curve(STUDY / "j1637.csv")
    assert hashlib.sha256(np.stack([t, y])).hexdigest() == record["input_sha256"]
    model = BoxLeastSquares(t, y)
    df = record["spacing_per_day"]
    periods = 1 / (10 + (record["best_index"] + np.arange(2)) * df)
    fits = model.power(periods, record["durations_days"])
    assert fits.power[0] == fits.power[1]
    error = abs(1 / periods - 1 / record["published_days"]) / df
    assert error[0] > 1 > error[1]
    for i in range(2):
        mask = model.transit_mask(t, periods[i], fits.duration[i], fits.transit_time[i])
        assert mask.sum() == 15
        assert hashlib.sha256(mask).hexdigest() == record["sha256"]["mask"]


def test_smoke_pair_detects_changed_result(tmp_path):
    verify = runpy.run_path(str(STUDY / "verify.py"))["verify"]
    for backend in ("astropy", "rust"):
        result = run(backend, "short", 1, 421)
        (tmp_path / f"{backend}-short.json").write_text(json.dumps(result))
    verify(tmp_path, "short")
    result["sha256"]["depth"] = "0" * 64
    (tmp_path / "rust-short.json").write_text(json.dumps(result))
    with pytest.raises(ValueError, match="sha256"):
        verify(tmp_path, "short")
