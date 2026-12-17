"""Batch fixed numeric FITS column definitions on the original Astropy classes."""

import math
import re
import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from hashlib import sha256
from pathlib import Path
from types import BuiltinFunctionType

import astropy
import numpy as np
from astropy.io import fits
from astropy.io.fits import (
    BinTableHDU,
    Card,
    ColDefs,
    Column,
    FITS_rec,
    Header,
    card,
    column,
    header,
)

from . import _native
from ._config import acceleration_enabled, record_dispatch

_KERNEL = getattr(_native, "fits_column_cards", None)
_ACTIVE = ContextVar("rastropy_fits_columns", default=None)
_TABLE = ColDefs._init_from_table
_ARRAY = ColDefs._init_from_array
_FORMAT = column._ColumnFormat
_NAMES = column.KEYWORD_NAMES
_ATTRS = column.KEYWORD_ATTRIBUTES
_NAME = re.compile("[a-zA-Z0-9_]{1,68}")
_TYPES = {"u1", "i2", "i4", "i8", "f4", "f8", "c8", "c16"}
# Keyword fields are assigned in Astropy's order, including absent fields.
_EMPTY = dict.fromkeys("_" + attr for attr in _ATTRS)
_BINDINGS = tuple(
    (obj, name, vars(obj)[name])
    for obj, names in (
        (
            column,
            "Column ColDefs Card Delayed _ColumnFormat _parse_tdisp_format _parse_tdim TDEF_RE",
        ),
        (Header, "__getitem__ __iter__ _cardindex"),
        (Card, "value keyword field_specifier _parse_value _check_if_rvkc _split _value_NFSC_RE"),
        (ColDefs, "__init__ _col_format_cls"),
        (Column, "__init__ _verify_keywords _determine_formats _convert_to_valid_data_type array"),
        (column.ColumnAttribute, "__set__"),
        (_FORMAT, "__new__ recformat from_recformat"),
    )
    for name in names.split()
)
_VALIDATORS = tuple((vars(Column)[k], vars(Column)[k]._validator) for k in _ATTRS)


def _pinned():
    try:
        return all(
            sha256(Path(m.__file__).read_bytes()).hexdigest() == digest
            for m, digest in (
                (column, "6358b03428a0857d8bd9a0e502657c46bde97fe88684652e3bbcf69908c58c68"),
                (card, "8676456f3086c62311c5788409afa205f03c33d6765d8c16d72d242eb44ce446"),
                (header, "afa2f41f617bd6c73d429f09efd843621965b3d64da6cf1608f983352a5fe906"),
            )
        )
    except (OSError, TypeError, AttributeError):
        return False


_PINNED = _pinned()


def _ready():
    return (
        _PINNED
        and sys.implementation.name == "cpython"
        and astropy.__version__ == "7.2.4"
        and np.__version__ in ("2.4.6", "2.5.5")
        and type(_KERNEL) is BuiltinFunctionType
        and getattr(_native, "fits_column_cards", None) is _KERNEL
        and _KERNEL.__self__ is _native
        and _KERNEL.__name__ == "fits_column_cards"
        and Card.length == 80
        and column.KEYWORD_NAMES is _NAMES
        and column.KEYWORD_ATTRIBUTES is _ATTRS
        and tuple(column.KEYWORD_TO_ATTRIBUTE.items()) == tuple(zip(_NAMES, _ATTRS, strict=True))
        and all(vars(obj).get(k) is fn for obj, k, fn in _BINDINGS)
        and all(
            vars(Column).get(k) is field and field._validator is validator
            for k, (field, validator) in zip(_ATTRS, _VALIDATORS, strict=True)
        )
    )


def _build(attrs, array, physical):
    # No listener exists on a new Column. Only the five admitted attributes
    # can be non-None. Name syntax was checked before entering this function.
    valid, invalid = Column._verify_keywords(**attrs)
    if invalid:
        return None
    obj = object.__new__(Column)
    state = obj.__dict__
    state.update(_EMPTY)
    state["_name"] = valid["name"]
    state["_format"] = valid["format"]
    state["_unit"] = valid.get("unit")
    state["_disp"] = valid.get("disp")
    state["_dim"] = attrs.get("dim")
    state["_dims"] = valid.get("dim")
    state["_pseudo_unsigned_ints"] = False
    state["_physical_values"] = physical
    state["_parent_fits_rec"] = None
    obj.array = obj._convert_to_valid_data_type(array)
    return obj


def _table_columns(table):
    hdr = table._header
    if (
        type(hdr) is not Header
        or hdr._modified
        or hdr._rvkc_indices
        or len(hdr._cards) > 16384
        or fits.conf.strip_header_whitespace is not True
    ):
        return None
    selected = []
    images = []
    for pos, c in enumerate(hdr._cards):
        if type(c) is not Card or type(c._keyword) is not str:
            return None
        if not c._keyword.startswith(_NAMES):
            continue
        if (
            c._modified
            or c._invalid
            or c._hierarch
            or c._field_specifier is not None
            or c._value is not None
            or c._valuestring is not None
            or type(c._image) is not str
            or len(c._image) != 80
            or not c._image.isascii()
            or hdr._keyword_indices.get(c._keyword) != [pos]
        ):
            return None
        selected.append(c)
        images.append(c._image)
    if not selected:
        return None
    n = hdr["TFIELDS"]
    if type(n) is not int or not 1 <= n <= 999:
        return None
    fields = _KERNEL("".join(images).encode("ascii"), n)
    if fields is None:
        return None
    attributes = [{} for _ in range(n)]
    for c, (idx, key, attr, raw, _) in zip(selected, fields, strict=True):
        if key != c._keyword:
            return None
        value = raw.rstrip()
        attributes[idx][attr] = _FORMAT(value) if attr == "format" else value

    columns = []
    for idx, attrs in enumerate(attributes):
        col = _build(attrs, column.Delayed(table, idx), False)
        if col is None:
            return None
        columns.append(col)
    # Publish cached values only after the entire definition is admissible.
    # Comments, raw images and verification state remain lazy.
    for c, (_, _, _, raw, quoted) in zip(selected, fields, strict=True):
        c._value = raw
        c._valuestring = quoted
    return columns


def _array_columns(a):
    if type(a) not in (np.ndarray, np.recarray, FITS_rec) or a.ndim != 1:
        return None
    dtype = a.dtype
    if (
        not dtype.names
        or dtype.metadata is not None
        or dtype.hasobject
        or len(dtype.names) > 999
        or len(dtype.fields) != len(dtype.names)
    ):
        return None
    plan = []
    for name in dtype.names:
        if type(name) is not str or _NAME.fullmatch(name) is None:
            return None
        field = dtype.fields[name][0]
        if (
            field.metadata is not None
            or field.base.metadata is not None
            or field.base.str[1:] not in _TYPES
            or len(field.shape) > 8
            or not 1 <= math.prod(field.shape) < 100_000_000
        ):
            return None
        dims = field.shape[::-1]
        dim = "(" + ",".join(map(str, dims)) + ")" if dims else None
        plan.append(dict(name=name, format=_FORMAT.from_recformat(field), dim=dim))
    cols = []
    for attrs in plan:
        col = _build(attrs, a.view(np.ndarray)[attrs["name"]], True)
        if col is None:
            return None
        cols.append(col)
    return cols


@contextmanager
def scope():
    if (
        threading.current_thread() is not threading.main_thread()
        or _ACTIVE.get() is not None
        or not acceleration_enabled()
        or ColDefs._init_from_table is not _TABLE
        or ColDefs._init_from_array is not _ARRAY
        or not _ready()
    ):
        yield
        return

    owner = object()

    def enabled(self):
        return (
            type(self) is ColDefs
            and _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and acceleration_enabled()
            and ColDefs._init_from_table is table
            and ColDefs._init_from_array is array
            and _ready()
        )

    @wraps(_TABLE)
    def table(self, table):
        if type(table) is BinTableHDU and enabled(self):
            columns = _table_columns(table)
            if columns is not None:
                self.columns = columns
                self._add_listener(table)
                record_dispatch("fits.columns", "rust", "binary header")
                return
        return _TABLE(self, table)

    @wraps(_ARRAY)
    def array(self, array):
        if enabled(self):
            columns = _array_columns(array)
            if columns is not None:
                self.columns = columns
                record_dispatch("fits.columns", "python", "numeric record")
                return
        return _ARRAY(self, array)

    token = _ACTIVE.set(owner)
    try:
        ColDefs._init_from_table = table
        ColDefs._init_from_array = array
        yield
    finally:
        _ACTIVE.reset(token)
        if ColDefs._init_from_table is table:
            ColDefs._init_from_table = _TABLE
        if ColDefs._init_from_array is array:
            ColDefs._init_from_array = _ARRAY
