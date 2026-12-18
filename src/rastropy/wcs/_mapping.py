"""Bounded reuse of exact celestial pixel mappings, including FK5 roundtrips."""

import hashlib
import threading
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from types import CodeType, FunctionType

import astropy
import numpy as np
from astropy import units as u
from astropy.coordinates import FK5, ICRS, SkyCoord, frame_transform_graph
from astropy.coordinates.builtin_frames.fk5 import fk5_to_fk5
from astropy.coordinates.representation import SphericalCosLatDifferential, SphericalRepresentation
from astropy.time import Time
from astropy.wcs import WCS, Wcsprm, utils
from astropy.wcs.wcsapi import fitswcs

from .. import _native
from .._config import acceleration_enabled, record_dispatch
from .._table_scope import _canonical
from . import _DEFAULT_ERR, _reuse

_ACTIVE = None
_OWNER = ContextVar("rastropy_pixel_mappings", default=None)
_DIRECT = utils.pixel_to_pixel
_CACHE = _native.WcsGridCache
_DTYPE = np.dtype("f8")
_FK5 = frame_transform_graph._graph[FK5].get(FK5)
_METHODS = (
    "all_pix2world",
    "all_world2pix",
    "_all_pix2world",
    "_all_world2pix",
    "pixel_to_world",
    "world_to_pixel",
    "pixel_to_world_values",
    "world_to_pixel_values",
    "axis_correlation_matrix",
    "world_axis_object_components",
    "world_axis_object_classes",
    "_get_components_and_classes",
    "_out_of_bounds_to_nan",
    "low_level_wcs",
    "pixel_n_dim",
    "world_n_dim",
    "pixel_bounds",
    *_reuse._HELPERS,
)
_BINDINGS = tuple(
    (owner, key, getattr(owner, key))
    for owner, keys in (
        (WCS, _METHODS),
        (
            utils,
            (
                "_pixel_to_pixel_correlation_matrix",
                "_split_matrix",
                "unbroadcast",
                "wcs_to_celestial_frame",
                "_pixel_to_world_correlation_matrix",
            ),
        ),
        (Wcsprm, ("set", "to_header", "get_cdelt")),
        (SkyCoord, ("transform_to",)),
        (np, ("broadcast_to", "broadcast_arrays", "abs", "any")),
        (_native, ("short_stack_fp_supported", "WcsGridCache")),
    )
    for key in keys
)
_CODES = tuple(
    (f, f.__code__)
    for value in (_DIRECT, fk5_to_fk5, *(v for _, _, v in _BINDINGS))
    if type(f := value.fget if type(value) is property else value) is FunctionType
)
_LAMBDAS = tuple(
    c
    for c in WCS._get_components_and_classes.__code__.co_consts
    if type(c) is CodeType and c.co_name == "<lambda>"
)[:2]


def _source(module, expected):
    try:
        return hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest() == expected
    except (TypeError, OSError):
        return False


def _standard():
    if (
        astropy.__version__ != "7.2.4"
        or np.__version__ not in ("2.4.6", "2.5.5")
        or not _source(utils, "04c350ccf67241627691f2f4a9bf86a02d066def4186015d3e510c60ca9f4f9d")
        or not _source(fitswcs, "da3a7ffc828c943b9721885449527a93e533c894b5b34309437a685b309badfb")
        or _reuse._METHODS is None
    ):
        return False
    try:
        _canonical(_DIRECT, {})
    except (AttributeError, OSError, RuntimeError):
        return False
    return _DIRECT.__globals__ is vars(utils) and len(_LAMBDAS) == 2


def _bindings_ok():
    groups = utils.WCS_FRAME_MAPPINGS
    return (
        type(groups) is list
        and len(groups) == 1
        and type(groups[0]) is list
        and len(groups[0]) == 1
        and groups[0][0] is utils._wcs_to_celestial_frame_builtin
        and frame_transform_graph._graph[ICRS].get(ICRS) is None
        and frame_transform_graph._graph[FK5].get(FK5) is _FK5
        and getattr(_FK5, "matrix_func", None) is fk5_to_fk5
        and all(getattr(obj, name, None) is v for obj, name, v in _BINDINGS)
        and all(fn.__code__ is code for fn, code in _CODES)
        and np.geterr() == _DEFAULT_ERR
        and np.geterrcall() is None
        and _reuse._FP()
    )


def _frame(w):
    # The high-level API can retain frame objects and extraction callbacks
    # across changes to a WCS. Inspect the actual frame selected by Astropy.
    components, classes = w._get_components_and_classes()
    if (
        type(classes) is not dict
        or list(classes) != ["celestial"]
        or type(components) is not list
        or len(components) != 2
    ):
        return False
    for i, part in enumerate(components):
        if (
            type(part) is not tuple
            or len(part) != 3
            or part[:2] != ("celestial", i)
            or type(part[2]) is not FunctionType
            or part[2].__code__ is not _LAMBDAS[i]
            or part[2].__globals__ is not vars(fitswcs)
            or len(part[2].__closure__ or ()) != 1
            or part[2].__closure__[0].cell_contents is not u.deg
        ):
            return False
    desc = classes["celestial"]
    if type(desc) is not tuple or len(desc) != 3 or desc[0] is not SkyCoord or desc[1] != ():
        return False
    kw = desc[2]
    if type(kw) is not dict or kw.keys() != {"frame", "unit"}:
        return False
    units = kw["unit"]
    if type(units) is not tuple or len(units) != 2 or not all(v is u.deg for v in units):
        return False
    frame = kw["frame"]
    if type(frame) not in (FK5, ICRS) or frame.has_data or frame.shape != ():
        return False
    # The public world_axis_object_classes frame can be edited in place.
    # Its representation changes SkyCoord construction independently of the
    # WCSLIB header and can make otherwise valid pairs of angles invalid.
    representation = frame.get_representation_cls(None)
    if (
        type(representation) is not dict
        or len(representation) != 2
        or representation.get("base") is not SphericalRepresentation
        or representation.get("s") is not SphericalCosLatDifferential
    ):
        return False
    if type(frame) is ICRS:
        return w.wcs.radesys == "ICRS"
    t = frame.equinox
    return (
        w.wcs.radesys == "FK5"
        and w.wcs.equinox == 2000.0
        and type(t) is Time
        and t.shape == ()
        and t.scale == "tt"
        and t.format == "jyear"
        and t.location is None
        and t.jd1 == 2451545.0
        and t.jd2 == 0.0
    )


def _ready(w):
    """Check the lazy transform and destination time state without creating it."""
    frame = w._get_components_and_classes()[1]["celestial"][2]["frame"]
    kind = type(frame)
    if (kind, kind) not in frame_transform_graph._composite_cache:
        return False
    if kind is ICRS:
        return True
    formats = vars(frame.equinox).get("cache", {}).get("format", {})
    return ("jyear", "*", "astropy") in formats


def _plane(v):
    return (
        type(v) is np.ndarray
        and v.dtype is _DTYPE
        and v.flags.aligned
        and v.flags.c_contiguous
        and 1 <= v.ndim <= 2
        and min(v.shape) > 1
        and 8192 <= v.size <= 16_777_216
    )


def _ordinary(w, local):
    return (
        (type(w) is WCS or type(w) is local)
        and type(w.wcs) is Wcsprm
        and not vars(w).keys() & set(_METHODS)
        and vars(w).get("_pixel_bounds") is None
        and w.naxis == 2
        and w.wcs.radesys in ("ICRS", "FK5")
        and not w.has_distortion
    )


def _key(a, b, x, y, checked, *, local=None):
    if not _plane(x) or not _plane(y) or x.shape != y.shape:
        return None
    return _model_key(a, b, x.ndim, x.shape[0], checked, local=local)


def _model_key(a, b, ndim, length, checked, *, local=None):
    if (
        not _bindings_ok()
        or not _ordinary(a, local)
        or not _ordinary(b, local)
        or a.wcs.radesys != b.wcs.radesys
    ):
        return None
    # Matrix inputs are copied by Astropy, so in-place origin handling
    # inside WCSLIB cannot change either caller's coordinate column.
    first = _reuse._model(a, False, 0)
    if first is None:
        return None
    second = _reuse._model(b, True, 0)
    if second is None or not _frame(a) or not _frame(b):
        return None
    return (
        bytes([checked, ndim])
        + length.to_bytes(4, "little")
        + len(first).to_bytes(4, "little")
        + first
        + second
    )


def _matrix(output, shape, n):
    # Exact shared writable base and two read-only strided views.
    if type(output) is not list or len(output) != 2:
        return None
    if not all(
        type(v) is np.ndarray and v.dtype is _DTYPE and v.shape == shape and not v.flags.writeable
        for v in output
    ):
        return None
    base = output[0].base
    if (
        type(base) is not np.ndarray
        or output[1].base is not base
        or base.shape != (n, 2)
        or base.dtype is not _DTYPE
        or not (
            base.flags.owndata
            and base.flags.c_contiguous
            and base.flags.aligned
            and base.flags.writeable
        )
    ):
        return None
    for i, view in enumerate(output):
        if (
            view.strides != base[:, i].reshape(shape).strides
            or view.ctypes.data != base.ctypes.data + 8 * i
        ):
            return None
    return base


def _views(matrix, shape):
    return [np.broadcast_to(matrix[:, i].reshape(shape), shape) for i in range(2)]


class MappingScope:
    def __init__(
        self,
        reproject,
        max_bytes,
        max_entries,
        *,
        project=False,
        workers=None,
        interpolate=False,
        bounded_roundtrip=False,
    ):
        if type(reproject) is not bool:
            raise TypeError("reproject must be a bool")
        if type(interpolate) is not bool:
            raise TypeError("interpolate must be a bool")
        if type(bounded_roundtrip) is not bool:
            raise TypeError("bounded_roundtrip must be a bool")
        self._bounded = project and reproject and bounded_roundtrip
        self.bounded_pixels = 0
        self._interpolate = project and reproject and interpolate
        self.sampled = self.sample_fallbacks = 0
        self.grid_samples = 0
        if type(max_bytes) is not int or not 0 <= max_bytes <= 2**30:
            raise ValueError("max_bytes must be an integer from 0 through 2**30")
        self._can_reuse = max_bytes != 0
        if type(max_entries) is not int or not 1 <= max_entries <= 256:
            raise ValueError("max_entries must be an integer from 1 through 256")
        if workers is not None and (type(workers) is not int or not 1 <= workers <= 8):
            raise ValueError("workers must be None or an integer between 1 and 8")
        self._workers = workers
        self.parallel = self.max_partitions = 0
        self._cache = _CACHE(max_bytes, max_entries)
        self._grid = None
        if project:
            from . import _grid

            self._grid = _grid
        self.projected = 0
        self._reproject = reproject
        self._slots = []
        self._busy = self.used = self.restored = False
        self.hits = self.misses = self.stores = self.fallbacks = self.peak_bytes = 0

    @property
    def retained_bytes(self):
        return self._cache.stats()[1]

    @property
    def evictions(self):
        return self._cache.stats()[2]

    def _wrap(self, original, checked):
        code = original.__code__

        @wraps(original)
        def transform(*args, **kwargs):
            if (
                _ACTIVE is not self
                or _OWNER.get() is not self
                or self._busy
                or threading.current_thread() is not threading.main_thread()
                or not acceleration_enabled()
            ):
                return original(*args, **kwargs)
            if (
                len(args) != 4
                or kwargs
                or original.__code__ is not code
                or any(vars(mod).get(key) is not fn for mod, key, fn, _ in self._slots)
                or (self._grid is not None and not self._grid.ready())
            ):
                self.fallbacks += 1
                return original(*args, **kwargs)
            self._busy = True
            try:
                a, b, x, y = args
                key = _key(a, b, x, y, checked)
                if key is not None:
                    xx, yy = x.reshape(-1), y.reshape(-1)
                    allowed, result = self._cache.lookup_columns(key, xx, yy)
                    label = (
                        "reproject.pixel_to_pixel_with_roundtrip"
                        if checked
                        else "wcs.pixel_to_pixel"
                    )
                    if result is not None:
                        # An equivalent fresh WCS can have cold lazy frame,
                        # transform-graph and equinox caches. Run the ordinary
                        # high-level path on two points to initialize those.
                        if not _ready(b) or (checked and not _ready(a)):
                            original(a, b, xx[:2], yy[:2])
                        self.hits += 1
                        record_dispatch(label, "rust", "repeated mapping")
                        return _views(result, x.shape)
                    if self._grid is not None:
                        count = self._grid.partitions(xx.size, self._workers)
                        bounded = [] if checked and self._bounded else None
                        result = self._grid.project(original, a, b, xx, yy, checked, count, bounded)
                        if result is not None:
                            if bounded:
                                self.bounded_pixels += sum(bounded)
                                record_dispatch(label, "rust", "bounded roundtrip")
                            self.projected += 1
                            self.parallel += int(count > 1)
                            self.max_partitions = max(self.max_partitions, count)
                            record_dispatch(label, "rust", "tiled mapping")
                            if allowed:
                                self._store(key, xx, yy, result)
                            return _views(result, x.shape)
                    if allowed:
                        output = original(*args)
                        self._store(key, xx, yy, _matrix(output, x.shape, x.size))
                        return output
                self.fallbacks += 1
                return original(*args, **kwargs)
            finally:
                self._busy = False

        return transform

    def _store(self, key, x, y, base):
        self.misses += 1
        if base is not None and self._cache.store_columns(key, x, y, base):
            self.stores += 1
            self.peak_bytes = max(self.peak_bytes, self.retained_bytes)

    def _prepare(self):
        if not _standard() or utils.pixel_to_pixel is not _DIRECT:
            return []
        locations = [(utils, "pixel_to_pixel", _DIRECT)]
        if self._reproject:
            import reproject
            from reproject import _wcs_utils as helpers
            from reproject.interpolation import _core as core

            if reproject.__version__ != "0.21.0" or not _source(
                helpers, "c5bc4106b70d7d80b27d7e7dcb811acf11c1eee9c47ecc1c4a84bf8116d04aa5"
            ):
                return []
            checked = helpers.pixel_to_pixel_with_roundtrip
            try:
                _canonical(checked, {})
            except (OSError, AttributeError, RuntimeError):
                return []
            if checked.__globals__ is not vars(helpers):
                return []
            for module in (helpers, core):
                locations.extend(
                    [
                        (module, "pixel_to_pixel", _DIRECT),
                        (module, "pixel_to_pixel_with_roundtrip", checked),
                    ]
                )
        if any(vars(m).get(k) is not f for m, k, f in locations):
            return []
        slots = [(m, k, self._wrap(f, f is not _DIRECT), f) for m, k, f in locations]
        if self._interpolate:
            from . import _sample

            original = _sample.admit(core)
            if original is not None:
                slots.append((core, "map_coordinates", self._sampler(original, _sample), original))
                if self._can_reuse and _sample.grid_admitted():
                    full = core._reproject_full
                    slots.append(
                        (
                            _sample.high,
                            "_reproject_full",
                            self._sampler(full, _sample, checked),
                            full,
                        )
                    )
        return slots

    def _sampler(self, original, sampler, checked=None):
        @wraps(original)
        def sample(*args, **kwargs):
            if (
                _ACTIVE is not self
                or _OWNER.get() is not self
                or self._busy
                or threading.current_thread() is not threading.main_thread()
                or not acceleration_enabled()
                or (checked is not None and not self.stores)
            ):
                return original(*args, **kwargs)
            self._busy = True
            try:
                if all(vars(m).get(k) is f for m, k, f, _ in self._slots):
                    if checked is None:
                        result = sampler.apply(args, kwargs)
                    else:
                        result = sampler.repeat(self, checked, args, kwargs)
                    if result is not None:
                        if checked is not None:
                            self.hits += 1
                            self.grid_samples += 1
                            record_dispatch(
                                "reproject.pixel_to_pixel_with_roundtrip",
                                "rust",
                                "repeated mapping",
                            )
                        self.sampled += 1
                        kind = "bilinear" if kwargs["order"] else "nearest"
                        record_dispatch("reproject.map_coordinates", "rust", kind)
                        return result
                if checked is None:
                    self.sample_fallbacks += 1
            finally:
                self._busy = False
            return original(*args, **kwargs)

        return sample

    def __enter__(self):
        global _ACTIVE
        if threading.current_thread() is not threading.main_thread():
            raise RuntimeError("mapping scope requires main-thread entry")
        if self.used or _ACTIVE is not None:
            raise RuntimeError("mapping scope already used or active")
        self._slots = self._prepare()
        self.used = True
        self._token = _OWNER.set(self)
        _ACTIVE = self
        try:
            for mod, key, wrapper, _ in self._slots:
                setattr(mod, key, wrapper)
        except BaseException:
            self._restore()
            raise
        return self

    def _restore(self):
        global _ACTIVE
        _OWNER.reset(self._token)
        del self._token
        _ACTIVE = None
        self._cache.clear()
        self.restored = True
        for mod, key, wrapper, original in self._slots:
            if vars(mod).get(key) is wrapper:
                setattr(mod, key, original)
            else:
                self.restored = False
        self._slots.clear()

    def __exit__(self, kind, value, tb):
        if _ACTIVE is not self or threading.current_thread() is not threading.main_thread():
            raise RuntimeError("inactive or foreign mapping scope")
        self._restore()
        if not self.restored and kind is None:
            raise RuntimeError("refusing to overwrite a replacement mapping")
        return False
