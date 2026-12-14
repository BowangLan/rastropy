"""Boundary sweeps for both BLS objectives and the public scope."""

import numpy as np
import pytest
from astropy.timeseries.periodograms.bls import methods

from rastropy import _native, accelerate_transit_search


def check_bytes(args):
    for likelihood in [False, True]:
        check_objective(args, likelihood)


def check_objective(args, likelihood):
    expected = methods.bls_impl(*args, likelihood)
    with accelerate_transit_search() as scope:
        actual = methods.bls_impl(*args, likelihood)
    assert scope.accepted == 1 and scope.declined == 0 and scope.restored
    assert len(actual) == len(expected) == 7
    for a, b in zip(actual, expected, strict=True):
        assert type(a) is type(b) is np.ndarray
        assert (a.shape, a.strides, a.dtype) == (b.shape, b.strides, b.dtype)
        assert a.tobytes() == b.tobytes()


@pytest.mark.parametrize("oversample", range(1, 65))
def test_phase_neighbors_and_odd_vector_tails(oversample):
    rng = np.random.default_rng(20261212 + oversample)
    period = 2.0
    d = np.array([0.0625, 0.125, 0.25, 0.125])
    step = d.min() / oversample
    edges = np.arange(1, 28) * step + period * rng.integers(0, 400, 27)
    t = np.r_[0.0, np.nextafter(edges, 0), edges, np.nextafter(edges, np.inf)]
    t = np.r_[t, rng.uniform(0, 60, 50 + oversample % 4)]
    rng.shuffle(t)
    y = rng.normal(size=t.shape)
    weights = rng.uniform(0.125, 8, len(t))
    periods = np.r_[
        period, np.nextafter(period, 0), np.nextafter(period, np.inf), rng.uniform(0.5, 2.5, 5)
    ]
    check_bytes([t, y, weights, periods, d, oversample])


@pytest.mark.parametrize("duration", [1e-6, 1.0, 1e6])
@pytest.mark.parametrize("amplitude", [0.0, 1.0, 1e30])
@pytest.mark.parametrize("weight", [1.0, 1e30])
def test_closed_magnitude_bounds_and_maximum_duration_count(duration, amplitude, weight):
    t = np.arange(128) * (duration / 32)
    t[-1] = 1e7
    y = np.where(t < duration, -amplitude, amplitude)
    weights = np.full_like(t, weight)
    periods = np.linspace(2 * duration, 4 * duration, 8)
    d = np.full(32, duration)
    check_bytes([t, y, weights, periods, d, 10])


def test_unsupported_magnitudes_and_no_valid_model_are_declined():
    t = np.arange(32) / 32
    y = np.zeros(32)
    weights = np.ones(32)
    periods = np.linspace(2.0, 4.0, 8)
    width = np.array([0.25])
    normal = [t, y, weights, periods, width, 10]
    assert _native.bls_likelihood(*normal) is not None
    for index, value in (
        (0, np.zeros(32)),
        (0, np.r_[t[:-1], np.nextafter(1e7, np.inf)]),
        (1, np.full(32, np.nextafter(1e30, np.inf))),
        (2, np.full(32, np.nextafter(1e-20, 0))),
        (2, np.full(32, np.nextafter(1e30, np.inf))),
        (2, np.full(32, 1e-20)),  # Valid weights but no valid combined in-transit weight.
        (3, np.full(8, width[0])),
        (3, np.full(8, np.nextafter(25000.0, np.inf))),
        (4, np.full(33, width[0])),
        (4, np.array([np.nextafter(1e-6, 0)])),
        (5, 65),
    ):
        args = normal.copy()
        args[index] = value
        assert _native.bls_likelihood(*args) is None
