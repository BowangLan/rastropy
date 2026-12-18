"""Read quality-filtered light curves from numeric Parquet lists.

This is a Rastropy extension for tables with one record per light curve.
It preserves file and sample order. Multiple records with a common ID
remain separate until a subsequent table grouping.
"""

import os
from typing import NamedTuple

import numpy as np

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

from ._parquet import Unsupported, _chunk, _column, _footer, _local, _require

_SELECT = _native.select_visits
_VISITS = _native.parquet_visits
_MASKED_VISITS = _native.parquet_masked_visits
_MAX_BATCH = 96 << 20


class LightCurves(NamedTuple):
    """Retained IDs, visits per ID, concatenated values and pre-cut totals."""

    ids: np.ndarray
    counts: np.ndarray
    values: np.ndarray
    raw_visits: int
    good_visits: int

    def _validate(self, identifier, value):
        if (
            type(identifier) is not str
            or type(value) is not str
            or not identifier
            or not value
            or identifier == value
        ):
            raise ValueError("expected two distinct nonempty column names")
        if (
            any(type(x) is not np.ndarray or x.ndim != 1 for x in self[:2])
            or type(self.values) not in (np.ndarray, np.ma.MaskedArray)
            or self.values.ndim != 1
            or self.ids.dtype != np.int64
            or self.counts.dtype != np.int64
            or self.values.dtype != np.float32
            or len(self.ids) != len(self.counts)
            or np.any(self.counts <= 0)
            or np.any(self.counts > len(self.values))
            or int(self.counts.sum()) != len(self.values)
        ):
            raise ValueError("inconsistent packed light curves")
        if type(self.values) is np.ma.MaskedArray:
            mask = self.values._mask
            if (
                type(mask) is not np.ndarray
                or mask.dtype != np.bool_
                or mask.shape != self.values.shape
                or self.values.hardmask
            ):
                raise ValueError("expected a soft boolean mask with one entry per visit")

    def to_table(
        self,
        *,
        identifier="objectid",
        value="mag",
        meta=None,
        column_meta=None,
        unit=None,
        description=None,
        format=None,
    ):
        """Expand to an independent Astropy Table in file and measurement order."""
        from astropy.table import Column, MaskedColumn, Table

        self._validate(identifier, value)
        cls = MaskedColumn if type(self.values) is np.ma.MaskedArray else Column
        column = cls(
            self.values,
            name=value,
            copy=True,
            meta=column_meta,
            unit=unit,
            description=description,
            format=format,
        )
        return Table(
            {identifier: np.repeat(self.ids, self.counts), value: column}, meta=meta, copy=False
        )

    def aggregate(
        self,
        func,
        *,
        identifier="objectid",
        value="mag",
        meta=None,
        unit=None,
        description=None,
        format=None,
    ):
        """Group retained visits by ID and call an Astropy table reducer.

        For distinct IDs and an eligible pure reduction, reduce before
        sorting. Repeated IDs, unknown callbacks and unsupported samples
        use ordinary Astropy grouping on the expanded visits.
        """
        from astropy.table import Column, MaskedColumn, Table

        from . import grouped

        self._validate(identifier, value)
        masked = type(self.values) is np.ma.MaskedArray

        def ordinary():
            record_dispatch("table.lightcurves.aggregate", "astropy")
            t = Table({identifier: np.repeat(self.ids, self.counts), value: self.values}, meta=meta)
            t[value].unit = unit
            t[value].description = description
            t[value].format = format
            return t.group_by(identifier).groups.aggregate(func)

        if (
            not acceleration_enabled()
            or np.geterr() != grouped._DEFAULT_ERRORS
            or not 128 <= len(self.ids) <= 4_000_000
            or len(self.values) > 32_000_000
            or type(unit) not in (str, type(None))
            or type(format) not in (str, type(None))
            or type(description) not in (str, type(None))
            or not grouped._plain_metadata(meta, set(), [4096])
        ):
            return ordinary()
        operation = next(
            (
                name
                for fn, name in grouped._FUNCTIONS
                if fn is func
                and name in ("min", "max", "median", "std", "var", *grouped._BATCHED_NAN)
            ),
            None,
        )
        operation = (
            operation
            or grouped._sigma_operation(func)
            or grouped._mad_operation(func)
            or grouped._biweight_operation(func)
        )
        if operation is None:
            return ordinary()
        indices = grouped._checked_partition(np.r_[0, self.counts.cumsum()], len(self.values))
        if indices is None:
            return ordinary()
        order = np.argsort(self.ids, kind="stable")
        keys = self.ids[order]
        if np.any(keys[1:] == keys[:-1]):
            return ordinary()
        cls = MaskedColumn if masked else Column
        values = cls(self.values, name=value, copy=False)
        scores = grouped._reduce_column(values, indices, operation)
        if scores is None:
            return ordinary()
        scores.unit = unit
        scores.description = description
        scores.format = format
        result = Table([Column(keys, name=identifier), scores[order]], meta=meta)
        record_dispatch("table.lightcurves.aggregate", "rust", operation)
        return result


def _paths(pa, reader, names):
    header = reader.schema_arrow
    identifier, count, root, *fields = names
    if len(set(header.names)) != len(header.names):
        raise ValueError("duplicate light curve field")
    parent = header.field(root).type
    if not pa.types.is_struct(parent) or len(set(x.name for x in parent)) != len(parent):
        raise ValueError("expected a struct of measurement lists")
    columns = [header.field(x).type for x in [identifier, count]]
    for name in fields:
        col = parent.field(name).type
        if not pa.types.is_list(col):
            raise ValueError("expected a variable-length measurement list")
        columns.append(col.value_type)
    if columns != [pa.int64(), pa.int64(), pa.float64(), pa.float32(), pa.float32(), pa.int32()]:
        raise ValueError("unexpected light curve column types")
    return [identifier, count] + [root + "." + name for name in fields]


class _ReadBuffer:
    """Per-call storage for compressed columns. No data survive between reads."""

    def __init__(self):
        self.data = np.empty(0, dtype="u1")

    def read(self, fd, specs, size):
        if size > self.data.size:
            # Round up to reduce reallocation for similar-sized row groups.
            step = 8 << 20 if size >= 1 << 20 else 4096
            self.data = np.empty((size + step - 1) // step * step, dtype="u1")
        columns = []
        offset = 0
        for spec in specs:
            view = self.data[offset : offset + spec.nbytes]
            _require(os.preadv(fd, [view], spec.start) == spec.nbytes)
            columns.append((view, spec.snappy, spec.level, spec.uncompressed))
            offset += spec.nbytes
        return columns


def _native_block(reader, stream, end, group_index, indices, num, minimum, buffer, masked):
    group = reader.metadata.row_group(group_index)
    args = (stream.fileno(), end, reader, group)
    ids = _column(*args, indices[0], "int64")
    lengths = _column(*args, indices[1], "int64")
    _require(lengths.flags.aligned and lengths.min() > 0 and lengths.max() <= 16_000_000)
    total = int(lengths.sum())
    _require(total <= 16_000_000)
    keep_lengths = lengths[:num]
    raw = int(keep_lengths.sum()) if num != len(lengths) else total
    kinds = ("double", "float", "float", "int32")
    if buffer is not None:
        specs = [
            _chunk(end, reader, group, i, key, True)
            for i, key in zip(indices[2:], kinds, strict=True)
        ]
        _require(all(spec.count == total for spec in specs))
        size = sum(spec.nbytes for spec in specs)
        if size <= _MAX_BATCH:
            columns = buffer.read(stream.fileno(), specs, size)
            decode = _MASKED_VISITS if masked else _VISITS
            result = decode(lengths, num, minimum, columns)
            _require(result is not None)
            if masked:
                which, counts, data, missing, good = result
                values = np.ma.MaskedArray(data, mask=missing.view(bool), copy=False)
            else:
                which, counts, values, good = result
            return LightCurves(ids[which], counts, values, raw, good)
    # The individual leaf selector loses the hidden payloads.
    _require(not masked)
    # Preserve leaf-at-a-time reads when a compressed batch is too large
    # or the platform lacks positional reads into a caller's buffer.
    arrays = []
    for i, key in zip(indices[2:], kinds, strict=True):
        data = _column(*args, i, key, lengths)
        _require(data.flags.aligned)
        arrays.append(data[:raw])
    which, counts, values, good = _SELECT(keep_lengths, *arrays, minimum)
    return LightCurves(ids[which], counts, values, raw, good)


def _arrow_block(reader, i, paths, names, num, minimum, masked):
    batch = reader.read_row_group(i, columns=paths, use_threads=False).slice(0, num)
    identifier, count, root, *fields = names
    ids = batch[identifier]
    counts = batch[count]
    curves = batch[root].combine_chunks()
    if ids.null_count or counts.null_count or curves.null_count:
        raise ValueError("null light curve record")
    ids = ids.to_numpy()
    lengths = counts.to_numpy()
    data = []
    for field in fields:
        column = curves.field(field)
        if column.null_count or not np.array_equal(column.value_lengths().to_numpy(), lengths):
            raise ValueError("inconsistent light curve list lengths")
        values = column.flatten()
        if values.null_count:
            raise ValueError("null light curve measurement")
        data.append(values.to_numpy())
    t, v, e, f = data
    valid = np.isfinite(t) & np.isfinite(v) & np.isfinite(e) & (e > 0) & (f == 0)
    # Exclusive prefix counts also handle empty lists.
    prefix = np.empty(len(valid) + 1, dtype="i8")
    prefix[0] = 0
    np.cumsum(valid, out=prefix[1:])
    sizes = np.diff(prefix[np.r_[0, lengths.cumsum()]])
    keep = sizes >= minimum
    selected = np.repeat(keep, lengths)
    if masked:
        values = np.ma.MaskedArray(v[selected], mask=~valid[selected], copy=False)
        return LightCurves(ids[keep], lengths[keep], values, len(t), int(prefix[-1]))
    return LightCurves(ids[keep], sizes[keep], v[valid & selected], len(t), int(prefix[-1]))


def read_lightcurves(
    path,
    *,
    minimum=1,
    limit=None,
    masked=False,
    identifier="objectid",
    count="nepochs",
    group="lightcurve",
    time="hmjd",
    value="mag",
    error="magerr",
    flags="catflags",
):
    """Pack good measurements of each retained record in a local Parquet file.

    Input columns are int64 identifier and sample count, and a struct of
    equal-length, non-null lists of float64 times, float32 measurements,
    float32 errors and int32 flags. Default names match ZTF DR24 HATS.
    A sample must have zero flags, finite time, value and error, and
    strictly positive error. Keep a record when at least `minimum` samples
    survive. `limit` bounds input records before filtering. Empty lists
    are valid. The source must remain unchanged during a call.

    The optional PyArrow dependency handles the footer and serves as
    reference for unsupported encodings. This function does not require
    pandas. By default only good visits are returned. With `masked=True`,
    `counts` gives the original length of each qualifying record, and
    `values` is a writable float32 MaskedArray with every rejected slot
    hidden in place. Both modes use the same eligibility test and totals.
    """
    import pyarrow as pa
    import pyarrow.parquet as pq

    if type(minimum) is not int or not 1 <= minimum <= 2**31 - 1:
        raise ValueError("minimum must be a positive int32")
    if limit is not None and (type(limit) is not int or limit < 0):
        raise ValueError("limit must be a nonnegative integer or None")
    if type(masked) is not bool:
        raise TypeError("masked must be a bool")
    names = (identifier, count, group, time, value, error, flags)
    if (
        any(type(x) is not str or not x or "." in x for x in names)
        or len(set(names[:3])) != 3
        or len(set(names[3:])) != 4
    ):
        raise ValueError("expected distinct simple field names within each level")
    native = (
        acceleration_enabled()
        and pa.__version__ == "23.0.0"
        and _local(path)
        and _native.select_visits is _SELECT
        and _native.parquet_visits is _VISITS
        and (not masked or _native.parquet_masked_visits is _MASKED_VISITS)
        and _native.short_stack_fp_supported()
    )
    parts = []
    buffer = _ReadBuffer() if native and hasattr(os, "preadv") else None
    with open(path, "rb") as stream, pq.ParquetFile(stream) as reader:
        paths = _paths(pa, reader, names)
        if native:
            try:
                end = _footer(stream)
                physical = [reader.schema.column(i).path for i in range(len(reader.schema))]
                wanted = paths[:2] + [x + ".list.element" for x in paths[2:]]
                _require(all(physical.count(x) == 1 for x in wanted))
                indices = [physical.index(x) for x in wanted]
            except Unsupported:
                native = False
        remaining = reader.metadata.num_rows if limit is None else limit
        for i in range(reader.num_row_groups):
            if not remaining:
                break
            num = min(remaining, reader.metadata.row_group(i).num_rows)
            if not num:
                continue
            block = None
            if native:
                try:
                    block = _native_block(
                        reader, stream, end, i, indices, num, minimum, buffer, masked
                    )
                except (Unsupported, OSError):
                    pass
            if block is None:
                block = _arrow_block(reader, i, paths, names, num, minimum, masked)
                record_dispatch("table.read_lightcurves", "pyarrow", "masked" if masked else "")
            else:
                record_dispatch("table.read_lightcurves", "rust", "masked" if masked else "")
            parts.append(block)
            remaining -= num

    def join(field, dtype):
        return (
            np.concatenate([getattr(p, field) for p in parts])
            if parts
            else np.empty(0, dtype=dtype)
        )

    if masked:
        # np.concatenate on MaskedArray silently discards the mask. Join
        # both buffers explicitly, including the empty result case.
        data = np.concatenate([p.values.data for p in parts]) if parts else np.empty(0, "f4")
        flags = np.concatenate([p.values.mask for p in parts]) if parts else np.empty(0, bool)
        values = np.ma.MaskedArray(data, mask=flags, copy=False)
    else:
        values = join("values", "f4")
    return LightCurves(
        join("ids", "i8"),
        join("counts", "i8"),
        values,
        sum(p.raw_visits for p in parts),
        sum(p.good_visits for p in parts),
    )
