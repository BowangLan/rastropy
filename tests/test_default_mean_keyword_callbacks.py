"""Unsupported keyword subclasses must not gain candidate-side callbacks."""

import numpy as np
import pytest
from astropy.timeseries import downsample

from rastropy import _timeseries_scope as scope_module


@pytest.mark.parametrize("default_mean", [False, True])
@pytest.mark.parametrize("keyword", ["array", "indices", "function"])
def test_keyword_subclass_equality_callbacks_match_original(keyword, default_mean):
    calls = []

    class Keyword(str):
        __hash__ = str.__hash__

        def __eq__(self, other):
            calls.append((str(self), str(other)))
            return str.__eq__(self, other)

    values = np.arange(256.0)
    starts = np.arange(0, 256, 2, dtype=np.intp)
    function = scope_module._DEFAULT_MEAN if default_mean else np.nanmean
    arguments = dict(array=values, indices=starts, function=function)
    value = arguments.pop(keyword)
    arguments[Keyword(keyword)] = value
    expected = scope_module._EXPECTED_ORIGINAL(**arguments)
    original_calls = list(calls)
    calls.clear()
    with scope_module.DownsamplingScope(default_mean=default_mean) as owner:
        actual = downsample.reduceat(**arguments)
    assert owner.snapshot()["counts"]["accepted"] == 0
    assert owner.snapshot()["default_mean_counts"]["accepted"] == 0
    assert calls == original_calls
    assert actual.dtype == expected.dtype and actual.tobytes() == expected.tobytes()
