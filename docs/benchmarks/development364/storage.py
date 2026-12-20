"""FT2 layout from FITS cards and independent bytes at each documented field offset."""

import json
import sys
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development363.reference import rows
from docs.benchmarks.development363.stage import DATA, FILES, STANDARD, WEEKS, verify

HERE = Path(__file__).resolve().parent
TYPE = {"D": ">f8", "E": ">f4", "3E": ">f4", "B": "|u1", "I": ">i2", "J": ">i4", "L": "|i1"}
DIMS = {"3E": (3,)}
NAMES = (STANDARD, *WEEKS)


def schema(path):
    """Read these nine simple binary extension headers without a FITS reader."""
    with path.open("rb") as stream:
        stream.seek(2880)
        block = stream.read(14400).decode("ascii")
    keys = {}
    for i in range(0, len(block), 80):
        card = block[i : i + 80]
        key = card[:8].strip()
        if key == "END":
            break
        if card[8:10] == "= ":
            require(key not in keys, "duplicate key")
            val = card[10:].lstrip()
            keys[key] = val.split("'")[1].strip() if val.startswith("'") else val.split()[0]
    else:
        raise ValueError("EXTENSION header lacks END")
    require(keys["TFIELDS"] == "31" and keys["PCOUNT"] == "0" and keys["GCOUNT"] == "1", "form")
    result = []
    start = 0
    for i in range(1, 32):
        name, fmt, unit = keys[f"TTYPE{i}"], keys[f"TFORM{i}"], keys.get(f"TUNIT{i}") or None
        require(all(f"{k}{i}" not in keys for k in ("TNULL", "TZERO", "TSCAL", "TDIM")), "raw")
        width = np.dtype(TYPE[fmt]).itemsize * (3 if fmt == "3E" else 1)
        result.append([name, fmt, unit, start, start + width])
        start += width
    require(len({name for name, *_ in result}) == 31 and start == int(keys["NAXIS1"]) == 164, "row")
    return result


def independent(path, fields):
    require(schema(path) == fields and path.name in NAMES, "FT2 fields")
    raw = rows(path).view(np.uint8).reshape(DATA[path.name]["rows"], 164)
    return [digest(raw[:, a:b].tobytes(order="C")) for _, _, _, a, b in fields]


def freeze(folder):
    verify(folder, "standard")
    verify(folder, "super")
    fields = schema(folder / STANDARD)
    columns = {name: independent(folder / name, fields) for name in NAMES}
    return dict(fields=fields, columns=columns)


def expected(tier):
    doc = json.loads((HERE / "fields.json").read_bytes())
    return doc["fields"], {k: doc["columns"][k] for k in FILES[tier]}


def identity(fields, columns):
    return digest(canonical(dict(fields=fields, columns=columns)))


if __name__ == "__main__":
    print(canonical(freeze(Path(sys.argv[1]))).decode())
