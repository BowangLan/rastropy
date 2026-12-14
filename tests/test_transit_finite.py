"""Check both implementations against a closed-form finite-domain example."""

import itertools
import math

import numpy as np
import pytest
from astropy.timeseries.periodograms.bls import methods

from rastropy import accelerate_transit_search


@pytest.mark.parametrize("likelihood", [True, False])
def test_all_ternary_phase_patterns(likelihood):
    # Four samples at each phase and one phase per box. The eighth group
    # repeats the first so overwriting the wrap bin changes no value.
    t = np.repeat(np.arange(8) / 8, 4)
    periods = np.ones(8)
    weight = np.ones(32)
    durations = np.array([0.125])
    expected_error = math.sqrt(1 / 4 + 1 / 28)
    reference = methods.bls_impl
    with accelerate_transit_search() as scope:
        for counts in itertools.product((0, 2, 4), repeat=7):
            groups = counts + (counts[0],)
            flux = (np.arange(4) < np.array(groups)[:, None]).astype(float).ravel()
            # The weight and uncertainty are fixed. The first group with
            # the fewest ones maximizes depth, hence both scores.
            x = min(groups)
            depth = (sum(groups) - x) / 28 - x / 4
            snr = depth / expected_error
            log_like = 2 * depth * depth
            expected = [
                log_like if likelihood else snr,
                depth,
                expected_error,
                0.125,
                (groups.index(x) + 0.5) / 8,
                snr,
                log_like,
            ]
            args = (t, flux, weight, periods, durations, 1, likelihood)
            for impl in (reference, methods.bls_impl):
                for result, value in zip(impl(*args), expected, strict=True):
                    assert result.shape == (8,) and result.dtype == np.float64
                    assert result.tobytes() == np.full(8, value).tobytes(), groups
    assert scope.restored and scope.accepted == 3**7 and scope.declined == 0
