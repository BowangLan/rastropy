"""Astropy tables with guarded native indexing for catalog keys.

Containers, column metadata and masks remain Astropy's. Rust computes stable
integer grouping and guarded join indexers. Unsupported operations use Astropy
directly; see ``docs/table.md`` for the compatibility contract.
"""

# The result construction below adapts astropy.table.operations._join.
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

from functools import wraps as _wraps

import astropy as _astropy_package
import astropy.table as _astropy
import astropy.table.operations as _operations
import numpy as np
from astropy.table import *  # noqa: F403
from astropy.table.column import ColumnInfo as _ColumnInfo
from astropy.table.column import MaskedColumnInfo as _MaskedColumnInfo
from astropy.table.groups import TableGroups as _TableGroups
from astropy.units.quantity import QuantityInfo as _QuantityInfo

from rastropy import _native
from rastropy._compat import bind_local_exports as _bind_exports
from rastropy._compat import cache_loaded_aliases as _cache_loaded_aliases
from rastropy._config import acceleration_enabled, record_dispatch

from . import _lookup, _order, _rows, _sort
from ._ecsv import write as _write
from ._fixed_width import read as _read
from ._horizontal import hstack as hstack
from ._stack import vstack as vstack
from .grouped import NativeTableGroups as _NativeTableGroups

_cache_loaded_aliases(_astropy)
# wraps keeps the signature and original for introspection. Publish the
# wrapper at its actual public import path for pickle and spawned workers.
hstack.__module__ = vstack.__module__ = __name__
__all__ = list(_astropy.__all__)
_MIN_GROUP_ROWS = 4096
_MIN_JOIN_ROWS = 8192
_MAX_RANKED_SIDE_ROWS = (1 << 31) - 1
_REFERENCE_TABLE = _astropy.Table
_TABLE_COPY = _REFERENCE_TABLE.copy
_TABLE_INIT = _REFERENCE_TABLE.__init__
_REFERENCE_QTABLE = _astropy.QTable
_REFERENCE_GROUP_BY = _astropy.Table.group_by
_REFERENCE_UNIQUE = _astropy.unique
_REFERENCE_JOIN = _astropy.join


def __getattr__(name):
    return getattr(_astropy, name)


def _uncached_row_count(table):
    """Read canonical column storage without Table.__len__ cache mutation.

    Eligibility precedes named-key metadata preparation. Reference Table.__len__
    can create _first_colname; doing that early is visible to copy callbacks.
    This helper is used only after ordinary table/column guards have passed.
    """
    columns = object.__getattribute__(table, "__dict__")["columns"]
    first = next(iter(columns.values()), None)
    return 0 if first is None else np.ndarray.__len__(first)


def _supported_table(table):
    if type(table) not in (Table, QTable, _REFERENCE_TABLE, _REFERENCE_QTABLE):
        return False
    # Payload columns are selected/constructed by Astropy. Keep custom mixin
    # dispatch and custom Column subclasses entirely on the reference path.
    from astropy.units import Quantity

    for column in table.columns.values():
        if type(column) is _astropy.Column:
            expected_info = _ColumnInfo
        elif type(column) is _astropy.MaskedColumn:
            expected_info = _MaskedColumnInfo
        elif type(column) is Quantity:
            expected_info = _QuantityInfo
        else:
            return False
        # Read cached state without invoking an unknown info getter. In
        # particular table.indices would otherwise evaluate column.info first.
        # Reflectively replaced info can override the reference's sort arrays.
        stored_info = dict.get(object.__getattribute__(column, "__dict__"), "info")
        if stored_info is not None and type(stored_info) is not expected_info:
            return False
    if len(table.indices):
        return False
    return True


def _single_key(table, keys):
    if type(keys) is str:
        key = keys
    elif type(keys) in (list, tuple) and len(keys) == 1 and type(keys[0]) is str:
        key = keys[0]
    else:
        return None
    if key not in table.colnames:
        return None
    column = table[key]
    if (
        type(column) not in (_astropy.Column, _astropy.MaskedColumn)
        or column.ndim != 1
        or column.dtype.kind != "i"
        or column.dtype.itemsize != 8
    ):
        return None
    if isinstance(column, _astropy.MaskedColumn) and np.any(column.mask):
        return None
    return key


def _native_keys(table, key):
    # np.require converts endian/layout and protects Rust's aligned slice API.
    return np.require(np.asarray(table[key]), dtype=np.int64, requirements=["C", "A"])


def _integer_group_keys(table, keys):
    if type(keys) is str:
        names = [keys]
    elif type(keys) in (list, tuple):
        names = list(keys)
    else:
        return None
    if not 1 <= len(names) <= 8 or any(type(name) is not str for name in names):
        return None
    if len(set(names)) != len(names):
        return None
    for name in names:
        if name not in table.colnames:
            return None
        column = table[name]
        if (
            type(column) not in (_astropy.Column, _astropy.MaskedColumn)
            or column.ndim != 1
            or column.dtype.kind not in "biu"
            or column.dtype.itemsize not in (1, 2, 4, 8)
            or (isinstance(column, _astropy.MaskedColumn) and np.any(column.mask))
        ):
            return None
    return names


def _encoded_group_keys(table, names):
    # Column-major keys in a C array: each row is one complete key column.
    # Signed casts sign-extend modulo 2**64, then flipping bit 63 maps signed
    # order monotonically to uint64 order. Unsigned and bool need no transform.
    # No integer, including uint64 extrema, passes through a float conversion.
    encoded = np.empty((len(names), _uncached_row_count(table)), dtype=np.uint64)
    for word, name in zip(encoded, names):
        column = table[name]
        np.copyto(word, np.asarray(column), casting="unsafe")
        if column.dtype.kind == "i":
            np.bitwise_xor(word, np.uint64(1 << 63), out=word)
    return encoded


def _direct_plan(table, keys):
    """Describe stable runs or individual rows for a single output copy."""
    from .grouped import _mask_bytes, _metadata_safe

    if (
        table.masked
        or _astropy_package.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or _uncached_row_count(table) > 32_000_000
        or not _metadata_safe(table)
    ):
        return None
    for name, col in table.columns.items():
        if type(col) is _astropy.MaskedColumn:
            if (
                name in keys
                or col.ndim != 1
                or _mask_bytes(col) is None
                or not vars(col)["_mask"].flags.c_contiguous
            ):
                return None
        elif type(col) is not _astropy.Column:
            return None
        if (
            col.dtype.kind not in "iufc"
            or col.dtype.metadata is not None
            or col.dtype.itemsize > (16 if col.dtype.kind == "c" else 8)
            or not col.flags.c_contiguous
            or not 1 <= col.nbytes // len(col) <= 4096
            or type(col.format) not in (str, type(None))
            or type(col.description) not in (str, type(None))
        ):
            return None
    if len(keys) == 1:
        key = np.asarray(table[keys[0]])
        plan = _native.table_group_runs(
            key.view(np.uint8), key.itemsize, key.dtype.kind == "i", key.dtype.str[0] == ">"
        )
        if plan is not None:
            return plan
    # A dense permutation is a list of one-row spans. Offsets are the
    # identity here, so do not allocate another array of row count length.
    order, boundaries = _dense_order(table, keys)
    return order, None, boundaries


def _direct_group(table, keys, plan):
    starts, offsets, groups = plan

    def gather(array):
        if offsets is None:
            return array[starts]
        data = np.zeros(array.shape, dtype=array.dtype)
        _native.table_gather_runs(
            array.reshape(-1).view(np.uint8),
            starts,
            offsets,
            data.reshape(-1).view(np.uint8),
        )
        return data

    with table.index_mode("discard_on_copy"):
        key_table = table.__class__([table[key] for key in keys], copy=False)
        # Preserve Astropy's normal slice and constructor metadata behavior
        # on an empty template. Each real data buffer is allocated only once.
        out = table.__class__(table[np.empty(0, dtype=np.intp)])
        columns = []
        for col, template in zip(table.columns.values(), out.columns.values(), strict=True):
            data = gather(np.asarray(col))
            if type(col) is _astropy.MaskedColumn:
                # Gather raw values (including hidden bits) and the real mask
                # with exactly the same spans. The Astropy constructor retains
                # BaseColumn in the ownership chain and copies the mask.
                rebuilt = _astropy.MaskedColumn(
                    data,
                    mask=gather(vars(col)["_mask"]),
                    name=template.name,
                    unit=template.unit,
                    description=template.description,
                    format=template.format,
                    meta=template.meta,
                    copy=False,
                )
                # Assigning the default through fill_value narrows 1e20 to
                # float32. Preserve Astropy's exact scalar dtype and lazy None.
                rebuilt._fill_value = template._fill_value
                rebuilt.info = template.info
                columns.append(rebuilt)
            else:
                columns.append(template.copy(data=data))
        # Column.copy consults its parent length and can seed this lazy
        # cache on the temporary empty table. A fresh grouped result has none.
        vars(out).pop("_first_colname", None)
        out._make_table_from_cols(out, columns, verify=False, names=table.columns.keys())
        # The stock nonempty check populates the input's length cache.
        len(table)
        out_keys = key_table[starts[groups[:-1]]]
        out_keys.meta["grouped_by_table_cols"] = True
        base = np.empty((len(groups), 1), dtype=np.intp)
        base[:, 0] = groups if offsets is None else offsets[groups]
        out._groups = _TableGroups(out, indices=base[:, 0], keys=out_keys)
    return out


def _direct_unique(table, keys, plan, keep):
    starts, offsets, groups = plan
    if keep == "last":
        runs = groups[1:] - 1
        rows = starts[runs]
        if offsets is not None:
            rows += (offsets[runs + 1] - offsets[runs]) - 1
    else:
        runs = groups[:-1]
        if keep == "none":
            runs = runs[np.diff(groups if offsets is None else offsets[groups]) == 1]
        rows = starts[runs]
    with table.index_mode("discard_on_copy"):
        # Trigger the same key-column metadata preparation before length
        # caching. Reproduce the two copy stages on only the surviving rows.
        table.__class__([table[key] for key in keys], copy=False)
        selected = table.__class__(table[rows])
        len(table)
    return selected[np.arange(rows.size, dtype=np.intp)]


def _dense_order(table, keys):
    if len(keys) == 1 and table[keys[0]].dtype.kind == "i" and table[keys[0]].dtype.itemsize == 8:
        return _native.table_group_indices(_native_keys(table, keys[0]))
    return _native.table_group_indices_multi(_encoded_group_keys(table, keys))


def _group_by_native(table, keys, operation, *, direct=True):
    if direct:
        plan = _direct_plan(table, keys)
        if plan is not None:
            out = _direct_group(table, keys, plan)
            record_dispatch(operation, "rust")
            return out
    order, boundaries = _dense_order(table, keys)
    # Follow the reference's container/metadata construction exactly. Its
    # index-mode context avoids propagating indices during row copies.
    with table.index_mode("discard_on_copy"):
        table_keys = table.__class__([table[key] for key in keys], copy=False)[order]
        out = table.__class__(table[order])
        out_keys = table_keys[boundaries[:-1]] if len(table) else table_keys
        out_keys.meta["grouped_by_table_cols"] = True
        # Reference flatnonzero exposes a 1-D view of an owning (n, 1)
        # intp array. Match its base/flags and writes through that base;
        # a capsule-backed array or an owning 1-D copy is observably different.
        indices_base = np.empty((boundaries.size, 1), dtype=np.intp)
        indices_base[:, 0] = boundaries
        out._groups = _TableGroups(out, indices=indices_base[:, 0], keys=out_keys)
    record_dispatch(operation, "rust")
    return out


def _group_by(table, keys):
    key = None
    if (
        acceleration_enabled()
        and _supported_table(table)
        and _uncached_row_count(table) >= _MIN_GROUP_ROWS
    ):
        key = _integer_group_keys(table, keys)
    if key is None:
        record_dispatch("table.group_by", "astropy", "unsupported table/key or small workload")
        return _REFERENCE_GROUP_BY(table, keys)
    return _group_by_native(table, key, "table.group_by")


class Table(_REFERENCE_TABLE):
    """Astropy Table with guarded numeric sorting and integer/bool key grouping."""

    read = _read
    write = _write

    @_wraps(_TABLE_INIT)
    def __init__(self, *args, **kwargs):
        if type(self) in (Table, QTable) and _REFERENCE_TABLE.__init__ is _TABLE_INIT:
            return _rows.initialize(self, args, kwargs, (Table, QTable))
        return super().__init__(*args, **kwargs)

    @_wraps(_REFERENCE_TABLE._init_from_ndarray)
    def _init_from_ndarray(self, data, names, dtype, n_cols, copy):
        if type(self) in (Table, QTable) and n_cols >= 8 and copy is True:
            from . import _records

            if _records.original_or_scoped():
                return _records.initialize(self, data, names, dtype, n_cols, copy, local=True)
        return super()._init_from_ndarray(data, names, dtype, n_cols, copy)

    def copy(self, copy_data=True):
        """Preserve Astropy construction order and accelerate large metadata trees."""
        if (
            copy_data is True
            and type(self) in (Table, QTable)
            and _REFERENCE_TABLE.copy is _TABLE_COPY
            and _REFERENCE_TABLE.__init__ is _TABLE_INIT
            and "_groups" not in vars(self)
            and type(meta := vars(self).get("_meta")) is dict
            and meta
            and acceleration_enabled()
        ):
            from rastropy._metadata_copy import local_request

            request = local_request(meta)
            if request is not None:
                return type(self)(self, copy=True, meta=request)
        return super().copy(copy_data=copy_data)

    @property
    def loc(self):
        """Look up rows by value using the current table index."""
        if _REFERENCE_TABLE.loc is not _lookup._LOC:
            return super().loc
        return _lookup.TableLoc(self)

    @property
    def loc_indices(self):
        """Look up row positions by value using the current table index."""
        if _REFERENCE_TABLE.loc_indices is not _lookup._INDICES:
            return super().loc_indices
        return _lookup.TableLocIndices(self)

    def argsort(self, keys=None, kind=None, reverse=False):
        """Return Astropy's row permutation, accelerating eligible numeric and byte keys."""
        if type(self) in (Table, QTable):
            result = _order.single(self, keys, kind, reverse)
            if result is not None:
                return result
        return _sort.local(self, keys, kind, reverse)

    def add_index(self, colnames, engine=None, unique=False):
        """Build an Astropy index, accelerating stable single-column ordering."""
        if engine is None and type(self) in (Table, QTable):
            engine = _order.local_engine(self, colnames, unique)
        return super().add_index(colnames, engine=engine, unique=unique)

    @property
    def groups(self):
        groups = _REFERENCE_TABLE.groups.fget(self)
        if type(self) in (Table, QTable) and type(groups) is _TableGroups:
            # Slicing and reference group_by construct ordinary TableGroups.
            # Keep their exact key/index objects while attaching the local
            # aggregate override. Reference/custom container classes are untouched.
            groups = _NativeTableGroups(self, indices=groups._indices, keys=groups._keys)
            self._groups = groups
        return groups

    def group_by(self, keys):
        return _group_by(self, keys)


class QTable(_REFERENCE_QTABLE, Table):
    """Astropy QTable subclass retaining Quantity columns and Table inheritance."""

    def group_by(self, keys):
        return _group_by(self, keys)


def unique(input_table, keys=None, silent=False, keep="first"):
    """Return unique rows using stable Rust grouping when the key is supported."""
    key = None
    if (
        acceleration_enabled()
        and _supported_table(input_table)
        and _uncached_row_count(input_table) >= _MIN_GROUP_ROWS
        and type(silent) is bool
        and type(keep) is str
        and keep in ("first", "last", "none")
    ):
        effective_keys = input_table.colnames if keys is None else keys
        key = _integer_group_keys(input_table, effective_keys)
    if key is None:
        record_dispatch(
            "table.unique", "astropy", "unsupported table/key/options or small workload"
        )
        return _REFERENCE_UNIQUE(input_table, keys=keys, silent=silent, keep=keep)
    plan = _direct_plan(input_table, key)
    if plan is not None:
        out = _direct_unique(input_table, key, plan, keep)
        record_dispatch("table.unique", "rust")
        return out
    grouped = _group_by_native(input_table, key, "table.unique", direct=False)
    indices = grouped.groups.indices
    if keep == "first":
        indices = indices[:-1]
    elif keep == "last":
        indices = indices[1:] - 1
    else:
        indices = indices[:-1][np.diff(indices) == 1]
    return grouped[indices]


def _ranked_duplicates_supported():
    # Duplicate row order depends on the *generic structured* NumPy quicksort,
    # not its separate numeric/SIMD sorter. Other oracles retain their sorter.
    return (
        type(np.__version__) is str
        and np.__version__ == "2.5.5"
        and type(_astropy_package.__version__) is str
        and _astropy_package.__version__ == "7.2.4"
        and np.dtype(np.intp).itemsize == 8
        and hasattr(_native, "table_join_ranked_linear")
    )


def _linear_duplicate_indexers(order, boundaries, left_rows, join_type):
    """Retain generic-quicksort duplicate order when products are linear.

    Stable groups supply comparison-equivalent ranks, but their permutation
    must not seed the unstable sorter. The Rust binding starts from the original
    left-then-right identity permutation and independently checks the bound.
    """
    if (
        not _ranked_duplicates_supported()
        or left_rows > _MAX_RANKED_SIDE_ROWS
        or len(order) - left_rows > _MAX_RANKED_SIDE_ROWS
    ):
        return None
    counts = np.diff(boundaries)
    left_counts = np.add.reduceat(order < left_rows, boundaries[:-1], dtype=np.intp)
    right_counts = counts - left_counts
    if np.any((left_counts > 1) & (right_counts > 1)):
        # Keep potentially quadratic products on the original continuation,
        # including its descriptor checks before Cartesian output allocation.
        return None
    ranks = np.empty(len(order), dtype=np.uint64)
    ranks[order] = np.repeat(np.arange(len(counts), dtype=np.uint64), counts)
    return _native.table_join_ranked_linear(ranks, left_rows, join_type)


def _integer_join_indexers(left, right, keys, join_type):
    """Match unique or guarded linear-duplicate complete integer keys."""
    encoded = np.concatenate(
        (_encoded_group_keys(left, keys), _encoded_group_keys(right, keys)), axis=1
    )
    order, boundaries = _native.table_group_indices_multi(encoded)
    counts = np.diff(boundaries)
    if np.any(counts > 2):
        return _linear_duplicate_indexers(order, boundaries, len(left), join_type)
    first = order[boundaries[:-1]]
    last = order[boundaries[1:] - 1]
    left_present = first < len(left)
    right_present = last >= len(left)
    # Stable concatenation places the left row before the right row in a
    # matched pair. Two rows from one side indicate duplicate complete keys;
    # Astropy must retain its structured-quicksort cartesian-product order.
    if np.any((counts == 2) & ~(left_present & right_present)):
        return _linear_duplicate_indexers(order, boundaries, len(left), join_type)
    if join_type == "inner":
        include = left_present & right_present
    elif join_type == "left":
        include = left_present
    elif join_type == "right":
        include = right_present
    else:
        include = np.ones(len(first), dtype=bool)
    return (
        np.where(left_present, first, 0)[include],
        (~left_present)[include],
        np.where(right_present, last - len(left), 0)[include],
        (~right_present)[include],
    )


def _construct_join(
    left,
    right,
    keys,
    indexers,
    uniq_col_name,
    table_names,
    metadata_conflicts,
    *,
    merge_meta=True,
    reference_sort=None,
):
    """Use Astropy's column/metadata construction on native join row indexers.

    This mirrors the construction portion of Astropy 7.2's BSD-licensed
    table.operations._join; integer matching and output indexing are Rust's.
    """
    col_name_map = _operations.get_col_name_map([left, right], keys, uniq_col_name, table_names)
    out_descrs = _operations.get_descrs([left, right], col_name_map)
    if reference_sort is not None:
        # Original _join validates output column names/descriptors before
        # allocating cartesian indexers. Do not defer naming errors behind a
        # potentially large duplicate-key allocation after alias preparation.
        boundaries, order, len_left, join_type = reference_sort
        mode = {"inner": 0, "outer": 1, "left": 2, "right": 3}[join_type]
        _, _, left_out, left_mask, right_out, right_mask = _operations._np_utils.join_inner(
            boundaries, order, len_left, mode
        )
    else:
        left_out, left_mask, right_out, right_mask = indexers
    count = len(left_out)
    out = _operations._get_out_class([left, right])()
    masked = np.any(left_mask) or np.any(right_mask)
    for out_name, _dtype, _shape in out_descrs:
        left_name, right_name = col_name_map[out_name]
        if left_name and right_name:
            cols = [left[left_name], right[right_name]]
            column_class = _operations._get_out_class(cols)
            out[out_name] = column_class.info.new_like(cols, count, metadata_conflicts, out_name)
            out[out_name][:] = np.where(
                right_mask, left[left_name].take(left_out), right[right_name].take(right_out)
            )
            continue
        if left_name:
            name, array, row_indices, row_mask = left_name, left, left_out, left_mask
        elif right_name:
            name, array, row_indices, row_mask = right_name, right, right_out, right_mask
        else:
            raise _astropy.TableMergeError('Unexpected column names (maybe one is ""?)')
        column = array[name][row_indices]
        if masked and np.any(row_mask):
            if isinstance(column, _astropy.Column) and not isinstance(
                column, _astropy.MaskedColumn
            ):
                column = out.MaskedColumn(column, copy=False)
            shape = (column.shape[0],) + (1,) * (len(column.shape) - 1)
            expanded_mask = np.broadcast_to(row_mask.reshape(shape), column.shape)
            try:
                column[expanded_mask] = column.info.mask_val
            except Exception as error:
                raise NotImplementedError(
                    f"join requires masking column '{out_name}' but column"
                    f" type {column.__class__.__name__} does not support masking"
                ) from error
        out[out_name] = column
    if merge_meta:
        _operations._merge_table_meta(out, [left, right], metadata_conflicts=metadata_conflicts)
    return out


def _validate_prepared_join(left, right, keys):
    """Mirror reference validation after different-name key preparation."""
    for table, label in ((left, "Left"), (right, "Right")):
        for name in keys:
            if name not in table.colnames:
                raise _astropy.TableMergeError(f"{label} table does not have key column {name!r}")
            if hasattr(table[name], "mask") and np.any(table[name].mask):
                raise _astropy.TableMergeError(f"{label} key column {name!r} has missing values")
    if len(left) == 0 or len(right) == 0:
        raise ValueError("input tables for join must both have at least one row")


def _join_different_keys(
    left,
    right,
    keys_left,
    keys_right,
    join_type,
    keep_order,
    uniq_col_name,
    table_names,
    metadata_conflicts,
):
    """Prepare aliases once, retaining reference callback and cleanup order.

    Unknown state introduced by preparation or duplicate complete keys uses
    reference sort/cartesian indexers without repeating metadata-copy callbacks.
    As in other native paths, concurrent mutation and arbitrary finalizers are
    outside the admitted state model.
    """
    sort_key = "__astropy_table_keep_order_sort_index__"
    sort_table = None
    if keep_order:
        sort_table = right if join_type == "right" else left
        sort_table[sort_key] = np.arange(len(sort_table))
    backend, reason = "rust", ""
    try:
        prepared_left, prepared_right, prepared_keys = _operations._join_keys_left_right(
            left, right, None, keys_left, keys_right, None
        )
        _validate_prepared_join(prepared_left, prepared_right, prepared_keys)
        indexers = None
        reference_sort = None
        left_names = _integer_group_keys(prepared_left, prepared_keys)
        right_names = _integer_group_keys(prepared_right, prepared_keys)
        if (
            _supported_table(prepared_left)
            and _supported_table(prepared_right)
            and left_names is not None
            and right_names == left_names
            and all(
                prepared_left[name].dtype.kind == prepared_right[name].dtype.kind
                and prepared_left[name].dtype.itemsize == prepared_right[name].dtype.itemsize
                for name in left_names
            )
        ):
            key = _single_key(prepared_left, left_names)
            if key is not None and _single_key(prepared_right, right_names) == key:
                indexers = _native.table_join_indices(
                    _native_keys(prepared_left, key), _native_keys(prepared_right, key), join_type
                )
                if indexers is None and _ranked_duplicates_supported():
                    indexers = _integer_join_indexers(
                        prepared_left, prepared_right, left_names, join_type
                    )
            else:
                key_bits = sum(
                    1
                    if prepared_left[name].dtype.kind == "b"
                    else 8 * prepared_left[name].dtype.itemsize
                    for name in left_names
                )
                if (
                    max(len(prepared_left), len(prepared_right)) <= 1 << key_bits
                    or _ranked_duplicates_supported()
                ):
                    indexers = _integer_join_indexers(
                        prepared_left, prepared_right, left_names, join_type
                    )
        if indexers is None:
            try:
                boundaries, order = _operations._get_join_sort_idxs(
                    prepared_keys, prepared_left, prepared_right
                )
            except NotImplementedError:
                raise TypeError("one or more key columns are not sortable")
            reference_sort = (boundaries, order, len(prepared_left), join_type)
            backend, reason = "astropy", "prepared keys require reference matching"
        # Original _join restores left/right, but its validation-loop `arr`
        # local still retains the RIGHT fake table through construction.
        # Weak-reference-aware metadata callbacks can observe that lifetime.
        _right_lifetime = prepared_right
        prepared_left = None
        prepared_right = None
        out = _construct_join(
            left,
            right,
            [],
            indexers,
            uniq_col_name,
            table_names,
            metadata_conflicts,
            merge_meta=False,
            reference_sort=reference_sort,
        )
        # The original _join frame dies before public output sorting/metadata
        # merge. Retain the object in the traceback frame on construction error.
        _right_lifetime = None
        if sort_table is not None:
            # No shared key is added here, even when left is right: aliases
            # retain all original payload names and reference marker failures.
            out.sort(sort_key)
            del out[sort_key]
    finally:
        if sort_table is not None:
            del sort_table[sort_key]
    _operations._merge_table_meta(out, [left, right], metadata_conflicts=metadata_conflicts)
    record_dispatch("table.join", backend, reason)
    return out


def join(
    left,
    right,
    keys=None,
    join_type="inner",
    *,
    keys_left=None,
    keys_right=None,
    keep_order=False,
    uniq_col_name="{col_name}_{table_name}",
    table_names=["1", "2"],
    metadata_conflicts="warn",
    join_funcs=None,
):
    """Join supported integer/bool catalog keys natively with Astropy fallbacks.

    Unique keys and linear one-to-many/many-to-one groups are supported. The
    pinned generic-quicksort path preserves duplicate row order; many-to-many
    groups retain the original matcher. No global matching hooks change.
    """

    def fallback(reason="unsupported table/key/options or small workload"):
        record_dispatch("table.join", "astropy", reason)
        return _REFERENCE_JOIN(
            left,
            right,
            keys=keys,
            join_type=join_type,
            keys_left=keys_left,
            keys_right=keys_right,
            keep_order=keep_order,
            uniq_col_name=uniq_col_name,
            table_names=table_names,
            metadata_conflicts=metadata_conflicts,
            join_funcs=join_funcs,
        )

    if (
        not acceleration_enabled()
        or not _supported_table(left)
        or not _supported_table(right)
        or type(left) in (QTable, _REFERENCE_QTABLE)
        or type(right) in (QTable, _REFERENCE_QTABLE)
        or not _uncached_row_count(left)
        or not _uncached_row_count(right)
        or _uncached_row_count(left) + _uncached_row_count(right) < _MIN_JOIN_ROWS
        or type(join_type) is not str
        or join_type not in ("inner", "outer", "left", "right")
        or join_funcs is not None
        or type(keep_order) is not bool
        or (keep_order and join_type == "outer")
        or type(metadata_conflicts) is not str
        or metadata_conflicts not in ("warn", "silent", "error")
        or any(
            type(col) not in (_astropy.Column, _astropy.MaskedColumn)
            for table in (left, right)
            for col in table.columns.values()
        )
    ):
        return fallback()
    if "__astropy_table_keep_order_sort_index__" in left.colnames + right.colnames and keep_order:
        return fallback("reference temporary-column collision")
    if keys_left is not None or keys_right is not None:
        if keys is not None:
            return fallback()
        left_names = _integer_group_keys(left, keys_left)
        right_names = _integer_group_keys(right, keys_right)
        if (
            left_names is None
            or right_names is None
            or len(left_names) != len(right_names)
            or any(
                left[lname].dtype.kind != right[rname].dtype.kind
                or left[lname].dtype.itemsize != right[rname].dtype.itemsize
                for lname, rname in zip(left_names, right_names)
            )
        ):
            return fallback()
        return _join_different_keys(
            left,
            right,
            keys_left,
            keys_right,
            join_type,
            keep_order,
            uniq_col_name,
            table_names,
            metadata_conflicts,
        )
    effective_keys = (
        [name for name in left.colnames if name in right.colnames] if keys is None else keys
    )
    key = _single_key(left, effective_keys)
    if key is not None and _single_key(right, effective_keys) == key:
        # Retain the existing signed-int64 one-key kernel and its guards.
        # Shared-key reference joins read both table lengths after validating
        # their keys. Keep that cache transition before payload callbacks.
        _ = len(left), len(right)
        common_keys = [key]
        indexers = _native.table_join_indices(
            _native_keys(left, key), _native_keys(right, key), join_type
        )
        if indexers is None and _ranked_duplicates_supported():
            indexers = _integer_join_indexers(left, right, common_keys, join_type)
    else:
        common_keys = _integer_group_keys(left, effective_keys)
        if common_keys is None or _integer_group_keys(right, effective_keys) != common_keys:
            return fallback()
        if any(
            left[name].dtype.kind != right[name].dtype.kind
            or left[name].dtype.itemsize != right[name].dtype.itemsize
            for name in common_keys
        ):
            return fallback("incompatible integer key dtypes")
        key_bits = sum(
            1 if left[name].dtype.kind == "b" else 8 * left[name].dtype.itemsize
            for name in common_keys
        )
        if max(len(left), len(right)) > 1 << key_bits and not _ranked_duplicates_supported():
            # Pigeonhole bound: at least one side must repeat a complete key.
            # Avoid widening/sorting categorical inputs just to discover that.
            return fallback("key space guarantees duplicate complete keys")
        indexers = _integer_join_indexers(left, right, common_keys, join_type)
    if indexers is None:
        return fallback("duplicate keys retain reference cartesian-product order")
    sort_key = "__astropy_table_keep_order_sort_index__"
    sort_table = None
    if keep_order:
        sort_table = right if join_type == "right" else left
        sort_table[sort_key] = np.arange(len(sort_table))
    try:
        if sort_table is not None and left is right and keys is None:
            # Original join derives default shared keys after inserting the
            # marker. Aliased inputs therefore share that extra key. Matching
            # on the original unique tuples already gives the same row pairs.
            common_keys = [*common_keys, sort_key]
        out = _construct_join(
            left,
            right,
            common_keys,
            indexers,
            uniq_col_name,
            table_names,
            metadata_conflicts,
            merge_meta=not keep_order,
        )
        if sort_table is not None:
            # Match observable callback state as well as final row order.
            # Original join copies column metadata with the input marker
            # present, then sorts/removes the output marker before cleanup.
            out.sort(sort_key)
            del out[sort_key]
    finally:
        if sort_table is not None:
            del sort_table[sort_key]
    if keep_order:
        # Original public join merges table metadata only after the input
        # marker has been removed, including when callbacks inspect inputs.
        _operations._merge_table_meta(out, [left, right], metadata_conflicts=metadata_conflicts)
    record_dispatch("table.join", "rust")
    return out


_bind_exports(__name__, "table", ("Table", "QTable"))
_bind_exports(__name__, "operations", ("hstack", "join", "unique", "vstack"))
