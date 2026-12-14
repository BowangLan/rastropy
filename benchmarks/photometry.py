"""Bounded reader for the observed Sesar (2010) Stripe 82 Table 1 archive.

This benchmark helper does not fetch inputs or generate observations. Every
output row corresponds to one recorded band slot, including unreliable slots.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import re
import tarfile
import zlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np

BANDS = ("u", "g", "r", "i", "z")
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 64 * 1024 * 1024
MAX_MEMBERS = 4096
MAX_ROW_BYTES = 8192
MIN_DATA_ROW_BYTES = 33  # 17 one-byte numbers and 16 one-byte separators.
PINNED_SHA256 = "f6e767f6b3713f9024e1a33d530cc054f9decb071483ebc794465c478de6c53a"
PINNED_PROVENANCE = {
    "citation": "Sesar et al. (2010), ApJ 708, 717–741",
    "doi": "https://doi.org/10.1088/0004-637X/708/1/717",
    "commit": "b3e2bb5bfd0981a8ce2c14665bc6ffc0eb16ec39",
    "download_url": (
        "https://raw.githubusercontent.com/astroML/astroML-data/"
        "b3e2bb5bfd0981a8ce2c14665bc6ffc0eb16ec39/datasets/S82_RRLyr/table1.tar.gz"
    ),
    "sha256": PINNED_SHA256,
    "bytes": 1_221_152,
    "official_visit_ids": False,
}
_DATA_NAME = re.compile(r"table1/([0-9]+)\.dat\Z", re.ASCII)
_DTYPES = {
    "source_id": np.dtype("int64"),
    "source_row": np.dtype("int32"),
    "band": np.dtype("uint8"),
    "mjd": np.dtype("float64"),
    "magnitude": np.dtype("float64"),
    "magnitude_error": np.dtype("float64"),
    "valid": np.dtype("bool"),
    "ra": np.dtype("float64"),
    "dec": np.dtype("float64"),
}


@dataclass(frozen=True)
class PhotometryInput:
    """Raw arrays and JSON-safe provenance/summary for one input archive."""

    arrays: dict[str, np.ndarray]
    metadata: dict


class _BoundedReader:
    """Limit decompressed bytes, including tar headers and extended metadata."""

    def __init__(self, stream):
        self.stream = stream
        self.remaining = MAX_UNCOMPRESSED_BYTES

    def read(self, size=-1):
        # Tar's stream parser can ask for arbitrarily large PAX metadata. Limit
        # the underlying allocation before tarfile sees that payload as well.
        size = self.remaining + 1 if size < 0 else min(size, self.remaining + 1)
        data = self.stream.read(size)
        if len(data) > self.remaining:
            raise ValueError("photometry archive exceeds uncompressed byte limit")
        self.remaining -= len(data)
        return data


def _open_tar(source):
    # Only the documented gzip-tar format is accepted; tarfile's transparent
    # compression detection would add unsupported decompressor behaviors.
    return tarfile.open(fileobj=_BoundedReader(gzip.GzipFile(fileobj=source)), mode="r|")


def _source_id(member):
    if member.isdir() and member.name.rstrip("/") == "table1":
        return None
    if member.type not in (tarfile.REGTYPE, tarfile.AREGTYPE):
        raise ValueError("photometry archive members must be regular files or table1 directory")
    if member.name == "table1/0README":
        return None
    match = _DATA_NAME.fullmatch(member.name)
    if match is None:
        raise ValueError(f"unsafe or unexpected photometry archive path: {member.name!r}")
    digits = match[1]
    if len(digits) > 19:
        raise ValueError("photometry source ID must fit int64")
    value = int(digits)
    if value > np.iinfo(np.int64).max:
        raise ValueError("photometry source ID must fit int64")
    return value


def _inspect(source, file_bytes):
    if file_bytes > MAX_ARCHIVE_BYTES:
        raise ValueError("photometry archive exceeds on-disk byte limit")
    sources = set()
    members = 0
    member_bytes = 0
    data_bytes = 0
    rows_bound = 0
    try:
        with _open_tar(source) as archive:
            for member in archive:
                members += 1
                if members > MAX_MEMBERS:
                    raise ValueError("photometry archive exceeds member count limit")
                sid = _source_id(member)
                if member.size < 0 or member.size > MAX_UNCOMPRESSED_BYTES:
                    raise ValueError("photometry archive exceeds member byte limit")
                member_bytes += member.size
                if member_bytes > MAX_UNCOMPRESSED_BYTES:
                    raise ValueError("photometry archive exceeds uncompressed byte limit")
                if sid is None:
                    continue
                if sid in sources:
                    raise ValueError(f"duplicate photometry source ID: {sid}")
                sources.add(sid)
                if member.size < MIN_DATA_ROW_BYTES:
                    raise ValueError("photometry source file cannot contain a 17-column data row")
                data_bytes += member.size
                rows_bound += member.size // MIN_DATA_ROW_BYTES
    except (tarfile.TarError, EOFError, OSError, zlib.error) as exc:
        raise ValueError("invalid or truncated gzip photometry tar archive") from exc
    if not sources:
        raise ValueError("photometry archive contains no source data")
    return {
        "file_bytes": int(file_bytes),
        "uncompressed_bytes": member_bytes,
        "data_member_bytes": data_bytes,
        "member_count": members,
        "source_count": len(sources),
        "original_rows_upper_bound": rows_bound,
        "rows_upper_bound": 5 * rows_bound,
        "array_bytes_per_slot": sum(dtype.itemsize for dtype in _DTYPES.values()),
    }


def photometry_layout(path):
    """Read bounded tar metadata without parsing rows or allocating data arrays.

    ``rows_upper_bound`` bounds all five-band slots, including invalid ones.
    Metadata inspection streams across compressed data to reach later headers;
    it does not promise constant disk I/O. It intentionally accepts no links,
    unexpected paths, duplicate numeric IDs, or empty source members.
    """
    path = Path(path)
    with path.open("rb") as source:
        return _inspect(source, path.stat().st_size)


def _read_rows(archive, member):
    rows = []
    with archive.extractfile(member) as stream:
        while line := stream.readline(MAX_ROW_BYTES + 1):
            if len(line) > MAX_ROW_BYTES:
                raise ValueError(f"photometry row exceeds byte limit: {member.name}")
            stripped = line.strip()
            if not stripped or stripped.startswith(b"#"):
                continue
            fields = stripped.split()
            if len(fields) != 17:
                raise ValueError(f"photometry data must have exactly 17 columns: {member.name}")
            try:
                # float() accepts finite/nonfinite scientific values. Measurement
                # validity is recorded separately, never used to remove raw slots.
                rows.append([float(field) for field in fields])
            except ValueError as exc:
                raise ValueError(f"malformed photometry numeric row: {member.name}") from exc
    if not rows:
        raise ValueError(f"photometry source file has no data rows: {member.name}")
    return np.asarray(rows, dtype=np.float64)


def load_photometry_archive(path):
    """Return every original band slot, with exact IDs and recorded validity.

    ``source_row`` is the one-based data-row ordinal before filtering; blank
    lines and full-line comments are not data rows. ``(source_id, source_row,
    band)`` is a provenance key, not an official exposure/transit identifier.
    No rows are deduplicated, reordered, interpolated, or replicated.

    The pinned archive is identified by its checksum; other archives of the
    documented bounded format remain usable and are clearly marked unpinned.
    """
    path = Path(path)
    # A bounded byte snapshot keeps layout, hash and data tied to exactly the
    # same bytes even if another process replaces the input path while loading.
    with path.open("rb") as source:
        payload = source.read(MAX_ARCHIVE_BYTES + 1)
    layout = _inspect(io.BytesIO(payload), len(payload))
    chunks = {name: [] for name in _DTYPES}
    raw_counts = []
    valid_counts = []
    band_counts = []
    try:
        with _open_tar(io.BytesIO(payload)) as archive:
            for member in archive:
                sid = _source_id(member)
                if sid is None:
                    continue
                values = _read_rows(archive, member)
                count = len(values)
                observed = values[:, 2:].reshape(count, 5, 3)
                mjd = observed[:, :, 0].reshape(-1)
                magnitude = observed[:, :, 1].reshape(-1)
                error = observed[:, :, 2].reshape(-1)
                valid = (
                    np.isfinite(mjd)
                    & np.isfinite(magnitude)
                    & np.isfinite(error)
                    & (error > 0)
                    & (magnitude != -99.99)
                )
                raw_counts.append(count)
                valid_counts.append(int(valid.sum()))
                band_counts.append(valid.reshape(count, 5).sum(axis=0))
                columns = {
                    "source_id": np.full(5 * count, sid, dtype=np.int64),
                    "source_row": np.repeat(np.arange(1, count + 1, dtype=np.int32), 5),
                    "band": np.tile(np.arange(5, dtype=np.uint8), count),
                    "mjd": mjd,
                    "magnitude": magnitude,
                    "magnitude_error": error,
                    "valid": valid,
                    "ra": np.repeat(values[:, 0], 5),
                    "dec": np.repeat(values[:, 1], 5),
                }
                for name, column in columns.items():
                    chunks[name].append(column)
    except (tarfile.TarError, EOFError, OSError, zlib.error) as exc:
        raise ValueError("invalid or truncated gzip photometry tar archive") from exc
    arrays = {
        name: np.concatenate(parts).astype(_DTYPES[name], copy=False)
        for name, parts in chunks.items()
    }
    valid_by_source_band = np.asarray(band_counts, dtype=np.int64)
    totals = valid_by_source_band.sum(axis=0)
    sha256 = hashlib.sha256(payload).hexdigest()
    metadata = {
        "format": "sesar2010-table1",
        "sha256": sha256,
        "matches_pinned_archive": sha256 == PINNED_SHA256,
        "reference_provenance": dict(PINNED_PROVENANCE),
        "layout": layout,
        "band_mapping": {str(index): band for index, band in enumerate(BANDS)},
        "source_row_semantics": "one-based original data-row ordinal before any filtering",
        "official_visit_ids": False,
        "schema": {
            name: {
                "dtype": dtype.name,
                "unit": {
                    "mjd": "day",
                    "magnitude": "mag",
                    "magnitude_error": "mag",
                    "ra": "deg",
                    "dec": "deg",
                }.get(name),
            }
            for name, dtype in _DTYPES.items()
        },
        "summary": {
            "sources": len(raw_counts),
            "raw_source_rows": sum(raw_counts),
            "slots": int(arrays["valid"].size),
            "valid_slots": sum(valid_counts),
            "invalid_slots": int(arrays["valid"].size) - sum(valid_counts),
            "valid_by_band": dict(zip(BANDS, map(int, totals), strict=True)),
            "valid_groups_by_band": dict(
                zip(BANDS, map(int, (valid_by_source_band > 0).sum(axis=0)), strict=True)
            ),
            "valid_source_band_groups": int((valid_by_source_band > 0).sum()),
            "raw_rows_per_source_min": min(raw_counts),
            "raw_rows_per_source_max": max(raw_counts),
            "valid_slots_per_source_min": min(valid_counts),
            "valid_slots_per_source_max": max(valid_counts),
            "valid_slots_per_source_band_min": int(valid_by_source_band.min()),
            "valid_slots_per_source_band_max": int(valid_by_source_band.max()),
        },
    }
    return PhotometryInput(arrays, metadata)
