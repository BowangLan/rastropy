"""Reconstruct interleaved frequencies, states and tied memberships independently."""

from copy import deepcopy

import numpy as np
import pytest

from docs.benchmarks.bls_resolution import study, verify, worker
from examples import ztf_resolution as app


@pytest.mark.parametrize("band", app.BANDS)
@pytest.mark.parametrize("slot", range(4))
@pytest.mark.parametrize("span", [0.5000833333333333, 0.0006666666666666666, 1.53125])
def test_quarter_indices_exact_including_last_frequency(band, slot, span):
    t = np.linspace(0.0, span, 32)
    reconstructed = verify.periods(band, span, slot)
    if not reconstructed.size:
        with pytest.raises(ValueError, match="span"):
            app.prepare(t, t.copy(), band, slot)
        return
    _, expected, _, _ = app.prepare(t, t.copy(), band, slot)
    np.testing.assert_array_equal(reconstructed.view("u8"), expected.view("u8"))
    idx = [0, reconstructed.size - 1]
    selected = verify.periods(band, span, slot, idx)
    np.testing.assert_array_equal(selected, expected[idx])
    with pytest.raises(ValueError, match="trial index"):
        verify.periods(band, span, slot, [reconstructed.size])


@pytest.fixture(scope="module")
def sample():
    rng = np.random.default_rng(882)
    t = np.concatenate(([0.0], np.sort(rng.uniform(0, 0.125, 123)), [0.125]))
    flux = rng.normal(0.0, 0.1, len(t))
    return t, flux


@pytest.fixture(scope="module")
def reference(sample):
    return {
        (band, slot): worker.one(*sample, band, slot, study.TARGETS[0], None)
        for band in app.BANDS
        for slot in range(4)
    }


@pytest.mark.parametrize("band", app.BANDS)
@pytest.mark.parametrize("slot", range(4))
def test_recompute_peak_in_each_slot_from_astropy(sample, reference, band, slot):
    t, y = sample
    value, clock = reference[band, slot]
    assert not value["no_fit"] and clock["route"] is None
    tied = len(value["fit"]["ties"])
    assert tied > 0
    for grids in (True, False):
        assert verify.recheck(t, y, band, slot, value, grids=grids) == (tied, 0)


@pytest.mark.parametrize(
    ("path", "bad", "match"),
    [
        (("fit", "sha256", "period"), "0" * 64, "period bytes"),
        (("fit", "state"), "0" * 64, "model and inputs"),
        (("fit", "ties", 0, "mask"), "0" * 64, "maximum membership"),
        (("fit", "ties", 0, "days"), 0.0007, "maxima periods"),
        (("fit", "candidate", "center"), 1.0, "first maximum"),
        (("fit", "widths", 0), -1.0, "duration grid"),
        (("fit", "peak"), 0.0, "peak power"),
        (("no_fit",), [123], "invalid trial"),
    ],
)
def test_corrupt_science_refused(sample, reference, path, bad, match):
    t, y = sample
    value, _ = reference["long", 1]
    mutated = deepcopy(value)
    current = mutated
    for field in path[:-1]:
        current = current[field]
    current[path[-1]] = bad
    with pytest.raises(ValueError, match=match):
        verify.recheck(t, y, "long", 1, mutated, grids=True)


def test_require_complete_partition():
    with pytest.raises(ValueError, match="targets"):
        verify.coverage([])
