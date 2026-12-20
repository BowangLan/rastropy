"""Independent DR9 reader for only the two fixed, unscaled BINTABLE schemas."""

import hashlib
import json
import re
import struct
import sys
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development362.stage import FILES, LAYOUT, SIZES, checksum

# Deliberately spell out the requested file layout rather than importing the
# consumer's field sets. Use the bytes of the two input records directly.
IDENTIFIERS = ("RELEASE", "BRICKID", "OBJID")
PHOTOMETRY = (
    *IDENTIFIERS,
    "RA",
    "DEC",
    "FLUX_G",
    "FLUX_R",
    "FLUX_Z",
    "FLUX_W1",
    "FLUX_W2",
    "MW_TRANSMISSION_R",
)
REDSHIFTS = ("Z_PHOT_MEAN", "Z_PHOT_MEDIAN", "Z_PHOT_STD", "Z_PHOT_L68", "Z_PHOT_U68")
CODES = {"B": "u1", "I": ">i2", "J": ">i4", "K": ">i8", "E": ">f4", "D": ">f8", "L": "?"}


def description(path, layout, n):
    start, offset, width = layout
    with path.open("rb") as file:
        file.seek(start)
        header = file.read(offset - start).decode("ascii")
    cards = {}
    for pos in range(0, len(header), 80):
        card = header[pos : pos + 80]
        key = card[:8].strip()
        if key == "END":
            break
        if not key.startswith(("TTYPE", "TFORM", "NAXIS", "TUNIT", "TFIELDS")):
            require(not key.startswith(("TSCAL", "TZERO", "TNULL", "TDIM")), "unexpected scaling")
            continue
        require(card[8:10] == "= " and key not in cards, "card")
        value = card[10:].lstrip()
        cards[key] = (
            value.split("'")[1].rstrip() if value.startswith("'") else int(value.split()[0])
        )
    require(cards["NAXIS1"] == width and cards["NAXIS2"] == n, "row dimensions")
    begin = 0
    fields = {}
    for j in range(1, cards["TFIELDS"] + 1):
        code = cards[f"TFORM{j}"]
        parsed = re.fullmatch(r"(\d*)([BIJKEDAL])", code)
        require(parsed is not None, code)
        length, kind = parsed.groups()
        count = int(length or "1")
        dtype = np.dtype(f"S{count}" if kind == "A" else CODES[kind])
        size = dtype.itemsize * (count if kind != "A" else 1)
        key = cards[f"TTYPE{j}"]
        require(key not in fields, "duplicate in source")
        fields[key] = dict(
            offset=begin,
            size=size,
            code=code,
            dtype=dtype.str,
            unit=cards.get(f"TUNIT{j}"),
        )
        begin += size
    require(begin == width, "field sizes")
    return fields


def fields(path, layout, n):
    data = np.memmap(path, mode="r", dtype="u1", offset=layout[1], shape=(n, layout[2]))
    info = description(path, layout, n)
    hashes = {k: hashlib.sha256() for k in info}
    for start in range(0, n, 4096):
        part = data[start : start + 4096]
        for key, spec in info.items():
            begin = spec["offset"]
            value = part[:, begin : begin + spec["size"]]
            if spec["code"] == "L":
                require(np.all((value == 84) | (value == 70)), "logical encoding")
                value = value == 84  # FITS uses ASCII T and F
            hashes[key].update(value.tobytes())
    for key, sha in hashes.items():
        info[key]["sha256"] = sha.hexdigest()
    return info, memoryview(data).cast("B")


def record(path, n):
    a, b = (path / f for f in FILES)
    p, photo = fields(a, LAYOUT[0], n)
    z, redshift = fields(b, LAYOUT[1], n)
    require(len(p) == 115 and len(z) == 14, "field count")
    require(set(p) & set(z) == set(IDENTIFIERS), "duplicate columns")
    for key in IDENTIFIERS:
        require(p[key]["sha256"] == z[key]["sha256"] and p[key]["dtype"] == z[key]["dtype"], "IDs")
    a_offsets = [(p[k]["offset"], p[k]["size"]) for k in PHOTOMETRY]
    b_offsets = [(z[k]["offset"], z[k]["size"]) for k in REDSHIFTS]
    require(sum(size for _, size in a_offsets + b_offsets) == 70, "row width")
    keep = hashlib.sha256()
    selected = hashlib.sha256()
    count = 0
    f32 = struct.Struct(">f").unpack_from
    median = z["Z_PHOT_MEDIAN"]["offset"]
    error = z["Z_PHOT_STD"]["offset"]
    flux = p["FLUX_R"]["offset"]
    for i in range(n):
        left, right = i * 449, i * 55
        if (
            f32(redshift, right + median)[0] > 0
            and f32(redshift, right + error)[0] < 0.1
            and f32(photo, left + flux)[0] > 0
        ):
            keep.update(i.to_bytes(4, "big"))
            for start, size in a_offsets:
                selected.update(photo[left + start : left + start + size])
            for start, size in b_offsets:
                selected.update(redshift[right + start : right + start + size])
            count += 1
    return dict(
        rows=n,
        inputs={f: checksum(path / f) for f in FILES},
        tables=[p, z],
        selected=count,
        indices=keep.hexdigest(),
        payload=selected.hexdigest(),
    )


def main(source):
    for task, n in SIZES.items():
        result = record(source / task, n)
        print(task, result["selected"], result["payload"], file=sys.stderr)
        print(json.dumps({task: result}, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
