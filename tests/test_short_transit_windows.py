"""Boundary, fallback and state comparisons for short irregular light curves."""

import warnings

import numpy as np
import pytest
from astropy import units as u
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import methods

import rastropy


def state(a):
    return type(a), a.dtype.str, a.shape, a.strides, a.flags.num, np.asarray(a).tobytes()


@pytest.mark.parametrize("n", [31, 32, 33, 63, 64, 65, 127, 128, 129, 191, 192, 193, 255, 256, 257])
@pytest.mark.parametrize("pad", [1, 10, 64])
@pytest.mark.parametrize("objective", [True, False])
def test_mixed_short_and_long_grids(n, pad, objective):
    # A single request can cross the dense/sparse boundary repeatedly.
    # Include half-way times, colliding bins and a one-ULP phase change.
    rng = np.random.default_rng(3383 + n)
    t = rng.integers(0, 600000, n).astype(float) / 1024
    t[:8] = [0, 0, 0, 1, 1, 1, np.nextafter(1.0, 0.0), np.nextafter(1.0, 2.0)]
    y = rng.normal(size=n)
    y[:6] = [1e8, 0.25, -1e8, -1e8, 1e8, 0.25]
    w = rng.choice([1.0, 2.0, 0.5], size=n)
    threshold = 8 * n
    periods = (
        np.array([32768, 32769, threshold - 1, threshold, threshold + 1, 65536, 9973, 32768]) / 1024
    )
    widths = np.array([pad, pad + 1, pad + 1, 2 * pad, 3 * pad]) / 1024
    inputs = (t, y, w, periods, widths)
    for x in inputs:
        x.setflags(write=False)
    before = list(map(state, inputs))
    original = methods.bls_impl
    args = (*inputs, pad, objective)
    expected = original(*args)
    with rastropy.accelerate_transit_search(workers=1) as scope:
        actual = methods.bls_impl(*args)
        assert (scope.accepted, scope.declined, scope.last_workers) == (
            (1, 0, 1) if n >= 32 else (0, 1, 0)
        )
    assert scope.restored and methods.bls_impl is original
    assert before == list(map(state, inputs))
    assert len(actual) == 7 and list(map(state, actual)) == list(map(state, expected))
    for i, values in enumerate(actual):
        assert not any(np.shares_memory(values, other) for other in actual[:i])


@pytest.mark.parametrize("objective", ["snr", "likelihood"])
def test_reused_public_search_mutation_errors_and_warnings(objective):
    times = np.arange(256) * 0.125 * u.day
    flux = np.ones(256) * u.mJy
    flux[::11] = 0.99 * u.mJy
    model = BoxLeastSquares(times, flux)
    power = model.power
    periods = np.linspace(7, 12, 32) * u.day
    widths = [4, 8, 16, 32] * u.minute

    def run():
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            result = power(periods, widths, objective=objective)
            first = int(result.power.argmax())
            selected = result.period[first], result.duration[first], result.transit_time[first]
            predictions = model.model(times, *selected), model.transit_mask(times, *selected)
            fields = {
                k: (str(v.unit), state(v)) if hasattr(v, "unit") else v for k, v in result.items()
            }
            result.power[0] = 42 * result.power.unit
            other = power(periods, widths, objective=objective)
            with pytest.raises(ValueError) as err:
                power(periods, [15] * u.day)
        return (
            type(result),
            list(fields.items()),
            first,
            list(map(state, predictions)),
            state(other.power),
            type(err.value),
            err.value.args,
            [(w.category, str(w.message)) for w in captured],
        )

    expected = run()
    original = methods.bls_impl
    with rastropy.accelerate_transit_search() as scope:
        assert run() == expected
        assert (scope.accepted, scope.declined) == (2, 0)
    assert scope.restored and methods.bls_impl is original
