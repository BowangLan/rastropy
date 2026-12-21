"""Falsifiable checks for the weighted screen and the public Astropy call that reaches it."""

from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import _impl, methods

import rastropy as rt
from benchmarks.keller_bls import grid
from docs.benchmarks.bls_screen.study import TARGETS
from docs.benchmarks.eclipse_grid.worker import snapshot
from docs.benchmarks.eclipse_selection.completion import bridge
from docs.benchmarks.weighted_bls import bounds, stress
from examples import keller_population as survey
from examples.compare_bls_scores import OBJECTIVES, peak

EPOCHS = Path(__file__).resolve().parents[1] / "docs/benchmarks/keller_sample/epochs.csv"


def test_conservative_bounds():
    b = bounds.check()
    assert b["surplus"] > Fraction(1, 10**6)
    assert b["gap"] == b["left"] - b["right"] > Fraction(2, 10**4)


def test_first_sixty_four_grids():
    result = stress.stress(64)
    assert result["objectives"] == 2 and result["trials"] == 1393
    assert result["compared"] + result["no_fit"] == result["trials"]
    assert result["no_fit"] >= result["delegated"] > 0
    for invalid in (None, True, 0, -1):
        with pytest.raises(ValueError, match="positive integer"):
            stress.stress(invalid)


def compare(model, t, flux, dy, periods, widths, objective, workers=1):
    inputs = (model, t, flux, periods, widths)
    binding = (_impl.bls_impl, methods.bls_impl)
    before = snapshot(*inputs), dy.tobytes()
    args = model, t, periods, widths, objective
    original, invalid = bridge.defined(peak(*args), (*inputs[1:], dy))
    assert (snapshot(*inputs), dy.tobytes()) == before
    with rt.accelerate_transit_search(workers=workers) as route:
        result = peak(*args)
    actual, skipped = bridge.defined(result, (*inputs[1:], dy))
    assert (_impl.bls_impl, methods.bls_impl) == binding
    assert (snapshot(*inputs), dy.tobytes()) == before
    assert invalid == skipped
    assert (route.accepted, route.declined, route.restored) == (
        int(not invalid),
        int(bool(invalid)),
        True,
    )
    assert not route.last_workers if invalid else 1 <= route.last_workers <= workers
    a, i, m = original
    b, j, n = actual
    assert type(a) is type(b) and list(a) == list(b) and a.objective == b.objective == objective
    assert i == j and m.tobytes() == n.tobytes() and m.shape == n.shape
    for field in set(a) - {"objective"}:
        assert a[field].tobytes() == b[field].tobytes(), field
    return invalid


@pytest.mark.parametrize("target", TARGETS)
def test_known_sources_with_reported_uncertainties(target):
    # Use an outcome-independent subgrid here. Full-grid agreement requires
    # checking all periods, not just repeating this test for all 33 names.
    t, flux, dy = survey.read(EPOCHS, target)
    weights = 1 / dy**2
    assert weights.min() >= weights.sum() / 2**18
    assert 1 <= weights.sum() <= 2**26
    model = BoxLeastSquares(t, flux, dy=dy)
    for band in survey.BANDS:
        p, widths, _ = grid(band, 0.025)
        periods = p[np.linspace(0, len(p) - 1, 29, dtype=int)]
        periods[1:4] = [periods[0], np.nextafter(periods[0], np.inf), np.nextafter(periods[0], 0)]
        for objective in OBJECTIVES:
            compare(model, t, flux, dy, periods, widths, objective)


@pytest.mark.parametrize("objective", OBJECTIVES)
@pytest.mark.parametrize("size", [31, 32, 33, 63, 64, 65, 96])
def test_mixed_no_fit_period_forces_complete_delegation(objective, size):
    # At period 1 all samples are at the same phase. Dy varies, but
    # its inverse square is a small exact integer even on ARM64.
    t = np.arange(size, dtype=float)
    flux = (t % 3 == 0).astype(float) * -0.025
    dy = np.resize([0.5, 0.25, 1.0], size)
    model = BoxLeastSquares(t, flux, dy=dy)
    p = np.r_[np.linspace(2.21, 4.27, 18), 1.0, 2.5]
    durations = np.array([0.057, 0.2, 0.4, 0.057])
    invalid = compare(model, t, flux, dy, p, durations, objective)
    assert 18 in invalid and len(invalid) < len(p)


@pytest.mark.parametrize("objective", OBJECTIVES)
@pytest.mark.parametrize("scale", [0.01, 1.0, 15.0])
def test_weighted_period_chunks_preserve_the_first_tie(objective, scale):
    t = np.arange(64, dtype=float) / 8
    flux = np.where(t % 1 == 0, -0.03, 0.0)
    dy = np.linspace(scale, scale * 2, len(t))
    # Both sides of the 100,000-element boundary have a tied maximum.
    p = np.ones(100_001)
    widths = np.array([0.125, 0.25, 0.125, 0.5])
    model = BoxLeastSquares(t, flux, dy=dy)
    assert not compare(model, t, flux, dy, p, widths, objective, workers=2)


def test_public_failure_restores_the_original_call():
    t = np.arange(32, dtype=float)
    model = BoxLeastSquares(t, -np.cos(t), dy=np.linspace(0.1, 1, len(t)))
    before = vars(model).copy()
    binding = methods.bls_impl
    args = np.ones(32), [0.1, 0.2, 0.3, 2.0]
    with pytest.raises(ValueError) as original:
        model.power(*args)
    with pytest.raises(ValueError) as actual:
        with rt.accelerate_transit_search(workers=1) as state:
            model.power(*args)
    assert original.value.args == actual.value.args
    assert state.accepted == state.declined == 0 and state.restored
    assert binding is methods.bls_impl
    assert list(before) == list(vars(model))
    assert all(getattr(model, name) is prior for name, prior in before.items())
