"""Guarded public bridge for original-class gap masking and indexed slicing.

Only compiled code/guards are retained. Every admitted call receives fresh
FunctionType/globals/private-helper/count objects inside GapEntry.__call__.
"""

import threading

from ._timeseries_gap_entry import GapEntry

_COMPILER = None
_LOCK = threading.Lock()
_LAST_INDEX = {"route": "not_entered", "counts_delta": {}}


def _index_observation(before, after, reused):
    keys = set(before["counts"]) | set(after["counts"])
    return {
        "route": "existing_owner" if reused else "fresh_owner",
        "before": before,
        "after": after,
        "counts_delta": {k: after["counts"].get(k, 0) - before["counts"].get(k, 0) for k in keys},
        "native_acceptance_not_inferred_from_installation": True,
    }


def aggregate(original, reducer_owner, *args, **kwargs):
    global _COMPILER, _LAST_INDEX
    from . import _ephemeris

    _LAST_INDEX = {"route": "not_entered", "counts_delta": {}}
    if threading.current_thread() is not threading.main_thread():
        return original(*args, **kwargs)
    with _LOCK:
        if _COMPILER is None:
            try:
                prepared = GapEntry(_ephemeris.native, reduction_scope=reducer_owner)
            except (AssertionError, AttributeError, ImportError, OSError):
                prepared = None
            if prepared is not None and prepared.original is original:
                _COMPILER = prepared
        compiler = _COMPILER
    if compiler is None or compiler.original is not original:
        return original(*args, **kwargs)
    # Rejected inputs must reach Original without installing an index scope.
    reason = compiler._entry_guard(args, kwargs)
    if reason is not None:
        return compiler.forward_original(reason, args, kwargs)
    from . import _index_scope

    existing = _index_scope._ACTIVE
    if existing is not None:
        before = existing.snapshot()
        try:
            return compiler(*args, **kwargs)
        finally:
            _LAST_INDEX = _index_observation(before, existing.snapshot(), True)
    owner = _index_scope.accelerate_index_relabeling()
    before = owner.snapshot()
    reason_after_install = None
    body_entered = False
    try:
        with owner:
            body_entered = True
            reason_after_install = compiler._entry_guard(args, kwargs)
            if reason_after_install is None:
                result = compiler._call_admitted(args, kwargs)
    except _index_scope.ScopeError:
        if body_entered:
            raise  # Never rerun earlier original work after a body/exit failure.
        reason_after_install = "index_scope_entry_guard"
    finally:
        _LAST_INDEX = _index_observation(before, owner.snapshot(), False)
    if reason_after_install is not None:
        return compiler.forward_original(reason_after_install, args, kwargs)
    return result


def snapshot():
    if _COMPILER is None:
        gap = {"route": "not_prepared", "counts": {}, "full_state_equivalence_proven": False}
    else:
        gap = _COMPILER.snapshot()
    return {**gap, "index": _LAST_INDEX}
