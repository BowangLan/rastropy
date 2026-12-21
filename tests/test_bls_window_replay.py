"""A fitted phase bin and the strict public transit mask can disagree at a boundary."""

import platform

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import methods

import rastropy as rt
from docs.benchmarks.keller_sample.verify import read
from docs.benchmarks.weighted_bls import audit, study
from examples.compare_bls_scores import peak
from examples.keller_population import candidate


@pytest.mark.parametrize("score", study.OBJECTIVES)
@pytest.mark.parametrize("measured", [False, True])
def test_left_edge_is_fitted_but_not_in_the_public_mask(score, measured):
    t = np.arange(32) / 32
    x = np.where(t < 5 / 32, -1.0, 0.0)
    e = np.where(np.arange(32) % 2, 2.0, 1.0) if measured else None
    model = BoxLeastSquares(t, x, dy=e)
    periods = np.ones(8)
    durations = np.arange(5, 9) / 32
    before = methods.bls_impl
    raw = peak(model, t, periods, durations, score, 5)
    with rt.accelerate_transit_search() as scope:
        fast = peak(model, t, periods, durations, score, 5)
    assert (scope.accepted, scope.declined, scope.restored) == (1, 0, True)
    assert methods.bls_impl is before
    assert raw[1] == fast[1] == 0
    expected = audit.replay(t, x, e, 1.0, durations, score, 5)
    assert expected["binned"] == expected["bins"] == 5 and expected["in_transit"] == 4
    assert expected["bins_only"] == 1 and expected["mask_only"] == 0
    assert expected["start"] == 0 and expected["center"] == 5 / 64
    assert expected["inside_weight"] == (3.5 if measured else 5.0)
    assert expected["mask_weight"] == (2.5 if measured else 4.0)
    assert not expected["residual"] and expected["duplicated"] == 0
    assert not candidate(raw)["accepted"] and not candidate(fast)["accepted"]
    for result, _, mask in (raw, fast):
        assert np.flatnonzero(mask).tolist() == [1, 2, 3, 4]
        assert list(result.transit_time) == [5 / 64] * 8
        assert list(result.duration) == [5 / 32] * 8
        for key in ("power", "depth", "depth_err", "depth_snr", "log_likelihood"):
            assert result[key].tobytes() == np.full(8, expected[key]).tobytes()


@pytest.mark.parametrize("objective", study.OBJECTIVES)
def test_replay_does_not_invent_an_eligible_window(objective):
    t = np.arange(32, dtype=float)
    x = np.ones(32)
    assert audit.replay(t, x, None, 1.0, [5 / 32], objective, 5) is None
    with pytest.raises(ValueError, match="relative times"):
        audit.replay(t + 1, x, None, 1.0, [5 / 32], objective, 5)


@pytest.mark.skipif(platform.machine() != "x86_64", reason="historical Linux x86-64 arithmetic")
def test_reconstruct_both_period_bands_of_33_known_binaries():
    observed = {}
    mismatch = []
    for index in range(33):
        series, _ = study.prepare(index, False)
        result = read(index)["science"]
        for key, band in result["bands"].items():
            box = audit.check(series, band, False)
            assert not box["residual"] and not box["duplicated"]
            assert float(box["binned"]) == box["inside_weight"]
            if box["bins_only"] or box["mask_only"]:
                mismatch.append((index, key))
                if key == result["decision"]["selected"]:
                    observed[result["name"]] = (box["binned"], box["in_transit"])
                    if result["name"] == "J2029+1534":
                        assert box["mask_only_indices"] == [91]
                        step = min(band["widths"]) / band["oversample"]
                        p = box["days"]
                        phase = series.time[91] - p * np.floor(series.time[91] / p)
                        wrap = int(np.ceil(p / step))
                        assert 1 + int(phase / step) == wrap == 202
                        assert (p - phase) * 86400 == pytest.approx(0.53489, abs=1e-6)
                        assert box["overwritten"] == 1
                    else:
                        assert box["bins_only_indices"] == [0]
                        assert box["center"] == box["duration"] / 2
                    assert box["duration"] > 0.5 * box["days"]
                    assert not band["candidate"]["accepted"]
    assert len(mismatch) == 12
    assert observed == {
        "J1513+7037": (347, 346),
        "J0538+1953": (184, 183),
        "J1749+0924": (220, 219),
        "J2029+1534": (143, 144),
    }


def test_replay_rejects_one_ulp_error_before_reporting_diagnostics():
    series, _ = study.prepare(0, False)
    band = read(0)["science"]["bands"]["short"]
    bad = band["candidate"].copy()
    bad["depth"] = float(np.nextafter(bad["depth"], np.inf))
    with pytest.raises(ValueError, match="replay depth"):
        audit.check(series, band | {"candidate": bad}, False)
