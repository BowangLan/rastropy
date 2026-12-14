"""Bounded local ZTF DR24 input preparation; PyArrow is an optional dependency.

No network, whole-file hashing, observation synthesis or data rewriting occurs.
Layout reads metadata only. Iteration preserves all raw points in bounded
batches and exposes a separate proposed quality flag, not an official policy.
"""

from __future__ import annotations

import hashlib
import numbers
import os
import stat
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ARROW_VERSION = "23.0.0"
MAX_FILE_BYTES = 1024**3
MAX_FOOTER_BYTES = 8 * 1024**2
MAX_ROW_GROUPS = 4096
MAX_OBJECT_ROWS = 20_000_000
MAX_ROW_GROUP_OBJECTS = 1_048_576
MAX_ROW_GROUP_OBSERVATIONS = 8_000_000
MAX_ROW_GROUP_UNCOMPRESSED_BYTES = 512 * 1024**2
MAX_EPOCHS_PER_OBJECT = 4096
MAX_BATCH_OBJECTS = 65536
ARRAY_BYTES_PER_OBSERVATION = 49
_MAX_DECODE_OBJECTS = 4096
VALID_PREDICATE = (
    "isfinite(hmjd) & isfinite(mag) & isfinite(magerr) & (magerr > 0) & (catflags == 0)"
)
PINNED_REFERENCE = {
    "sha256": "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30",
    "bytes": 247489315,
    "footer_sha256": "564e9d8d63e133c4befac38211affc545e4c269feb8c896568a637cb36834f95",
    "object_rows": 899259,
    "raw_observations": 18700759,
    "publisher_md5": "0fbe1310165d5197c9cedb499a02a0e7",
    "url": (
        "https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/"
        "ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet"
    ),
}
_SCALAR_DTYPES = {
    "objectid": "int64",
    "filterid": "int8",
    "fieldid": "int16",
    "rcid": "int8",
    "objra": "float32",
    "objdec": "float32",
    "nepochs": "int64",
}
_LEAF_DTYPES = {
    "hmjd": "float64",
    "mag": "float32",
    "magerr": "float32",
    "clrcoeff": "float32",
    "catflags": "int32",
}


@dataclass(frozen=True)
class ZTFBatch:
    """All original measurement slots for one bounded set of whole objects."""

    arrays: dict[str, np.ndarray]
    metadata: dict


def _arrow():
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as exc:
        raise ImportError(
            "ZTF inputs require optional pyarrow==23.0.0; install the benchmark-data extra"
        ) from exc
    if pa.__version__ != ARROW_VERSION:
        raise RuntimeError(f"ZTF inputs require pyarrow=={ARROW_VERSION}; got {pa.__version__}")
    return pa, pq


def _path(path):
    value = os.fspath(path)
    if not isinstance(value, str) or "://" in value:
        raise ValueError("ZTF input must be a local filesystem path; network reads are unsupported")
    return Path(value)


def _snapshot(stream):
    stat = os.fstat(stream.fileno())
    return {
        "device": stat.st_dev,
        "inode": stat.st_ino,
        "bytes": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "ctime_ns": stat.st_ctime_ns,
    }


def _open_local(path):
    # A FIFO's blocking open would precede every byte/metadata limit. Open
    # without blocking and verify the descriptor itself before any reads.
    descriptor = os.open(_path(path), os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError("ZTF input must be a regular local file")
        return os.fdopen(descriptor, "rb")
    except BaseException:
        os.close(descriptor)
        raise


def _unchanged(stream, identity):
    if _snapshot(stream) != identity:
        raise ValueError("ZTF input changed during metadata inspection or iteration")


def _footer(stream, identity):
    size = identity["bytes"]
    if size < 12 or size > MAX_FILE_BYTES:
        raise ValueError("ZTF input exceeds file byte limits or is too short")
    stream.seek(0)
    if stream.read(4) != b"PAR1":
        raise ValueError("ZTF input must be an unencrypted Parquet file")
    stream.seek(-8, os.SEEK_END)
    trailer = stream.read(8)
    length = struct.unpack("<I", trailer[:4])[0]
    if trailer[4:] != b"PAR1" or not 0 < length <= min(MAX_FOOTER_BYTES, size - 12):
        raise ValueError("ZTF Parquet footer is invalid or exceeds metadata byte limit")
    stream.seek(-length - 8, os.SEEK_END)
    return hashlib.sha256(stream.read(length + 8)).hexdigest(), length


def _parquet(stream, pq):
    return pq.ParquetFile(
        stream,
        memory_map=False,
        buffer_size=0,
        pre_buffer=False,
        thrift_string_size_limit=MAX_FOOTER_BYTES,
        thrift_container_size_limit=100_000,
        page_checksum_verification=True,
        arrow_extensions_enabled=False,
    )


def _selection(row_groups, count):
    if row_groups is None:
        return list(range(count))
    if isinstance(row_groups, (str, bytes)):
        raise TypeError("row_groups must contain integer row-group indices")
    selected = list(row_groups)
    if any(
        isinstance(index, (bool, np.bool_)) or not isinstance(index, numbers.Integral)
        for index in selected
    ):
        raise TypeError("row_groups must contain integer row-group indices")
    selected = list(map(int, selected))
    if any(index < 0 or index >= count for index in selected):
        raise ValueError("ZTF row-group index is out of range")
    if selected != sorted(set(selected)):
        raise ValueError("ZTF row-group indices must be unique and in original file order")
    return selected


def _schema(source, pa):
    schema = source.schema_arrow
    if len(set(schema.names)) != len(schema.names):
        raise ValueError("ZTF schema has duplicate top-level field names")
    for name, dtype in _SCALAR_DTYPES.items():
        if name not in schema.names or schema.field(name).type != pa.from_numpy_dtype(dtype):
            raise ValueError(f"ZTF scalar schema mismatch: {name} must be {dtype}")
    if "lightcurve" not in schema.names:
        raise ValueError("ZTF schema is missing lightcurve struct")
    nested = schema.field("lightcurve").type
    if not pa.types.is_struct(nested) or set(nested.names) != set(_LEAF_DTYPES):
        raise ValueError("ZTF lightcurve struct must contain the five specified measurement lists")
    if len(nested.names) != len(_LEAF_DTYPES):
        raise ValueError("ZTF lightcurve struct has repeated measurement field names")
    for name, dtype in _LEAF_DTYPES.items():
        array_type = nested.field(name).type
        if not pa.types.is_list(array_type) or array_type.value_type != pa.from_numpy_dtype(dtype):
            raise ValueError(f"ZTF list schema mismatch: {name} must be list<{dtype}>")
    return {name: str(schema.field(name).type) for name in [*_SCALAR_DTYPES, "lightcurve"]}


def _layout(source, pa, identity, footer_sha, footer_bytes, row_groups):
    schema = _schema(source, pa)
    if source.num_row_groups > MAX_ROW_GROUPS or source.metadata.num_rows > MAX_OBJECT_ROWS:
        raise ValueError("ZTF file exceeds row-group or object-row limits")
    selected = _selection(row_groups, source.num_row_groups)
    groups = []
    object_start = 0
    for index in range(source.num_row_groups):
        group = source.metadata.row_group(index)
        start = object_start
        object_start += group.num_rows
        if index not in selected:
            continue
        columns = {
            group.column(i).path_in_schema: group.column(i) for i in range(group.num_columns)
        }
        required = [*_SCALAR_DTYPES, *(f"lightcurve.{name}.list.element" for name in _LEAF_DTYPES)]
        if any(name not in columns for name in required):
            raise ValueError("ZTF footer lacks a required scalar or nested leaf column")
        objects = group.num_rows
        if objects < 0 or objects > MAX_ROW_GROUP_OBJECTS:
            raise ValueError("ZTF row group exceeds object-row limit")
        uncompressed = 0
        for name in required:
            column = columns[name]
            if getattr(column, "file_path", "") not in ("", None):
                raise ValueError("external Parquet column chunks are unsupported")
            if column.total_uncompressed_size < 0:
                raise ValueError("invalid ZTF uncompressed column byte count")
            uncompressed += column.total_uncompressed_size
            statistics = column.statistics
            if objects and (statistics is None or statistics.null_count is None):
                raise ValueError("ZTF footer must record null statistics before payload allocation")
            if statistics is not None and statistics.null_count not in (0, None):
                raise ValueError(f"ZTF footer reports null data: {name}")
        if uncompressed > MAX_ROW_GROUP_UNCOMPRESSED_BYTES:
            raise ValueError("ZTF row group exceeds uncompressed payload byte limit")
        leaves = {
            name: columns[f"lightcurve.{name}.list.element"].num_values for name in _LEAF_DTYPES
        }
        observations = leaves["hmjd"]
        if any(value != observations for value in leaves.values()):
            raise ValueError("ZTF footer measurement-list element counts disagree")
        if observations < 0 or observations > MAX_ROW_GROUP_OBSERVATIONS:
            raise ValueError("ZTF row group exceeds observation limit")
        if any(columns[name].num_values != objects for name in _SCALAR_DTYPES):
            raise ValueError("ZTF footer scalar counts disagree with object rows")
        epochs = columns["nepochs"].statistics
        if objects:
            if epochs is None or not epochs.has_min_max:
                raise ValueError("ZTF footer must record nepochs bounds before payload allocation")
            if epochs.min < 1 or epochs.max < epochs.min or epochs.max > MAX_EPOCHS_PER_OBJECT:
                raise ValueError("ZTF object epoch count is outside supported bounds")
            if not objects * epochs.min <= observations <= objects * epochs.max:
                raise ValueError("ZTF footer observation count disagrees with epoch bounds")
        elif observations:
            raise ValueError("ZTF empty row group declares nonempty observations")
        groups.append(
            {
                "row_group": index,
                "object_row_start": start + 1,
                "object_rows": objects,
                "raw_observations": observations,
                "uncompressed_payload_bytes": uncompressed,
                "nepochs_min": int(epochs.min) if objects else None,
                "nepochs_max": int(epochs.max) if objects else None,
            }
        )
    if object_start != source.metadata.num_rows:
        raise ValueError("ZTF footer row-group totals disagree with file object rows")
    max_observations = max((group["raw_observations"] for group in groups), default=0)
    max_objects = max((group["object_rows"] for group in groups), default=0)
    decoded = max_observations * 24 + max_objects * 64 + 64
    return {
        "format": "ztf-dr24-hats-lightcurves",
        "pyarrow_version": pa.__version__,
        "file_bytes": identity["bytes"],
        "identity": dict(identity),
        "footer_bytes": footer_bytes,
        "footer_sha256": footer_sha,
        "row_groups": selected,
        "file_row_groups": source.num_row_groups,
        "file_object_rows": source.metadata.num_rows,
        "object_rows": sum(group["object_rows"] for group in groups),
        "raw_observations": sum(group["raw_observations"] for group in groups),
        "groups": groups,
        "schema": schema,
        "max_row_group_objects": max_objects,
        "max_row_group_observations": max_observations,
        "max_row_group_uncompressed_bytes": max(
            (g["uncompressed_payload_bytes"] for g in groups), default=0
        ),
        "decoded_arrays_bytes_upper_bound": decoded,
        "array_bytes_per_observation": ARRAY_BYTES_PER_OBSERVATION,
        "max_flat_batch_bytes_upper_bound": max_observations * ARRAY_BYTES_PER_OBSERVATION,
        "resource_note": (
            "array bounds exclude parser/codec scratch, allocator overhead "
            "and consumer-held batches"
        ),
        "full_file_sha256": None,
        "full_file_hash_verified": False,
        "pinned_status": "reference footer matches; whole-file identity unverified"
        if footer_sha == PINNED_REFERENCE["footer_sha256"]
        and identity["bytes"] == PINNED_REFERENCE["bytes"]
        else "unpinned input",
        "reference_provenance": dict(PINNED_REFERENCE),
        "official_exposure_ids": False,
        "valid_predicate": VALID_PREDICATE,
        "valid_predicate_status": (
            "proposed candidate quality selection; not official survey policy"
        ),
    }


def ztf_layout(path, row_groups=None):
    """Inspect bounded local schema/footer data without decoding observations.

    ``row_groups`` selects unique whole groups in original file order. An empty
    selection is valid and yields zero counts. Bounds are allocation inputs,
    not a process-RSS guarantee. Whole-file identity hashing belongs to the
    benchmark/acquisition layer and is never repeated per batch here.
    """
    pa, pq = _arrow()
    with _open_local(path) as stream:
        identity = _snapshot(stream)
        footer_sha, footer_bytes = _footer(stream, identity)
        with _parquet(stream, pq) as source:
            result = _layout(source, pa, identity, footer_sha, footer_bytes, row_groups)
            _unchanged(stream, identity)
            return result


def _numpy(array, dtype, name):
    if array.null_count:
        raise ValueError(f"ZTF decoded null data: {name}")
    out = array.to_numpy(zero_copy_only=True)
    if out.dtype != np.dtype(dtype):
        raise ValueError(f"ZTF decoded dtype mismatch: {name}")
    return out


def _batch(batch, group, start, identity, pa):
    objects = len(batch)
    scalar = {
        name: _numpy(batch.column(batch.schema.get_field_index(name)), dtype, name)
        for name, dtype in _SCALAR_DTYPES.items()
    }
    epochs = scalar["nepochs"]
    if np.any(epochs < 1) or np.any(epochs > MAX_EPOCHS_PER_OBJECT):
        raise ValueError("ZTF decoded epoch count is outside supported bounds")
    count = int(epochs.sum())
    if count > MAX_ROW_GROUP_OBSERVATIONS:
        raise ValueError("ZTF decoded batch exceeds observation allocation limit")
    if (
        np.any(scalar["objectid"] < 0)
        or np.any((scalar["filterid"] < 1) | (scalar["filterid"] > 3))
        or np.any(scalar["fieldid"] < 1)
        or np.any((scalar["rcid"] < 0) | (scalar["rcid"] > 63))
    ):
        raise ValueError("ZTF decoded instrumental identifiers are outside supported bounds")
    nested = batch.column(batch.schema.get_field_index("lightcurve"))
    if nested.null_count:
        raise ValueError("ZTF decoded null lightcurve struct")
    arrays = {}
    base_offsets = None
    for name, dtype in _LEAF_DTYPES.items():
        lists = nested.field(name)
        if lists.null_count:
            raise ValueError(f"ZTF decoded null measurement list: {name}")
        offsets = _numpy(lists.offsets, "int32", name + " offsets")
        if not np.array_equal(np.diff(offsets), epochs):
            raise ValueError(f"ZTF decoded list lengths disagree with nepochs: {name}")
        if base_offsets is None:
            base_offsets = offsets
        elif not np.array_equal(offsets, base_offsets):
            raise ValueError(f"ZTF decoded measurement-list offsets disagree: {name}")
        values = lists.values.slice(int(offsets[0]), count)
        arrays[name] = _numpy(values, dtype, name)
        if len(arrays[name]) != count:
            raise ValueError(f"ZTF decoded leaf length mismatch: {name}")
    for name in ("objectid", "filterid", "fieldid", "rcid"):
        arrays[name] = np.repeat(scalar[name], epochs)
    arrays["object_row"] = np.repeat(np.arange(start, start + objects, dtype=np.int64), epochs)
    arrays["point_row"] = np.ones(count, dtype=np.int32)
    boundaries = base_offsets[1:-1] - base_offsets[0]
    arrays["point_row"][boundaries] = 1 - epochs[:-1]
    np.cumsum(arrays["point_row"], dtype=np.int32, out=arrays["point_row"])
    flags = arrays["catflags"]
    if np.any((flags < 0) | (flags > 65535)):
        raise ValueError("ZTF decoded quality flags exceed recorded 16-bit range")
    arrays["valid"] = (
        np.isfinite(arrays["hmjd"])
        & np.isfinite(arrays["mag"])
        & np.isfinite(arrays["magerr"])
        & (arrays["magerr"] > 0)
        & (flags == 0)
    )
    metadata = {
        "row_group": group["row_group"],
        "object_row_start": start,
        "object_rows": objects,
        "raw_observations": count,
        "valid_observations": int(arrays["valid"].sum()),
        "identity": dict(identity),
        "pyarrow_version": pa.__version__,
        "object_row_semantics": "one-based original file object-row ordinal",
        "point_row_semantics": "one-based original nested point ordinal within object",
        "official_exposure_ids": False,
        "time_scale": None,
        "units": {
            "hmjd": "day (heliocentric JD minus 2400000.5)",
            "mag": "mag (AB)",
            "magerr": "mag",
        },
        "valid_predicate": VALID_PREDICATE,
        "valid_predicate_status": (
            "proposed candidate quality selection; not official survey policy"
        ),
    }
    return ZTFBatch(arrays, metadata)


def _record_batches(source, group, batch_objects, stream, identity):
    """Read bounded Arrow batches, checking the open file before each decode."""
    iterator = iter(
        source.iter_batches(
            batch_size=min(int(batch_objects), _MAX_DECODE_OBJECTS),
            row_groups=[group["row_group"]],
            columns=[*_SCALAR_DTYPES, "lightcurve"],
            use_threads=False,
        )
    )
    try:
        while True:
            _unchanged(stream, identity)
            try:
                batch = next(iterator)
            except StopIteration:
                break
            _unchanged(stream, identity)
            if not len(batch):
                del batch
                continue
            yield batch
            del batch
    finally:
        close = getattr(iterator, "close", None)
        if close is not None:
            close()


def _logical_batches(source, group, batch_objects, stream, identity, pa, partition):
    """Coalesce physical decoder pieces into the requested public batches."""
    requested = int(batch_objects)
    pieces = []
    objects = 0
    seen = 0

    def combine():
        if len(pieces) == 1:
            return pieces[0]
        # Exact Arrow concatenation preserves leaf bits and normalizes list
        # offsets. Only this logical batch is materialized, never a row group.
        table = pa.Table.from_batches(pieces).combine_chunks()
        batches = table.to_batches(max_chunksize=requested)
        if len(batches) != 1:
            raise ValueError("ZTF logical batch concatenation changed partition")
        return batches[0]

    for batch in _record_batches(source, group, batch_objects, stream, identity):
        if seen >= len(partition) or len(batch) != partition[seen]:
            raise ValueError("ZTF repeated decode batch partition changed")
        seen += 1
        offset = 0
        while offset < len(batch):
            count = min(requested - objects, len(batch) - offset)
            pieces.append(batch.slice(offset, count))
            objects += count
            offset += count
            if objects == requested:
                ready = combine()
                pieces.clear()
                objects = 0
                yield ready
                del ready
        del batch
    if seen != len(partition):
        raise ValueError("ZTF decoded row count differs from footer")
    if pieces:
        ready = combine()
        pieces.clear()
        yield ready


def iter_ztf_batches(path, row_groups=None, batch_objects=65536):
    """Yield raw, dtype-preserving measurement arrays for bounded whole objects.

    No deduplication or global object-ID uniqueness scan occurs. Equal IDs or
    times remain distinguishable by original file object/point ordinals. At
    most 4096 objects are decoded per physical Arrow batch. A first streaming
    pass validates complete row-group decoding and row count before any output
    for that group, preserving the old eager decode-error boundary. A second
    pass coalesces pieces into the requested logical output batches and yields
    the original values through the unchanged flattening checks.
    This adds I/O and bounded concatenation copies, not a process-RSS guarantee.
    Threads/pre-buffering remain off;
    consumers must release batches they no longer need to bound their memory.
    """
    if (
        isinstance(batch_objects, (bool, np.bool_))
        or not isinstance(batch_objects, numbers.Integral)
        or not 1 <= batch_objects <= MAX_BATCH_OBJECTS
    ):
        raise ValueError(f"batch_objects must be an integer in [1, {MAX_BATCH_OBJECTS}]")
    pa, pq = _arrow()
    with _open_local(path) as stream:
        identity = _snapshot(stream)
        footer_sha, footer_bytes = _footer(stream, identity)
        with _parquet(stream, pq) as source:
            layout = _layout(source, pa, identity, footer_sha, footer_bytes, row_groups)
            for group in layout["groups"]:
                _unchanged(stream, identity)
                decoded_objects = 0
                partition = []
                for batch in _record_batches(source, group, batch_objects, stream, identity):
                    decoded_objects += len(batch)
                    partition.append(len(batch))
                    del batch
                if decoded_objects != group["object_rows"]:
                    raise ValueError("ZTF decoded row count differs from footer")
                start = group["object_row_start"]
                observed = 0
                for batch in _logical_batches(
                    source, group, batch_objects, stream, identity, pa, partition
                ):
                    out = _batch(batch, group, start, identity, pa)
                    observed += out.metadata["raw_observations"]
                    _unchanged(stream, identity)
                    yield out
                    start += len(batch)
                    del out, batch
                if start != group["object_row_start"] + group["object_rows"]:
                    raise ValueError("ZTF decoded row count differs from footer")
                if observed != group["raw_observations"]:
                    raise ValueError("ZTF decoded observation total differs from footer")
            _unchanged(stream, identity)
