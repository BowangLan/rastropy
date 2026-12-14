"""Guarded numeric Parquet reads. PyArrow owns schema interpretation and fallback."""

import io
import os
import stat
import sys
from copy import copy
from pathlib import Path
from typing import NamedTuple

import astropy
import numpy as np
from astropy.io.misc import parquet as _reference
from astropy.io.registry.compat import default_registry
from astropy.table import Column, Table, meta
from astropy.table.connect import TableRead

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_READ = _reference.read_table_parquet
_GET = _reference.get_pyarrow
_DECODE = _native.parquet_leaf
_PHYSICAL = {
    "int32": ("INT32", "<i4"),
    "int64": ("INT64", "<i8"),
    "float": ("FLOAT", "<f4"),
    "double": ("DOUBLE", "<f8"),
}


class Unsupported(Exception):
    """The normal reader must handle this representation."""


def _require(ok):
    if not ok:
        raise Unsupported


def _local(path):
    if (
        type(path) not in (str, type(Path()))
        or sys.byteorder != "little"
        or not hasattr(os, "pread")
    ):
        return False
    path = str(path)
    if ":" in path or "\x00" in path or path.startswith("~"):
        return False
    try:
        st = os.stat(path)
        return stat.S_ISREG(st.st_mode) and st.st_size >= 12
    except (ValueError, OSError):
        return False


def _footer(stream):
    fd = stream.fileno()
    size = os.fstat(fd).st_size
    tail = os.pread(fd, 8, size - 8)
    _require(os.pread(fd, 4, 0) == b"PAR1" and tail[4:] == b"PAR1")
    length = int.from_bytes(tail[:4], "little")
    _require(0 < length <= min(size - 12, 16 << 20))
    return size - 8 - length


class _Chunk(NamedTuple):
    start: int
    nbytes: int
    count: int
    snappy: bool
    level: int
    uncompressed: int


def _chunk(end, reader, group, index, dtype, repeated):
    """Validate the physical type, count and same-file bounds before I/O."""
    leaf = reader.schema.column(index)
    column = group.column(index)
    physical, _ = _PHYSICAL[dtype]
    start = column.dictionary_page_offset if column.has_dictionary_page else column.data_page_offset
    nbytes = column.total_compressed_size
    n = column.num_values
    _require(
        leaf.physical_type == physical
        and leaf.max_repetition_level == int(repeated)
        and column.compression in ("UNCOMPRESSED", "SNAPPY")
        and not column.file_path
        and 0 < n <= 16_000_000
        and 0 < nbytes <= 256 << 20
        and 0 < column.total_uncompressed_size <= 256 << 20
        and 4 <= start <= column.data_page_offset < start + nbytes <= end
        and (repeated or n == group.num_rows)
        and _native.parquet_leaf is _DECODE
    )
    return _Chunk(
        start,
        nbytes,
        n,
        column.compression == "SNAPPY",
        leaf.max_definition_level,
        column.total_uncompressed_size,
    )


def _column(fd, end, reader, group, index, dtype, lengths=None):
    """Read one complete leaf from a bounded same-file range."""
    spec = _chunk(end, reader, group, index, dtype, lengths is not None)
    kind = _PHYSICAL[dtype][1]
    data = os.pread(fd, spec.nbytes, spec.start)
    _require(len(data) == spec.nbytes)
    result = _DECODE(
        data,
        spec.snappy,
        np.dtype(kind).itemsize,
        spec.count,
        spec.level,
        spec.uncompressed,
        lengths,
    )
    _require(result is not None)
    return result.view(kind)


def _arrays(pa, reader, stream, end, options):
    schema = reader.schema_arrow
    _require(4096 <= reader.metadata.num_rows <= 32_000_000 and reader.num_row_groups <= 4096)
    _require(len(schema.names) == len(set(schema.names)) == len(reader.schema))
    md = {k.decode(): v.decode() for k, v in (schema.metadata or {}).items()}
    _require("pandas" not in md and "__serialized_columns__" not in md.get("table_meta_yaml", ""))
    include = options.get("include_names")
    exclude = options.get("exclude_names")
    plan = []
    total = 0
    for i, field in enumerate(schema):
        name = field.name
        if (include is not None and name not in include) or (exclude and name in exclude):
            continue
        kind = field.type
        width = None
        if isinstance(kind, pa.FixedSizeListType):
            width = kind.list_size
            _require(0 < width <= 4096)
            kind = kind.value_type
        key = str(kind)
        _require(key in _PHYSICAL and kind == pa.from_numpy_dtype(np.dtype(_PHYSICAL[key][1])))
        _require(name and "." not in name and not field.metadata)
        _require(reader.schema.column(i).path.split(".")[0] == name)
        total += (width or 1) * np.dtype(_PHYSICAL[key][1]).itemsize
        plan.append((i, name, key, width))
    # Focus the special path on vector catalogs. A flat-only scan already
    # uses the compiled Arrow fast path in Astropy.
    _require(
        plan and any(w for _, _, _, w in plan) and total * reader.metadata.num_rows <= 512 << 20
    )
    arrays = {}
    for i, name, key, width in plan:
        # Allocate one owning array with the final dtype and shape. Release
        # each decoded block before reading the next row group.
        rows = reader.metadata.num_rows
        shape = (rows,) if width is None else (rows, width)
        data = np.empty(shape, dtype=_PHYSICAL[key][1])
        offset = 0
        for j in range(reader.num_row_groups):
            group = reader.metadata.row_group(j)
            _require(0 < group.num_rows <= 16_000_000 // (width or 1))
            stop = offset + group.num_rows
            _require(stop <= rows)
            lengths = None if width is None else np.full(group.num_rows, width, dtype="i8")
            part = _column(stream.fileno(), end, reader, group, i, key, lengths)
            data[offset:stop] = part if width is None else part.reshape(-1, width)
            del part
            offset = stop
        _require(offset == rows)
        arrays[name] = data
    return md, arrays


def read(descriptor, args, options):
    from . import QTable as LocalQTable
    from . import Table as LocalTable

    cls = descriptor._cls
    if (
        not acceleration_enabled()
        or cls is not LocalTable
        and cls is not LocalQTable
        or descriptor.registry is not default_registry
        or astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or _reference.read_table_parquet is not _READ
        or _reference.get_pyarrow is not _GET
        or not _reference.HAS_PANDAS
        or not _reference.HAS_PYARROW
        or len(args) != 1
        or not _local(args[0])
        or "=" in str(Path(args[0]).absolute().parent)
    ):
        return None

    # Let Astropy open, identify, resolve priorities and coerce exactly once.
    # Share its current dictionaries, but intercept the chosen reader only
    # for this invocation. No registry entry or global method is replaced.
    def get_reader(data_format, data_class):
        reader = default_registry.get_reader(data_format, data_class)
        if data_format != "parquet" or reader is not _READ or data_class is not cls:
            return reader
        return _read_file

    registry = copy(default_registry)
    registry.get_reader = get_reader
    local = copy(descriptor)
    local._registry = registry
    return TableRead.__call__(local, *args, **options)


def _read_file(source, /, **options):
    # The registry supplies a raw FileIO when it inferred the format.
    # On decline the original reader must see the same stream position.
    if type(source) is io.FileIO:
        position = source.tell()
        try:
            out = _numeric(source, options)
        finally:
            source.seek(position)
    elif type(source) in (str, type(Path())):
        try:
            stream = open(source, "rb")
        except OSError:
            return _READ(source, **options)
        with stream:
            out = _numeric(stream, options)
    else:
        return _READ(source, **options)
    if out is None:
        return _READ(source, **options)
    record_dispatch("table.read", "rust", "parquet numeric vectors")
    return out


def _numeric(stream, options):
    if (
        not options.keys() <= {"include_names", "exclude_names", "schema_only", "filters"}
        or options.get("schema_only", False) is not False
        or options.get("filters") is not None
        or any(
            v is not None and (type(v) not in (list, tuple) or any(type(s) is not str for s in v))
            for v in [options.get("include_names"), options.get("exclude_names")]
        )
    ):
        return None
    try:
        pa, pq = _GET()
        if pa.__version__ != "23.0.0":
            return None
        end = _footer(stream)
        with pq.ParquetFile(stream) as reader:
            md, arrays = _arrays(pa, reader, stream, end, options)
    except (
        Unsupported,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        ImportError,
    ):
        return None

    # Mirror read_table_parquet's post-read construction. The enclosing
    # TableRead will handle every call outside this narrow numeric domain.
    header = (
        meta.get_header_from_yaml(md["table_meta_yaml"].split("\n"))
        if "table_meta_yaml" in md
        else None
    )
    if header is not None and "__serialized_columns__" in header.get("meta", {}):
        return None
    out = Table(meta={} if header is None else header.get("meta", {}))
    for name, data in arrays.items():
        out.add_column(Column(name=name, data=data), copy=False)
    if header is not None:
        columns = {col["name"]: col for col in header["datatype"]}
        for col in out.columns.values():
            for attr in ("description", "format", "unit", "meta"):
                if attr in columns[col.name]:
                    setattr(col, attr, columns[col.name][attr])
    return out
