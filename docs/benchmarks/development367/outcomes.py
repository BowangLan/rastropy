"""Check all bytes and independent owners after the catalog was delivered."""

import hashlib

import numpy as np
from astropy.io import fits
from astropy.table import Column, Table

from docs.benchmarks.development275.schedule import require


def inspect_fields(result, ref, *, table):
    fields = ref["columns"]
    names = [f["name"] for f in fields]
    if table:
        require(type(result) is Table and result.colnames == names, "Table names")
        require(
            result.masked is False and not result.meta and result.primary_key is None, "Table state"
        )
        cols = list(result.itercols())
    else:
        require(type(result) is fits.ColDefs and result.names == names, "FITS column names")
        cols = list(result)
    owners = set()
    for field, col in zip(fields, cols, strict=True):
        name = field["name"]
        require(col.name == name, "order")
        if table:
            require(type(col) is Column and col.parent_table is result, "parent")
            require(
                col.format is col.description is col.unit is None
                and not col.indices
                and not col.meta,
                "Table column state",
            )
            owner = col.base
            require(
                type(owner) is np.ndarray
                and not col.flags.owndata
                and col.shape == owner.shape
                and owner.dtype == col.dtype
                and col.strides == owner.strides
                and np.shares_memory(col, owner),
                "Column view",
            )
        else:
            require(
                type(col) is fits.Column
                and str(col.format) == field["fmt"]
                and col._parent_fits_rec is None,
                "FITS column state",
            )
            owner = col.array
        require(
            type(owner) is np.ndarray
            and owner.flags.owndata
            and owner.flags.writeable
            and owner.flags.c_contiguous
            and owner.flags.aligned
            and owner.base is None,
            "independent storage",
        )
        owners.add(id(owner))
        dtype = field["dtype"]
        if table and field["fmt"].endswith("A"):
            dtype = f"<U{field['width']}"
        require(owner.dtype.str == dtype and list(owner.shape) == field["shape"], f"layout {name}")
        expected = field["table" if table else "storage"]
        require(
            hashlib.sha256(memoryview(owner).cast("B")).hexdigest() == expected, f"payload {name}"
        )
    require(len(owners) == len(fields), "distinct owners")
    # Every visit also writes through two scalar/vector views. This happens
    # after hashing. Both edits must stay local to this copy.
    first, second = ("RA", "DEC")
    a, b = (result[k] if table else result[k].array for k in (first, second))
    old_a, old_b = a[0], b[0]
    a[0] = -1.0
    require(a[0] == -1.0 and b[0] == old_b, "independent edit")
    a[0] = old_a
    vector = next(f["name"] for f in fields if len(f["shape"]) == 2)
    values = result[vector] if table else result[vector].array
    old = values[-1, -1]
    values[-1, -1] = 37
    require(values[-1, -1] == 37 and b[0] == old_b, "vector edit")
    values[-1, -1] = old


def inspect_close(hdus, cols, identity, data):
    hdu = hdus[1]
    require(data() is None and "data" not in vars(hdu) and hdu.columns is cols, "record released")
    require(
        all(c is retained for c, retained in zip(cols, identity, strict=True)), "column identity"
    )
    require(hdu._file.closed and hdu._file._mmap is None, "file state")
    originals = [c.array for c in cols]
    hdus.close()
    require(all(c.array is arr for c, arr in zip(cols, originals, strict=True)), "second close")
