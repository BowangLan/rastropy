"""Independent FT2 and registry extraction, with ERFA as the numeric reference."""

import csv
import hashlib
import io
import json
import sys
from pathlib import Path

import erfa
import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development363.stage import DATA, FILES, SITE, SIZES, verify

TIME = dict(
    TELESCOP="GLAST",
    INSTRUME="LAT",
    TIMESYS="TT",
    TIMEUNIT="s",
    MJDREFI=51910.0,
    MJDREFF=0.00074287037037037,
    TIMEREF="LOCAL",
    TIMEZERO=0.0,
    TASSIGN="SATELLITE",
)
FIRST = (
    ("START", "D", "s"),
    ("STOP", "D", "s"),
    ("SC_POSITION", "3E", "m"),
    ("LAT_GEO", "E", "deg"),
    ("LON_GEO", "E", "deg"),
    ("RAD_GEO", "D", "m"),
)
DT = np.dtype(
    {
        "names": [k[0] for k in FIRST],
        "formats": [">f8", ">f8", (">f4", 3), ">f4", ">f4", ">f8"],
        "offsets": [0, 8, 16, 28, 32, 36],
        "itemsize": 164,
    }
)
GEOGRAPHIC = ("longitude", "latitude", "elevation")
UNITS = tuple(key + "_unit" for key in GEOGRAPHIC)


def xyz(lon, lat, h):
    """Use the C library directly, bypassing Angle, representations and EarthLocation."""
    require((-180 <= lon).all() and (lon < 360).all(), "east longitude")
    require((np.abs(lat) <= 90).all() and np.isfinite(h).all(), "latitude or altitude")
    normalized = np.where(lon < 0, lon + 360.0, lon)
    vector, status = erfa.ufunc.gd2gce(
        6378137.0, 1.0 / 298.257223563, np.deg2rad(normalized), np.deg2rad(lat), h
    )
    require(not status.any() and np.isfinite(vector).all(), "ERFA status or position")
    return vector


def registry(path):
    sites = json.loads(path.read_bytes())
    require(len(sites) == SIZES["sites"], "registry size")
    labels, entries, keys, meta = [], [], {}, []
    for i, (code, record) in enumerate(sites.items()):
        require(tuple(record[k] for k in UNITS) == ("degree", "degree", "meter"), "registry units")
        name = record["name"]
        labels.append([code, name])
        aliases = list(filter(bool, record["aliases"]))
        if name not in aliases and name != code:
            aliases.append(name)
        for alias in (code, *aliases):
            keys[alias.lower()] = i
            entries.append(alias)
        meta.append(
            {k: v for k, v in record.items() if k not in {*GEOGRAPHIC, *UNITS, "name", "aliases"}}
        )
    require((len(keys), len(entries)) == (324, 407), "registry names")
    require(all(keys[code.lower()] == i for i, code in enumerate(sites)), "ambiguous site code")
    cols = [np.array([r[k] for r in sites.values()], dtype="f8") for k in GEOGRAPHIC]
    positions = xyz(*cols)
    csv_file = io.StringIO(newline="")
    writer = csv.writer(csv_file, delimiter=" ", lineterminator="\n")
    writer.writerow(("code", "name", "x", "y", "z"))
    for names, point in zip(labels, positions, strict=True):
        writer.writerow([*names, *map(float, point)])
    return dict(
        xyz=digest(positions.tobytes()),
        payload=digest(csv_file.getvalue().encode()),
        args=digest(np.column_stack(cols).tobytes()),
        labels=digest(canonical(labels)),
        aliases=digest(canonical([list(keys.items()), sorted(entries), meta])),
        keys=len(keys),
        names=len(entries),
    )


def rows(file):
    """Check the expected binary schema from the cards and map original records."""
    n = DATA[file.name]["rows"]
    with file.open("rb") as src:
        src.seek(2880)
        header = src.read(14400).decode("ascii")
    cards = {}
    for i in range(0, len(header), 80):
        card = header[i : i + 80]
        key = card[:8].strip()
        if key == "END":
            break
        if card[8:10] == "= ":
            v = card[10:].lstrip()
            cards[key] = v.split("'")[1].strip() if v.startswith("'") else v.split()[0]
    else:
        raise ValueError("incomplete binary extension")
    require(cards["XTENSION"] == "BINTABLE" and cards["EXTNAME"] == "SC_DATA", "FT2 extension")
    require(int(cards["NAXIS1"]) == DT.itemsize and int(cards["NAXIS2"]) == n, "layout")
    for i, desc in enumerate(FIRST, 1):
        require(tuple(cards[f"{k}{i}"] for k in ("TTYPE", "TFORM", "TUNIT")) == desc, "field")
        require(all(f"{k}{i}" not in cards for k in ("TZERO", "TSCAL", "TNULL", "TDIM")), "scaling")
    for k, v in TIME.items():
        require(type(v)(cards[k]) == v, f"metadata {k}")
    require(file.stat().st_size == 17280 + ((164 * n + 2879) // 2880) * 2880, "file extent")
    return np.memmap(file, dtype=DT, mode="r", offset=17280, shape=(n,))


def track(paths):
    inputs, coordinates, table = (hashlib.sha256() for _ in range(3))
    start, last, max_error = None, None, 0.0
    gaps = 0
    for path in paths:
        data = rows(path)
        a, b = (np.asarray(data[k], dtype=float) for k in ("START", "STOP"))
        require((a < b).all() and (a[1:] >= b[:-1]).all(), "intervals")
        gaps += np.count_nonzero(a[1:] > b[:-1])
        if start is None:
            start = float(a[0])
        else:
            require(a[0] >= last, "week boundary")
            gaps += int(a[0] > last)
        last = float(b[-1])
        values = [np.asarray(data[k], dtype=float) for k in ("LON_GEO", "LAT_GEO", "RAD_GEO")]
        position = xyz(*values)
        inputs.update(np.column_stack(values))
        coordinates.update(position)
        table.update(np.column_stack((a, b, position)).astype(">f8"))
        # Radii are invariant under rotations. Never compare individual axes
        # of the inertial and Earth-fixed vectors as if they shared a frame.
        norm = np.linalg.norm(np.asarray(data["SC_POSITION"], dtype=float), axis=1)
        err = np.abs(np.linalg.norm(position, axis=1) - norm)
        require(np.isfinite(err).all(), "radius")
        max_error = max(max_error, float(err.max()))
    require(max_error < 2.0, f"unexpected radius residual {max_error} m")
    return dict(
        args=inputs.hexdigest(),
        xyz=coordinates.hexdigest(),
        payload=table.hexdigest(),
        start=start,
        stop=last,
        gaps=int(gaps),
        max_radius_error_m=round(max_error, 6),
    )


def reference(base, tier):
    hashes = verify(base, tier)
    values = registry(base / SITE) if tier == "sites" else track([base / k for k in FILES[tier]])
    return dict(rows=SIZES[tier], inputs=hashes, **values)


if __name__ == "__main__":
    for tier in sys.argv[2:] or SIZES:
        print(canonical({tier: reference(Path(sys.argv[1]), tier)}).decode(), flush=True)
