"""Parse the body of an ephemeral Astropy ECSV reader into typed columns."""

import csv
import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

import astropy
import numpy as np
from astropy.io.ascii import core, ecsv, ui

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_READER = ecsv.Ecsv
_READ = core.BaseReader.read
_COLUMNS = getattr(_native, "ecsv_columns", None)
_ACTIVE = ContextVar("rastropy_ecsv_read", default=None)
_UI = (ui.read.__code__, ui._guess.__code__)
_BINDINGS = tuple(
    (owner, k, getattr(owner, k))
    for owner, keys in (
        (core.BaseReader, ("read",)),
        (core.BaseInputter, ("get_lines", "process_lines")),
        (core.DefaultSplitter, ("__call__", "process_val", "process_line")),
        (ecsv.EcsvHeader, ("get_cols", "process_lines", "update_meta")),
        (
            ecsv.EcsvData,
            (
                "process_lines",
                "get_data_lines",
                "get_str_vals",
                "masks",
                "_set_masks",
                "_set_fill_values",
            ),
        ),
        (ecsv.EcsvOutputter, ("__call__", "_convert_vals")),
        (ecsv, ("convert_numpy",)),
        (core, ("_apply_include_exclude_names",)),
        (csv, ("reader", "field_size_limit")),
        (np, ("array", "asarray")),
    )
    for k in keys
)


def _prefix(text):
    # Use only an unambiguous prefix through the CSV names line.
    # The original EcsvHeader reads this prefix exactly once, even on decline.
    pos = 0
    for _ in range(8192):
        end = text.find("\n", pos, 1 << 20)
        if end < 0:
            return None
        line = text[pos : end + 1].splitlines()
        if len(line) != 1:
            return None
        pos = end + 1
        row = line[0].strip()
        if row and not row.startswith("#"):
            return text[:pos]
    return None


def _eligible(reader, text):
    if (
        type(text) is not str
        or not 8192 <= len(text) <= 512 << 20
        or "\n" not in text
        or astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or _COLUMNS is None
        or getattr(_native, "ecsv_columns", None) is not _COLUMNS
        or type(reader.inputter) is not core.BaseInputter
        or type(reader.header) is not ecsv.EcsvHeader
        or type(reader.header.splitter) is not ecsv.ECSVHeaderSplitter
        or type(reader.outputter) is not ecsv.EcsvOutputter
        or type(reader.data) is not ecsv.EcsvData
        or type(reader.data.splitter) is not core.DefaultSplitter
        or any(getattr(owner, k, None) is not ref for owner, k, ref in _BINDINGS)
    ):
        return False
    data = reader.data
    split = data.splitter
    fill = data.fill_values
    return (
        type(data.start_line) is int
        and data.start_line == 1
        and data.end_line is None
        and type(data.comment) is str
        and data.comment == r"\s*#"
        and type(reader.header.comment) is str
        and reader.header.comment == data.comment
        and type(reader.header.splitter.delimiter) is str
        and reader.header.splitter.delimiter in (" ", ",")
        and type(fill) is list
        and len(fill) == 1
        and type(fill[0]) is tuple
        and all(type(x) is str for x in fill[0])
        and fill[0] == ("", "0")
        and split.skipinitialspace is True
        and split.doublequote is True
        and split.escapechar is None
        and type(split.quoting) is int
        and split.quoting == csv.QUOTE_MINIMAL
        and type(split.quotechar) is str
        and split.quotechar == '"'
        and not {"process_val", "process_line"}.intersection(vars(split))
        and "get_str_vals" not in vars(data)
        and "_convert_vals" not in vars(reader.outputter)
        and _native.ephemeris_rounding_nearest()
    )


def _decode(reader, text, header):
    data = reader.data
    sep = data.splitter.delimiter
    if type(sep) is not str or sep not in (" ", ","):
        return None
    if any(
        type(c) is not core.Column or type(c.dtype) is not str or c.shape or c.subtype is not None
        for c in reader.cols
    ):
        return None
    # Projection can change which positions EcsvData._set_fill_values fills.
    # Reject numeric blanks when the default all-column rule may not apply.
    fill = all(
        x is None
        for x in (
            data.fill_include_names,
            data.fill_exclude_names,
            reader.include_names,
            reader.exclude_names,
        )
    )
    limit = csv.field_size_limit()
    if limit <= 0:
        return None
    try:
        return _COLUMNS(
            text, len(header.encode("utf-8")), [c.dtype for c in reader.cols], sep, limit, fill
        )
    except UnicodeEncodeError:
        # A Python string may contain an unpaired surrogate.
        return None


def _read(reader, text, header):
    data = reader.data
    output = reader.outputter
    native = {}

    def rows():
        parsed = _decode(reader, text, header)
        if parsed is None:
            # No data has been installed. Recover every row for Astropy's
            # original parser and diagnostics without reopening the input.
            reader.lines = reader.inputter.get_lines(text)
            data.get_data_lines(reader.lines)
            record_dispatch("table.read.ecsv", "astropy", "reference")
            return ecsv.EcsvData.get_str_vals(data)
        for col, values in zip(reader.cols, parsed, strict=True):
            if type(values) is list:
                col.str_vals = values
            else:
                native[id(col)] = values
        record_dispatch("table.read.ecsv", "rust", "scalar columns")
        return iter(())

    def convert(cols):
        # The reference has applied names, projection and string fills.
        # Only numeric columns bypass conversion from per-field strings.
        if not native:
            return ecsv.EcsvOutputter._convert_vals(output, cols)
        for col in cols:
            if id(col) in native:
                col.data, mask = native[id(col)]
                if mask is not None:
                    col.mask = mask
            else:
                ecsv.EcsvOutputter._convert_vals(output, [col])

    data.get_str_vals = rows
    output._convert_vals = convert
    try:
        return _READ(reader, header)
    finally:
        del data.get_str_vals, output._convert_vals


@contextmanager
def scope():
    """Limit acceleration to the public ASCII UI and a private reader instance."""
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or "read" in vars(_READER)
        or _READER.read is not _READ
        or _READ.__module__ != core.__name__
    ):
        yield
        return
    owner = object()

    @wraps(_READ)
    def dispatch(self, table):
        if (
            type(self) is _READER
            and _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and vars(_READER).get("read") is dispatch
            and acceleration_enabled()
            and sys._getframe(1).f_code in _UI
            and _eligible(self, table)
        ):
            header = _prefix(table)
            if header is not None:
                return _read(self, table, header)
        return _READ(self, table)

    token = _ACTIVE.set(owner)
    try:
        _READER.read = dispatch
        yield
    finally:
        _ACTIVE.reset(token)
        if vars(_READER).get("read") is dispatch:
            del _READER.read
