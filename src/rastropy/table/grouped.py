"""Conservative segmented reducers attached only to local table containers."""

# Attribute transfer and aggregate assembly adapt astropy.table.groups.
# Copyright (c) 2011-2026, Astropy Developers
#
# All rights reserved.
#
# Redistribution and use in source and binary forms, with or without modification,
# are permitted provided that the following conditions are met:
#
# * Redistributions of source code must retain the above copyright notice, this
#   list of conditions and the following disclaimer.
# * Redistributions in binary form must reproduce the above copyright notice, this
#   list of conditions and the following disclaimer in the documentation and/or
#   other materials provided with the distribution.
# * Neither the name of the Astropy Team nor the names of its contributors may be
#   used to endorse or promote products derived from this software without
#   specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
# ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
# WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
# DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR
# ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
# (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
# LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON
# ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
# (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
# SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

import warnings
from types import FunctionType, MappingProxyType

import astropy
import numpy as np
from astropy.stats import funcs as _funcs
from astropy.stats import sigma_clipping as _clipping
from astropy.table import Column, MaskedColumn
from astropy.table.groups import TableGroups
from astropy.units import Quantity
from astropy.utils.exceptions import AstropyUserWarning

from rastropy import _native
from rastropy import stats as _stats
from rastropy._config import acceleration_enabled, record_dispatch
from rastropy.stats import _biweight

_FUNCTIONS = (
    (np.median, "median"),
    (np.std, "std"),
    (np.var, "var"),
    (np.min, "min"),
    (np.max, "max"),
    (np.mean, "mean"),
    (np.sum, "sum"),
    (np.ma.median, "ma.median"),
    (np.ma.mean, "ma.mean"),
    (np.ma.sum, "ma.sum"),
    (np.ma.min, "ma.min"),
    (np.ma.max, "ma.max"),
    (np.ma.std, "ma.std"),
    (np.ma.var, "ma.var"),
    (np.nanmedian, "nanmedian"),
    (np.nanmean, "nanmean"),
    (np.nanmin, "nanmin"),
    (np.nanmax, "nanmax"),
    (np.nanstd, "nanstd"),
    (np.nanvar, "nanvar"),
)
_EXTREMA = MappingProxyType({"nanmin": (np.nanmin, np.amin), "nanmax": (np.nanmax, np.amax)})
_BATCHED_NAN = ("nanstd", "nanvar", "nanmin", "nanmax")
_MIN_GROUPS = 128
_MAX_GROUP_ROWS = 4096
_DEFAULT_ERRORS = {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}
_F32_REFERENCE_NUMPY = "2.5.5"
_F32_REFERENCE_BUFFER = 8192
_MAD_CALLBACKS = tuple(
    (name, func, func.__code__, func.__defaults__)
    for name in ("median_absolute_deviation", "mad_std")
    for func in (vars(_funcs).get(name),)
    if type(func) is FunctionType
    and func.__globals__ is vars(_funcs)
    and func.__code__.co_name == name
)
_SIGMA_CALLBACK = _clipping.sigma_clipped_stats
_SIGMA_DEFAULTS = (None, None, 3.0, None, None, 5, "median", "std", 0, None, False)
_SIGMA_CLASSES = (_clipping.SigmaClip, _clipping.SigmaClippedStats)
_SIGMA_METHODS = tuple(
    (owner, name, fn, fn.__code__, fn.__defaults__, fn.__kwdefaults__)
    for owner, names in (
        (_clipping, ("sigma_clipped_stats",)),
        (_clipping.SigmaClip, ("__init__", "__call__", "_compute_bounds", "_sigmaclip_noaxis")),
        (_clipping.SigmaClippedStats, ("__init__", "mean", "median", "std")),
    )
    for name in names
    for fn in (vars(owner).get(name),)
    if type(fn) is FunctionType
    and fn.__globals__ is vars(_clipping)
    and fn.__code__.co_name == name
)
_NAN_STATS = (np.nanmean, np.nanmedian, np.nanstd)


def _sigma_operation(func):
    """Only unchanged callbacks with Astropy's default NumPy reducers."""
    local, code, defaults = _stats._GROUPED_SIGMA_CALLBACK
    if (
        type(func) is not FunctionType
        or (func is not _SIGMA_CALLBACK and func is not local)
        or "reduceat" in vars(func)
        or astropy.__version__ != "7.2.4"
        or np.__version__ != _F32_REFERENCE_NUMPY
        or np.getbufsize() != _F32_REFERENCE_BUFFER
        or not _native.short_stack_fp_supported()
        or vars(astropy.stats).get("sigma_clipped_stats") is not _SIGMA_CALLBACK
        or vars(_clipping).get("SigmaClip") is not _SIGMA_CLASSES[0]
        or vars(_clipping).get("SigmaClippedStats") is not _SIGMA_CLASSES[1]
        or len(_SIGMA_METHODS) != 9
    ):
        return None
    if func is local and (
        vars(_stats).get("sigma_clipped_stats") is not func
        or func.__code__ is not code
        or func.__defaults__ is not defaults
    ):
        return None
    if type(func.__defaults__) is not tuple or len(func.__defaults__) != len(_SIGMA_DEFAULTS):
        return None
    if any(type(x) is not type(y) or x != y for x, y in zip(func.__defaults__, _SIGMA_DEFAULTS)):
        return None
    for owner, name, fn, code, defaults, kw in _SIGMA_METHODS:
        if (
            vars(owner).get(name) is not fn
            or fn.__code__ is not code
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not kw
        ):
            return None
    for name, known in zip(("nanmean", "nanmedian", "nanstd"), _NAN_STATS):
        if vars(_clipping).get(name) is not known or vars(np).get(name) is not known:
            return None
    return "sigma_clipped_stats"


def _mad_operation(func):
    """Recognize only unchanged default Astropy and Rastropy MAD functions."""
    if (
        type(func) is not FunctionType
        or astropy.__version__ != "7.2.4"
        or np.__version__ != _F32_REFERENCE_NUMPY
        or np.getbufsize() != _F32_REFERENCE_BUFFER
        or np.median is not _FUNCTIONS[0][0]
        or not _native.short_stack_fp_supported()
    ):
        return None
    if len(_MAD_CALLBACKS) != 2:
        return None
    for name, known, code, defaults in _MAD_CALLBACKS:
        if (
            vars(_funcs).get(name) is not known
            or vars(astropy.stats).get(name) is not known
            or known.__code__ is not code
            or known.__defaults__ is not defaults
            or type(defaults) is not tuple
            or len(defaults) != 3
            or defaults[0] is not None
            or defaults[1] is not None
            or defaults[2] is not False
            or "reduceat" in vars(known)
        ):
            return None
    for name, known, *_ in _MAD_CALLBACKS:
        if func is known:
            return name
    # The local functions are recreated by importlib.reload. A stale alias
    # still works through Astropy, without disabling unrelated callbacks.
    for name, known, code, defaults in _stats._GROUPED_MAD_CALLBACKS:
        if (
            func is known
            and vars(_stats).get(name) is known
            and known.__code__ is code
            and known.__defaults__ is defaults
            and "reduceat" not in vars(known)
        ):
            return name
    return None


def _biweight_operation(func):
    return _biweight.operation(func, _stats)


def _partition(groups):
    from . import _uncached_row_count

    indices = groups.indices
    first = next(
        iter(object.__getattribute__(groups.parent_table, "__dict__")["columns"].values()), None
    )
    if type(first) not in (Column, MaskedColumn, Quantity):
        return None
    return _checked_partition(indices, _uncached_row_count(groups.parent_table))


def _checked_partition(indices, rows):
    if (
        type(indices) is not np.ndarray
        or indices.ndim != 1
        or indices.dtype.kind != "i"
        or indices.size < _MIN_GROUPS + 1
        or indices[0] != 0
        or indices[-1] != rows
        or not np.all(indices[1:] > indices[:-1])
    ):
        return None
    if np.max(np.diff(indices)) > _MAX_GROUP_ROWS:
        return None
    return np.require(indices, dtype=np.intp, requirements=["C", "A"])


def _plain_metadata(value, path, budget, depth=0):
    budget[0] -= 1
    if budget[0] < 0 or depth > 16:
        return False
    if type(value) in (type(None), str, bytes, bool, int, float, complex):
        return True
    if type(value) not in (dict, list, tuple) or id(value) in path:
        return False
    path = path | {id(value)}
    values = (
        (item for pair in value.items() for item in pair) if type(value) is dict else iter(value)
    )
    return all(_plain_metadata(item, path, budget, depth + 1) for item in values)


def _metadata_safe(parent):
    # Native reduction skips reference per-group slices and their deepcopy hooks.
    # Read canonical raw storage only; unknown/cyclic/custom trees use reference.
    from astropy.table.column import ColumnInfo, MaskedColumnInfo
    from astropy.units.quantity import QuantityInfo

    if not _plain_metadata(object.__getattribute__(parent, "__dict__").get("_meta"), set(), [4096]):
        return False
    for column in object.__getattribute__(parent, "__dict__")["columns"].values():
        if type(column) not in (Column, MaskedColumn, Quantity):
            return False
        raw = object.__getattribute__(column, "__dict__")
        info = raw.get("info")
        expected = (
            ColumnInfo
            if type(column) is Column
            else MaskedColumnInfo
            if type(column) is MaskedColumn
            else QuantityInfo
        )
        if info is not None and type(info) is not expected:
            return False
        # Quantity columns always use their original ColumnGroups reduction;
        # none of their slice/deepcopy work is bypassed. Preserve acceleration
        # of ordinary floating columns beside them in mixed QTables.
        if type(column) is not Quantity and not _plain_metadata(raw.get("_meta"), set(), [4096]):
            return False
    return True


def _mask_bytes(column):
    """Inspect ordinary mask storage without evaluating a subclass or filling data."""
    from astropy.table.column import BaseColumn

    raw = vars(column)
    mask = raw.get("_mask")
    if (
        astropy.__version__ != "7.2.4"
        or column.dtype.metadata is not None
        or raw.get("_baseclass") is not BaseColumn
        or raw.get("_hardmask") is not False
        or raw.get("_isfield") is not False
        or type(raw.get("indices")) is not list
        or raw["indices"]
        or type(mask) is not np.ndarray
        or mask.dtype != np.bool_
        or mask.dtype.metadata is not None
        or mask.shape != column.shape
    ):
        return None
    return np.ascontiguousarray(mask.view(np.uint8))


def _masked_batches(values, indices, flags, name, row_limit=10_000_000, group_limit=1_000_000):
    """Batch complete groups. A missing flags array means NaNs mark rejected visits."""
    groups = len(indices) - 1
    if len(values) > 32_000_000 or groups > 4_000_000:
        return None
    result = np.empty(groups, dtype=values.dtype if flags is None else np.float64)
    first = 0
    while first < groups:
        start = int(indices[first])
        # The terminal boundary itself can be exactly at the row limit.
        stop = int(indices.searchsorted(start + row_limit, side="right")) - 1
        stop = min(stop, first + group_limit)
        if stop <= first:
            return None
        end = int(indices[stop])
        local = indices[first:stop] - start
        if flags is None:
            reduce = (
                _native.segmented_nan_reduce_f32
                if values.dtype.itemsize == 4
                else _native.segmented_nan_reduce_f64
            )
            pair = reduce(values[start:end], local, name)
            block = None if pair is None else pair[0]
        else:
            block = _native.segmented_masked_reduce(
                values[start:end], local, flags[start:end], name
            )
        if block is None:
            # Astropy needs the entire input for promotions and warning order.
            return None
        result[first:stop] = block
        first = stop
    return result


def _missing_reduction(column, values, indices, operation):
    """Missing-value callbacks have distinct dtype, warning and mask rules."""
    if np.__version__ != _F32_REFERENCE_NUMPY or np.getbufsize() != _F32_REFERENCE_BUFFER:
        return None
    masked = type(column) is MaskedColumn
    if operation in ("nanmean", "nanmedian", *_BATCHED_NAN):
        # MaskedColumn is a subclass with different partition, division and
        # warning semantics. Never translate its mask into NaNs.
        if masked:
            return None
        if operation in _EXTREMA:
            callback, reducer = _EXTREMA[operation]
            if (
                astropy.__version__ != "7.2.4"
                or getattr(np, operation, None) is not callback
                or getattr(np, "a" + operation[3:], None) is not reducer
                or vars(column).get("indices")
            ):
                return None
        if operation in _BATCHED_NAN:
            if column.dtype.metadata is not None or np.geterrcall() is not None:
                return None
            # ColumnGroups gives a user-supplied reduceat priority over
            # slicing. Never bypass that hook on a NumPy dispatcher.
            if hasattr(getattr(np, operation), "reduceat"):
                return None
            if values.size > 10_000_000 or len(indices) > 1_000_001:
                return _masked_batches(values, indices, None, operation)
        reduce = (
            _native.segmented_nan_reduce_f32
            if values.dtype.itemsize == 4
            else _native.segmented_nan_reduce_f64
        )
        result = reduce(values, indices[:-1], operation)
        # With allow_all_nan=False a single empty segment delegates the
        # entire column, including warning order and any warning-as-error.
        return None if result is None else result[0]
    if masked:
        if operation == "median":
            return None
        flags = _mask_bytes(column)
        if flags is None:
            return None
    else:
        if operation in ("ma.std", "ma.var"):
            return None
        flags = np.zeros(values.size, dtype=np.uint8)
    name = operation.removeprefix("ma.")
    if name in ("mad_std", "median_absolute_deviation"):
        name = "mad"
    if masked and (values.size > 10_000_000 or len(indices) > 1_000_001):
        reduced = _masked_batches(values, indices, flags, name)
    else:
        reduced = _native.segmented_masked_reduce(values, indices[:-1], flags, name)
    if reduced is None or (masked and name in ("mean", "std", "var")):
        return reduced
    return reduced.astype(values.dtype, copy=False)


def _sigma_reduce(column, indices):
    if (
        type(column) not in (Column, MaskedColumn)
        or column.ndim != 1
        or column.dtype.metadata is not None
    ):
        return None
    kind, size = column.dtype.kind, column.dtype.itemsize
    if kind == "f" and size == 4:
        dtype, reduce = np.float32, _native.segmented_sigma_f32
    elif (kind == "f" and size == 8) or (kind in "iu" and size <= 4):
        # Every admitted integer is exactly representable. Astropy computes
        # both the bounds and the final statistics in binary64 for integers.
        dtype, reduce = np.float64, _native.segmented_sigma_f64
    else:
        return None
    values = np.require(np.asarray(column), dtype=dtype, requirements=["C", "A"])
    if type(column) is MaskedColumn:
        flags = _mask_bytes(column)
        if flags is None:
            return None
        result = reduce(values, indices, mask=flags)
    else:
        result = reduce(values, indices)
    return None if result is None else _result_column(column, result[0])


def _reduce_column(column, indices, operation):
    if operation == "sigma_clipped_stats":
        return _sigma_reduce(column, indices)
    if operation.startswith("biweight_"):
        if type(column) is not Column or column.ndim != 1:
            return None
        out = _biweight.column(np.asarray(column), indices, operation)
        return None if out is None else _result_column(column, out)
    mad = operation in ("median_absolute_deviation", "mad_std")
    if (
        type(column) not in (Column, MaskedColumn)
        or column.ndim != 1
        or column.dtype.kind != "f"
        or column.dtype.itemsize not in (4, 8)
        or (type(column) is Column and operation in ("mean", "sum"))
        or (mad and column.dtype.metadata is not None)
    ):
        return None
    if column.dtype.itemsize == 4:
        # Float32 parity depends on its own reduction tree/intermediate storage.
        # Do not widen it through the float64 kernel or silently assume a new
        # NumPy iterator configuration has the same rounding behavior.
        if np.__version__ != _F32_REFERENCE_NUMPY or np.getbufsize() != _F32_REFERENCE_BUFFER:
            return None
        dtype, reduce = np.float32, _native.segmented_reduce_f32
    else:
        dtype, reduce = np.float64, _native.segmented_reduce
    values = np.require(np.asarray(column), dtype=dtype, requirements=["C", "A"])
    if type(column) is MaskedColumn or operation.startswith(("ma.", "nan")):
        reduced = _missing_reduction(column, values, indices, operation)
    else:
        reduced = reduce(values, indices, "mad" if mad else operation)
    if reduced is None:
        return None
    if operation in _BATCHED_NAN and not reduced.flags.owndata:
        # A direct column exposes the NumPy-owned array built from the
        # reference list. Avoid leaking the native vector as its base.
        reduced = reduced.copy()
    if operation == "mad_std":
        # Match the weak Python scalar in Astropy. NumPy retains float32 for
        # a float32 MAD, including rounding the scale before multiplication.
        reduced *= 1.482602218505602
    return _result_column(column, reduced)


def _result_column(column, reduced):
    # A MaskedColumn built from the reference list ultimately has a
    # NumPy-owned data buffer. PyO3 vectors have a capsule owner. This is
    # observable on direct ColumnGroups results, before any Table copy.
    if type(column) is MaskedColumn and not reduced.flags.owndata:
        reduced = reduced.copy()
    out = column.__class__(reduced)
    # Same attribute transfer as Astropy's ColumnGroups.aggregate. The final
    # Table constructor performs the reference's column/table copying behavior.
    for attr in ("name", "unit", "format", "description", "meta"):
        try:
            setattr(out.info, attr, getattr(column.info, attr))
        except AttributeError:
            pass
    return out


def _aggregate_column(groups, func, reference, allowed_parent_types):
    """Scoped ColumnGroups path for a single default statistical callback."""
    from astropy.table.column import ColumnInfo, MaskedColumnInfo

    column = groups.parent_column
    masked = type(column) is MaskedColumn
    if (
        acceleration_enabled()
        and (type(column) is Column or masked)
        and np.geterr() == _DEFAULT_ERRORS
        and (groups.parent_table is None or type(groups.parent_table) in allowed_parent_types)
        and type(vars(column).get("info")) is (MaskedColumnInfo if masked else ColumnInfo)
        and _plain_metadata(vars(column).get("_meta"), set(), [4096])
    ):
        operation = _sigma_operation(func)
        if masked:
            operation = (
                operation
                or _mad_operation(func)
                or next(
                    (
                        name
                        for f, name in _FUNCTIONS
                        if f is func and name in ("std", "var", "ma.std", "ma.var")
                    ),
                    None,
                )
            )
        else:
            operation = (
                operation
                or _biweight_operation(func)
                or next(
                    (name for f, name in _FUNCTIONS if f is func and name in _BATCHED_NAN),
                    None,
                )
            )
        if operation is None:
            return reference(func)
        indices = _checked_partition(groups.indices, len(column))
        if indices is not None:
            out = _reduce_column(column, indices, operation)
            if out is not None:
                record_dispatch("column.groups.aggregate", "rust", operation)
                return out
    return reference(func)


def _aggregate(groups, func, reference, allowed_parent_types):
    """Shared guarded reducer; reference is the captured/bound original fallback."""
    operation = next((name for function, name in _FUNCTIONS if func is function), None)
    if operation is None and acceleration_enabled():
        operation = _mad_operation(func) or _sigma_operation(func) or _biweight_operation(func)
    if (
        not acceleration_enabled()
        or operation is None
        or np.geterr() != _DEFAULT_ERRORS
        or type(groups.parent_table) not in allowed_parent_types
        or (
            operation in ("sum", "mean")
            and not any(type(col) is MaskedColumn for col in groups.parent_table.columns.values())
        )
    ):
        record_dispatch("table.groups.aggregate", "astropy", "unsupported function/context")
        return reference(func)
    if not _metadata_safe(groups.parent_table):
        record_dispatch(
            "table.groups.aggregate", "astropy", "custom or unsupported metadata/container"
        )
        return reference(func)
    indices = _partition(groups)
    if indices is None:
        record_dispatch("table.groups.aggregate", "astropy", "small or unsupported partition")
        return reference(func)
    out_columns = []
    for column in groups.parent_table.columns.values():
        if column.info.name in groups.key_colnames:
            new_column = column.take(indices[:-1])
        else:
            try:
                # Original ColumnGroups access creates its lazy cache before
                # reduction and metadata transfer; preserve that state/stage.
                column_groups = column.info.groups
                new_column = _reduce_column(column, indices, operation)
                if new_column is None:
                    record_dispatch("table.groups.aggregate", "astropy", operation)
                    new_column = column_groups.aggregate(func)
                else:
                    record_dispatch("table.groups.aggregate", "rust", operation)
            except TypeError as error:
                warnings.warn(str(error), AstropyUserWarning)
                continue
        out_columns.append(new_column)
    return groups.parent_table.__class__(out_columns, meta=groups.parent_table.meta)


class NativeTableGroups(TableGroups):
    """TableGroups preserving reference containers around native float reducers."""

    def aggregate(self, func):
        from . import QTable, Table

        return _aggregate(self, func, super().aggregate, (Table, QTable))
