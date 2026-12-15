"""Native container traversal for original Astropy metadata copy sites."""

import copy
import sys
import threading
from contextvars import ContextVar
from functools import wraps

import astropy
from astropy.table import column, operations, table
from astropy.utils.metadata import core

from . import _native
from ._config import acceleration_enabled, record_dispatch

_COPY = copy.deepcopy
_KERNEL = _native.metadata_copy
_KEEP = copy._keep_alive
_DISPATCH = getattr(copy, "_deepcopy_dispatch", {})
_ATOM = getattr(copy, "_deepcopy_atomic", None)
_HANDLERS = {
    list: getattr(copy, "_deepcopy_list", None),
    dict: getattr(copy, "_deepcopy_dict", None),
    tuple: getattr(copy, "_deepcopy_tuple", None),
    **dict.fromkeys((type(None), bool, int, float, bytes, str), _ATOM),
}
_MODULES = (core, column, operations, table)
_SUPPORTED = (
    sys.implementation.name == "cpython"
    and getattr(sys, "_is_gil_enabled", lambda: True)()
    and sys.version_info[:2] in ((3, 11), (3, 12), (3, 13))
    and astropy.__version__ == "7.2.4"
    and getattr(_COPY, "__module__", None) == "copy"
    and getattr(_COPY, "__defaults__", None) == (None, [])
    and getattr(_KEEP, "__module__", None) == "copy"
    and all(getattr(f, "__module__", None) == "copy" for f in _HANDLERS.values())
)
_DEFAULTS = getattr(_COPY, "__defaults__", None)
_CALL = "metadata.deepcopy"


def _enabled():
    return (
        _SUPPORTED
        and acceleration_enabled()
        and _native.metadata_copy is _KERNEL
        and copy.deepcopy is _COPY
        and _COPY.__defaults__ is _DEFAULTS
        and copy._keep_alive is _KEEP
        and copy._deepcopy_dispatch is _DISPATCH
        and all(_DISPATCH.get(t) is f for t, f in _HANDLERS.items())
    )


class _Request:
    """Delay the metadata traversal until after the reference column copies."""

    __slots__ = ("data",)

    def __init__(self, data):
        self.data = data

    def __deepcopy__(self, memo):
        if not _enabled():
            return _COPY(self.data)
        record_dispatch(_CALL, "rust")
        # Keep the temporary request out of any user-visible memo.
        return _KERNEL(self.data, {}, copy)


def local_request(meta):
    if table.deepcopy is not _COPY or not _enabled():
        return None
    if len(meta) >= 128 or any(
        (type(v) is list or type(v) is tuple or type(v) is dict) and len(v) >= 128
        for v in meta.values()
    ):
        return _Request(meta)
    return None


class MetadataScope:
    """Temporarily route Astropy's imported deepcopy for dictionary roots."""

    def __init__(self):
        self.active = self.restored = False
        self.hits = self.fallbacks = 0
        self.token = None
        self.context = ContextVar("metadata_copy", default=None)

    def snapshot(self):
        return dict(hits=self.hits, fallbacks=self.fallbacks, restored=self.restored)

    def __enter__(self):
        if threading.current_thread() is not threading.main_thread() or self.token is not None:
            raise RuntimeError("Use a fresh metadata scope on the main thread")
        from astropy.nddata import nddata

        self.modules = (*_MODULES, nddata)
        if any(module.deepcopy is not _COPY for module in self.modules):
            raise RuntimeError("Astropy metadata copier in use or replaced")

        @wraps(_COPY)
        def deepcopy(*args, **kwargs):
            if (
                self.active
                and self.context.get() is self
                and threading.current_thread() is threading.main_thread()
                and args
                and type(args[0]) is dict
                and args[0]
            ):
                if len(args) == 1 and not kwargs and _enabled():
                    self.hits += 1
                    record_dispatch(_CALL, "rust")
                    return _KERNEL(args[0], {}, copy)
                self.fallbacks += 1
                record_dispatch(_CALL, "astropy", "outside metadata domain")
            return _COPY(*args, **kwargs)

        self.binding = deepcopy
        self.token = self.context.set(self)
        for module in self.modules:
            module.deepcopy = deepcopy
        self.active = True
        return self

    def __exit__(self, kind, value, traceback):
        if not self.active or threading.current_thread() is not threading.main_thread():
            raise RuntimeError("Inactive or foreign metadata scope")
        self.context.reset(self.token)
        self.active = False
        self.restored = True
        for module in self.modules:
            if vars(module).get("deepcopy") is self.binding:
                module.deepcopy = _COPY
            else:
                self.restored = False
        if not self.restored and kind is None:
            raise RuntimeError("Metadata copy binding replaced during scope")
