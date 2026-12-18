"""Compare each local import with the corresponding Astropy class on study 232 files."""

import hashlib
import json
import sys
import tempfile
import warnings
from pathlib import Path

import numpy as np
from astropy import table as reference
from astropy.io.fits import connect

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development349 import survey
from rastropy import capture_dispatch
from rastropy import table as local


def visit(cls, src, dst, expected):
    bindings = connect.read_table_fits, connect.table_to_hdu
    with warnings.catch_warnings(record=True) as notices, capture_dispatch() as calls:
        warnings.simplefilter("always")
        t = cls.read(src)
        require(type(t) is cls and not t.masked, "reader class")
        rows = []
        for c in t.itercols():
            rows.append(
                [
                    c.info.name,
                    type(c).__name__,
                    c.dtype.str,
                    list(c.shape),
                    list(c.strides),
                    c.flags.num,
                    str(c.unit),
                    c.info.description,
                    c.info.format,
                    repr(c.info.meta),
                    hashlib.sha256(np.asarray(c).tobytes()).hexdigest(),
                ]
            )
        require([r[-1] for r in rows] == expected, "source fields")
        meta = repr(t.meta)
        require(t.write(dst) is None, "return")
        require(meta == repr(t.meta), "header unchanged")
        with dst.open("rb") as stream:
            output = hashlib.file_digest(stream, "sha256").hexdigest()
        dst.unlink()
    require(bindings == (connect.read_table_fits, connect.table_to_hdu), "bindings")
    messages = [[w.category.__name__, str(w.message)] for w in notices]
    stamp = hashlib.sha256(json.dumps([rows, meta, messages]).encode()).hexdigest()
    return dict(snapshot=stamp, output=output, notices=len(messages)), calls


def dr12_quantities(src, fields):
    # Astropy QTable promotes integer columns bearing a unit to binary64.
    # Recompute their expected bytes directly from the big-endian integers.
    spec = survey.INPUTS["large"]
    raw = src.read_bytes()
    result = fields.copy()
    pos = spec["offset"]
    for i, width in enumerate(survey.WIDTHS["large"]):
        if i in (3, 4, 5, 6, 10, 11, 12, 13, 14, 15, 16, 17):
            words = np.ndarray((spec["n"],), f">i{width}", raw, pos, (spec["row"],))
            result[i] = hashlib.sha256(words.astype("f8").tobytes()).hexdigest()
        pos += width
    return result


def run(folder):
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "copy.fits"
        for size in survey.WIDTHS:
            src = folder / (size + ".fits")
            expected = survey.fields(src, size)
            out[size] = {}
            for name in ("Table", "QTable"):
                if size == "large" and name == "QTable":
                    expected = dr12_quantities(src, expected)
                stock, base = visit(getattr(reference, name), src, path, expected)
                fast, active = visit(getattr(local, name), src, path, expected)
                require(stock == fast and not base, "parity")
                require(active["fits.table_read", "rust", "complete"] == 1, "read guard")
                packed = int(size != "large" and name == "Table")
                require(active["fits.table_write", "rust", "fixed"] == packed, "writer")
                require(active["fits.table_release", "python", "parent"] == packed, "release")
                out[size][name] = dict(stock, dispatch={"|".join(k): v for k, v in active.items()})
    return out


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
