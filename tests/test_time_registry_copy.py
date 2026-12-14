"""Reproduce Astropy's save, clear and restore cycle without leaking format classes."""

import copy

import numpy as np
import pytest
from astropy.time import Time as Reference

import rastropy
from rastropy.time import Time


@pytest.mark.parametrize("snapshot", [dict, copy.copy, copy.deepcopy, lambda x: x.copy()])
def test_local_format_snapshot_is_independent_and_reversible(snapshot):
    original = dict(Reference.FORMATS)
    local = dict(Time.FORMATS)
    try:
        saved = snapshot(Time.FORMATS)
        assert saved == local
        Time.FORMATS.clear()
        assert not Reference.FORMATS and not Time.FORMATS
        assert saved == local
        Time.FORMATS.update(saved)
        assert dict(Time.FORMATS) == local
        assert dict(Reference.FORMATS) == original
        assert Time("2011-06-07").isot == "2011-06-07T00:00:00.000"
        with rastropy.capture_dispatch() as log:
            result = Time(np.datetime64("2017-01-01T00:00:00") + np.arange(256))
        assert result.jd1.size == 256
        assert log[("time.datetime64_input", "rust", "two-part Julian dates")] == int(
            np.__version__ == "2.5.5"
        )
    finally:
        Reference.FORMATS.clear()
        Reference.FORMATS.update(original)
