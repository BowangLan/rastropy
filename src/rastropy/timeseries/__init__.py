"""Original time-series classes with guarded Rust gap, index and reduction helpers."""

import functools as _functools
import threading as _threading

import astropy.timeseries as _reference
import numpy as _np
from astropy.timeseries import *  # noqa: F403

from rastropy._compat import bind_local_exports as _bind_exports
from rastropy._compat import cache_loaded_aliases as _cache_aliases
from rastropy._config import acceleration_enabled as _enabled
from rastropy._config import record_dispatch as _record

_cache_aliases(_reference)
__all__ = [name for name in dir(_reference) if not name.startswith("_")]
_ORIGINAL = _reference.aggregate_downsample
_REDUCERS = (None, _np.nanmean, _np.nanmedian, _np.nanstd, _np.nanvar)


@_functools.wraps(_ORIGINAL)
def aggregate_downsample(*args, **kwargs):
    """Keep original time bins and output classes; accelerate admitted helpers."""
    current = _reference.aggregate_downsample
    if (
        current is not _ORIGINAL
        or not _enabled()
        or _threading.current_thread() is not _threading.main_thread()
        or not any(kwargs.get("aggregate_func") is value for value in _REDUCERS)
    ):
        _record("timeseries.aggregate_downsample", "astropy", "reference entry")
        return current(*args, **kwargs)

    from rastropy import _timeseries_gap as _gap
    from rastropy import _timeseries_scope as _scope

    # An explicit scope already owns the shared helper. Its context/thread
    # guard decides admission, including calls from a different async context.
    if _scope._ACTIVE is not None:
        return _gap.aggregate(_ORIGINAL, _scope, *args, **kwargs)
    if kwargs.get("aggregate_func") is None:
        result = _gap.aggregate(_ORIGINAL, _scope, *args, **kwargs)
        accepted = 0
    else:
        with _scope.accelerate_downsampling() as scope:
            result = _gap.aggregate(_ORIGINAL, _scope, *args, **kwargs)
        accepted = scope.counts.get("accepted", 0)
    whole = _gap.snapshot()
    accepted += whole.get("counts", {}).get("accepted_gap_blocks", 0)
    accepted += whole.get("index", {}).get("counts_delta", {}).get("accepted", 0)
    _record(
        "timeseries.aggregate_downsample",
        "rust" if accepted else "astropy",
        "original time/bin/output operations with guarded gap/index/reduction helpers",
    )
    return result


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))


_bind_exports(__name__, "downsample", ("aggregate_downsample",))
