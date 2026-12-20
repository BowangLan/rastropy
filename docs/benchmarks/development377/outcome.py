"""Verify every value, all masks, backing storage, metadata and exported map."""

from pathlib import Path

import numpy as np
from astropy.table import Column, MaskedColumn, Table

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development377.tasks import CATALOGS


def typename(value):
    cls = type(value)
    return cls.__module__ + "." + cls.__qualname__


def hierarchy(a):
    """Record relative offsets and types without exposing per-process addresses."""
    stack = []
    while True:
        require(isinstance(a, np.ndarray), "foreign buffer")
        stack.append((typename(a), a.shape, a.strides, a.dtype.str, a.flags.num))
        if a.base is None:
            return stack, a
        a = a.base


def record_metadata(value):
    if type(value) is list:
        return ["list", [record_metadata(v) for v in value]]
    if type(value) is dict:
        return ["dict", [(k, record_metadata(v)) for k, v in value.items()]]
    return [typename(value), repr(value)]


def messages(notes):
    return [
        (
            e.category.__module__,
            e.category.__qualname__,
            str(e.message),
            Path(e.filename).name,
            e.lineno,
        )
        for e in notes
    ]


def columns(table, tier, reference):
    case = CATALOGS[tier]
    fields = reference["columns"]
    require(type(table) is Table and len(table) == case.rows, "table")
    require(table.colnames == [s["name"] for s in fields], "names and order")
    require(not table.masked and not table.indices, "table state")
    require(reference["inputs"] == case.inputs, "input")
    rows = []
    owner = None
    owners = set()
    for col, s in zip(table.itercols(), fields, strict=True):
        label = s["name"]
        masked = "mask" in s
        require(type(col) is (MaskedColumn if masked else Column), label + " class")
        require(col.parent_table is table and col.name == label, label + " parent")
        require(
            col.dtype.str == s["dtype"] and col.shape == (case.rows, *s["sub"]), label + " layout"
        )
        chain, base = hierarchy(col)
        require(
            type(base) is np.ndarray and base.flags.owndata and base.flags.c_contiguous,
            label + " owner",
        )
        require(base.flags.writeable and col.flags.writeable, label + " writeable")
        offset = col.ctypes.data - base.ctypes.data
        if s["code"] in "LX":
            require(
                base.dtype == np.bool_ and col.flags.c_contiguous and offset == 0,
                label + " conversion",
            )
            require(
                id(base) not in owners and digest(np.asarray(col)) == s["converted"],
                label + " bits",
            )
            owners.add(id(base))
        else:
            if owner is None:
                owner = base
                require(base.shape == (case.rows,) and base.nbytes == case.nbytes, "packed records")
                require(
                    base.dtype.kind == "V" and digest(base.view(np.uint8)) == reference["storage"],
                    "all original row bytes",
                )
            require(base is owner and offset == s["offset"], label + " offset")
            strides = (case.stride, col.dtype.itemsize) if s["sub"] else (case.stride,)
            require(col.strides == strides, label + " stride")
        mask = None
        if masked:
            array = col.mask
            require(
                type(array) is np.ndarray and array.shape == col.shape and array.dtype == np.bool_,
                label + " mask layout",
            )
            require(array.flags.c_contiguous and array.flags.writeable, label + " mask storage")
            require(
                digest(array) == s["mask"] and int(array.sum()) == s["invalid"], label + " missing"
            )
            layout, root = hierarchy(array)
            require(root is not owner and id(root) not in owners, label + " private mask")
            owners.add(id(root))
            mask = dict(
                chain=layout,
                offset=array.ctypes.data - root.ctypes.data,
                shared=col.sharedmask,
                hard=col.hardmask,
                fill=record_metadata(col.fill_value),
            )
        rows.append(
            dict(
                chain=chain,
                mask=mask,
                unit=record_metadata(col.unit),
                format=record_metadata(col.info.format),
                description=record_metadata(col.info.description),
                meta=record_metadata(col.info.meta),
            )
        )
    require(owner is not None, "missing record array")
    return dict(table=record_metadata(table.meta), columns=rows)


def projection(table, count, path, tier, reference, notes):
    state = columns(table, tier, reference)
    raw = path.read_bytes()
    require(len(raw) == 2880 + 180 * 360 * 8, "FITS image size")
    require(
        count == reference["sky"]["count"] and digest(raw[2880:]) == reference["sky"]["pixels"],
        "all sky bins",
    )
    info = messages(notes)
    return dict(
        reference=digest(canonical(reference)),
        state=digest(canonical(state)),
        warnings=len(info),
        messages=digest(canonical(info)),
        output=digest(raw),
        header=digest(raw[:2880]),
        count=count,
        bytes=len(raw),
    )
