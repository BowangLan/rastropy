"""Per-read column projection using the public Astropy ASCII splitter hook.

Only Rastropy Table and QTable get this descriptor. The registered readers,
header and row selection, output table construction and masks remain Astropy's.
"""

import io
import locale
import os
import stat
import sys
from functools import partial
from pathlib import Path

import astropy
import numpy as np
from astropy.io.ascii import cds, connect, core, fixedwidth, mrt, ui
from astropy.io.registry import IORegistryError, UnifiedReadWriteMethod
from astropy.io.registry.compat import default_registry
from astropy.table import MaskedColumn
from astropy.table.connect import TableRead

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_READERS = {
    "ascii.fixed_width": fixedwidth.FixedWidth,
    "ascii.fixed_width_no_header": fixedwidth.FixedWidthNoHeader,
    "ascii.fixed_width_two_line": fixedwidth.FixedWidthTwoLine,
    "ascii.cds": cds.Cds,
    "ascii.mrt": mrt.Mrt,
}
_SPLIT = fixedwidth.FixedWidthSplitter.__call__
_STRIP = core.BaseSplitter.process_val
_CONVERT = core.BaseOutputter._convert_vals
_DEFAULT = tuple(core.TableOutputter.default_converters)
_NATIVE = _native.fixed_width_columns
_SOURCE = _native.fixed_width_source
_GET_LINES = core.BaseInputter.get_lines
_HEADER = fixedwidth.FixedWidthHeader.get_cols
_START = {
    fixedwidth.FixedWidthNoHeader: 0,
    fixedwidth.FixedWidth: 1,
    fixedwidth.FixedWidthTwoLine: 2,
}
_MAX_BYTES = 256 << 20
_TRACE = ui._read_trace
_SIMPLE = {
    "format",
    "guess",
    "fast_reader",
    "cache",
    "encoding",
    "data_start",
    "data_end",
    "header_start",
    "delimiter",
    "comment",
    "position_line",
    "strict_names",
    "col_starts",
    "col_ends",
    "names",
    "include_names",
    "exclude_names",
    "readme",
    "units",
    "descriptions",
}


def _plain_sequence(value, kind):
    return type(value) in (list, tuple) and all(type(x) is kind for x in value)


def _standard_reader(reader, options):
    from . import QTable, Table

    fmt = options.get("format")
    if type(fmt) is not str or fmt not in _READERS:
        return None
    if (
        astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or reader._cls is not Table
        and reader._cls is not QTable
        or reader.registry is not default_registry
        or "outputter_cls" in options
        or "reader_cls" in options
    ):
        return None
    # Only supply the extra keyword to the standard partial(io_read, format).
    # Respect format re-registration and user readers on either table class.
    try:
        registered = reader.registry.get_reader(fmt, reader._cls)
    except IORegistryError:
        return None
    cls = _READERS[fmt]
    if (
        type(registered) is not partial
        or registered.func is not connect.io_read
        or registered.args != (fmt,)
        or registered.keywords
        or core.FORMAT_CLASSES.get(fmt[6:]) is not cls
        or cls.data_class.splitter_class.__call__ is not _SPLIT
        or cls.data_class.splitter_class.process_val is not _STRIP
    ):
        return None
    return cls


def _can_split(args, options):
    if (
        len(args) != 1
        or type(args[0]) not in (str, type(Path()))
        or not options.keys() <= _SIMPLE
        or ui._read_trace is not _TRACE
        or getattr(_native, "fixed_width_columns", None) is not _NATIVE
    ):
        return False
    for key, value in options.items():
        if value is None or key in ("units", "descriptions"):
            continue
        if key in ("names", "include_names", "exclude_names"):
            if not _plain_sequence(value, str):
                return False
        elif key in ("col_starts", "col_ends"):
            if type(value) not in (list, tuple) or any(
                v is not None and (type(v) is not int or not 0 <= v < 2**31) for v in value
            ):
                return False
        elif key in ("guess", "fast_reader", "cache", "strict_names"):
            if type(value) is not bool:
                return False
        elif key == "readme":
            if type(value) not in (str, type(Path())):
                return False
        elif type(value) not in (int, str):
            return False
    return True


def _batch_limits(cls, options):
    # FixedWidthHeader reads at most two header lines or the first
    # selected data row. Decline all overrides of that contract.
    if (
        cls not in _START
        or {"header_start", "position_line", "comment", "readme"} & options.keys()
        or options.get("delimiter") in ("\r", "\n", "\r\n")
        or cls.inputter_class is not core.BaseInputter
        or core.BaseInputter.get_lines is not _GET_LINES
        or cls.header_class.get_cols is not _HEADER
        or cls.header_class.update_meta is not core.BaseHeader.update_meta
        or cls.data_class.process_lines is not core.BaseData.process_lines
        or cls.header_class.comment != r"\s*#"
        or cls.data_class.comment != r"\s*#"
        or getattr(_native, "fixed_width_source", None) is not _SOURCE
    ):
        return None
    start, stop = options.get("data_start", _START[cls]), options.get("data_end")
    if type(start) is not int or not 0 <= start <= 4096:
        return None
    if stop is not None and (type(stop) is not int or not 0 <= stop < 2**31):
        return None
    return start, stop


def _index(table, limits, encoding):
    if type(table) is str and ("\n" in table or "\r" in table):
        return _SOURCE(table, *limits) if 512 <= len(table) <= _MAX_BYTES else None
    if (
        type(table) not in (str, type(Path()))
        or ":" in str(table)
        or encoding not in (None, "ascii", "utf-8", "UTF-8")
        or encoding is None
        and (sys.flags.warn_default_encoding or locale.getencoding() != "UTF-8")
    ):
        return None
    # Astropy has already expanded local paths. Only speculate on bounded,
    # ordinary files. Let its original inputter handle all I/O failures.
    try:
        info = os.stat(table)
        if not stat.S_ISREG(info.st_mode) or not 512 <= info.st_size <= _MAX_BYTES:
            return None
        with io.FileIO(table, "r") as stream:
            raw = stream.read(info.st_size + 1)
            if len(raw) != info.st_size or not os.path.samestat(info, os.fstat(stream.fileno())):
                return None
    except (OSError, ValueError):
        return None
    if raw.startswith((b"BZh", b"\xfd7zXZ\x00", b"\x1f\x9d")):
        return None
    return _SOURCE(raw, *limits)


def _project(cols, lines, options, numeric, batch):
    count = len(lines) if batch is None else len(batch)
    if type(lines) is not list or not 32 <= count <= 5_000_000 or not 1 <= len(cols) <= 512:
        return None
    names = options.get("names")
    if names is None:
        names = core._deduplicate_names([c.name for c in cols])
    if len(names) != len(cols) or len(set(names)) != len(names):
        return None
    include = options.get("include_names")
    exclude = options.get("exclude_names")
    keep = [
        col
        for name, col in zip(names, cols, strict=True)
        if (include is None or name in include) and (exclude is None or name not in exclude)
    ]
    if not keep:
        return None
    spans = []
    for col in keep:
        if (
            type(col.start) is not int
            or not 0 <= col.start < 2**32
            or (col.end is not None and (type(col.end) is not int or not 0 <= col.end < 2**32))
        ):
            return None
        infer = numeric and col.type is core.NoType and col.dtype is None
        spans.append((col.start, col.end, infer))
    values = _NATIVE(lines, spans) if batch is None else batch.columns(spans)
    if values is None:
        return None
    direct = 0
    # BaseReader next applies its own name selection and masks. Only unmasked
    # numbers are installed as col.data. TableOutputter leaves preconverted
    # arrays intact. All other fields enter its normal string conversion loop.
    for col, data in zip(keep, values, strict=True):
        if type(data) is list:
            col.str_vals = data
        else:
            col.data = data
            direct += 1
    return len(keep), direct


def _restore_table_masks(result):
    from . import Table

    # The registry coerces an Astropy Table to the local subclass. That
    # introduces a view of each ordinary mask, observable via getmaskarray.
    # QTable already does the same coercion upstream and must keep its view.
    if type(result) is Table:
        for col in result.columns.values():
            if type(col) is MaskedColumn:
                mask = col._mask
                if type(mask) is np.ndarray and mask.ndim == 1 and not mask.flags.owndata:
                    col._mask = mask.copy()
    return result


class _Read(TableRead):
    __doc__ = TableRead.__doc__

    def __call__(self, *args, **kwargs):
        fmt = kwargs.get("format")
        if type(fmt) is str and fmt == "parquet":
            from ._parquet import read as read_parquet

            result = read_parquet(self, args, kwargs)
            if result is not None:
                return result
            return super().__call__(*args, **kwargs)
        if type(fmt) is str and fmt == "fits":
            from .._fits_bits import scope as bit_scope
            from .._fits_columns import scope as column_scope
            from .._fits_text import scope
            from .._fits_valid import scope as valid_scope

            with bit_scope(), column_scope(), scope(), valid_scope():
                return super().__call__(*args, **kwargs)
        if fmt is None:
            from .._fits_bits import scope as bit_scope
            from .._fits_columns import scope as column_scope
            from .._fits_text import scope as fits_scope
            from .._fits_valid import scope as valid_scope
            from ._ecsv_read import scope

            with bit_scope(), column_scope(), fits_scope(), valid_scope(), scope():
                if (
                    len(args) == 1
                    and type(args[0]) in (str, type(Path()))
                    and str(args[0]).lower().endswith((".parquet", ".parq"))
                ):
                    from ._parquet import read as read_parquet

                    result = read_parquet(self, args, kwargs)
                    if result is not None:
                        return result
                return super().__call__(*args, **kwargs)
        if type(fmt) is str and fmt in ("ascii.ecsv", "ascii"):
            from ._ecsv_read import scope

            with scope():
                return super().__call__(*args, **kwargs)
        cls = _standard_reader(self, kwargs)
        if cls is None:
            return super().__call__(*args, **kwargs)
        if not acceleration_enabled() or not _can_split(args, kwargs):
            return _restore_table_masks(super().__call__(*args, **kwargs))
        numeric = (
            cls not in (cds.Cds, mrt.Mrt)
            and core.TableOutputter._convert_vals is _CONVERT
            and len(core.TableOutputter.default_converters) == len(_DEFAULT)
            and all(
                a is b
                for a, b in zip(core.TableOutputter.default_converters, _DEFAULT, strict=True)
            )
            and not core.TableOutputter.converters
            and _native.ephemeris_rounding_nearest()
        )

        # Both hooks are local to one call. On success the header gets
        # the real prefix and all comments. The splitter gets all data.
        limits = _batch_limits(cls, kwargs)
        batch = None
        # With guessing enabled ui.read eagerly loads the file, before
        # constructing its inputter. An explicit fixed-width format has
        # only one compatible reader. Give that same guesser the actual
        # header/comment lines, keeping the full indexed data for Splitter.
        # In particular we do not override guess or the fast-reader policy.
        guessing = kwargs.get("guess")
        if guessing is None:
            guessing = ui._GUESS
        if limits is not None and guessing:
            path = os.fspath(args[0])
            if not path.startswith("~") and "\n" not in path and "\r" not in path:
                batch = _index(args[0], limits, kwargs.get("encoding"))
                if batch is not None:
                    args = (batch.header(),)

        class Inputter(core.BaseInputter):
            def get_lines(self, table, newline=None):
                nonlocal batch
                if batch is not None:
                    return batch.header()
                if newline is None:
                    batch = _index(table, limits, self.encoding)
                if batch is None:
                    return super().get_lines(table, newline)
                return batch.header()

        class Splitter(cls.data_class.splitter_class):
            def __call__(self, lines):
                counts = _project(self.cols, lines, kwargs, numeric, batch)
                if counts is None:
                    record_dispatch("table.read", "astropy", "reference fixed-width splitter")
                    return super().__call__(lines if batch is None else batch.materialize())
                kept, direct = counts
                reason = f"fixed width: {kept}/{len(self.cols)} columns, {direct} numeric"
                if batch is not None:
                    reason = ("gzip, " if batch.compressed else "indexed, ") + reason
                record_dispatch("table.read", "rust", reason)
                # Values are already transposed. BaseReader.read has no
                # remaining string rows to append to the column objects.
                return iter(())

        hooks = {"data_splitter_cls": Splitter}
        if limits is not None:
            hooks["inputter_cls"] = Inputter
        try:
            result = super().__call__(*args, **hooks, **kwargs)
            return _restore_table_masks(result)
        finally:
            batch = None
            # The upstream trace is public via ascii.get_read_trace(). Only
            # remove the argument we supplied, never another reader's hook.
            for entry in _TRACE:
                opts = entry.get("kwargs", {})
                for name, hook in hooks.items():
                    if opts.get(name) is hook:
                        del opts[name]


read = UnifiedReadWriteMethod(_Read)
