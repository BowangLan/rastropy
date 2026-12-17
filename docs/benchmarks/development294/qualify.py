"""Compare delayed column definitions, FITS cards and every loaded field on real files."""

import hashlib
import json
import warnings
from contextlib import nullcontext

from astropy.io import fits
from astropy.io.fits.column import Delayed

import rastropy


def require(ok, message):
    if not ok:
        raise ValueError(message)


def stamp(value):
    return hashlib.sha256(
        json.dumps(value, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def array(a):
    return [
        type(a).__name__,
        a.shape,
        a.strides,
        a.dtype.str,
        a.flags.num,
        hashlib.sha256(a.tobytes()).hexdigest(),
    ]


def definitions(h, pending):
    cols = h.columns
    require(h._data_loaded is not pending, "load state")
    require(cols._listeners[id(h)] is h, "missing HDU listener")
    state = []
    for i, col in enumerate(cols):
        require(col._listeners[id(cols)] is cols, "missing ColDefs listener")
        values = col.array
        if pending:
            require(type(values) is Delayed and values.field == i, "missing delayed field")
        fmt = col.format
        attrs = [
            (k, type(v).__name__, repr(v))
            for k, v in vars(col).items()
            if k not in ("array", "_listeners", "_parent_fits_rec")
        ]
        state.append(
            [
                tuple(vars(col)),
                attrs,
                type(fmt).__name__,
                str(fmt),
                [(k, type(v).__name__, repr(v)) for k, v in vars(fmt).items()],
                col._parent_fits_rec is None,
                None if pending else array(values),
            ]
        )
    cards = [[(k, type(v).__name__, repr(v)) for k, v in vars(c).items()] for c in h.header._cards]
    return stamp([state, cards])


def collect(paths):
    tables = []
    cells = 0
    columns = 0
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        for p in paths:
            with fits.open(p, memmap=False) as hdus:
                for h in hdus:
                    if type(h) is not fits.BinTableHDU:
                        continue
                    before = definitions(h, True)
                    c = h.columns
                    data = h.data
                    require(data.columns is c and h.columns is c, "column replacement")
                    require(c._listeners[id(data)] is data, "missing record listener")
                    require(all(x in data._col_weakrefs for x in c), "weak references")
                    fields = []
                    for k in data.dtype.names:
                        v = data.field(k)
                        fields.append([k, array(v)])
                        cells += v.size
                        columns += 1
                    tables.append(
                        stamp(
                            [
                                p.name,
                                before,
                                definitions(h, False),
                                fields,
                                repr(data.dtype.descr),
                                list(data._converted),
                            ]
                        )
                    )
    require(not seen, str(seen[:2]))
    return dict(tables=tables, columns=columns, cells=cells)


def dispatch(calls):
    return [list(key) + [n] for key, n in sorted(calls.items())]


def check(paths):
    configurations = [nullcontext, rastropy.accelerate_fits_columns, rastropy.accelerate_fits]
    counts = []
    reference = None
    for scope in configurations:
        with rastropy.capture_dispatch() as calls, scope():
            result = collect(paths)
        if reference is None:
            reference = result
        else:
            require(result == reference, "definition, listener, state or field mismatch")
            require(
                calls["fits.columns", "rust", "binary header"] == len(reference["tables"]),
                "missing Rust header dispatch",
            )
        counts.append(dispatch(calls))
    return dict(
        tables=len(reference["tables"]),
        columns=reference["columns"],
        cells=reference["cells"],
        sha256=stamp(reference),
        dispatch=counts,
    )
