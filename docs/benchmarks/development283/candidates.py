"""Build the ZTF DR24 white dwarf candidate sample outside the timing loop."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.coordinates import SkyCoord

from benchmarks.index_lookup import BASE, FILES, input_path
from benchmarks.ztf import iter_ztf_batches
from docs.benchmarks.development275.schedule import require, sha

PARTS = (385, 386, 557, 605)
BOXES = ("11..34", "157..192")
URL = "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv"
QUERY = [
    "-source=J/MNRAS/508/3877/maincat",
    "-out.max=50000",
    "-out=GaiaEDR3,RA_ICRS,DE_ICRS,Pwd,pmRA,pmDE",
    "DE_ICRS=-32..-24",
    "Pwd=>=0.75",
]


def fetch(dest, url, *query):
    if dest.is_file():
        return
    partial = dest.with_suffix(".download")
    args = [
        "curl",
        "--proto",
        "=https",
        "--fail",
        "--silent",
        "--show-error",
        "--location",
        "--max-time",
        "300",
        "--max-filesize",
        "536870912",
        "-G",
        url,
        "-o",
        str(partial),
    ]
    for arg in query:
        args.extend(["--data-urlencode", arg])
    subprocess.run(args, check=True)
    partial.replace(dest)


def sources(folder):
    rows = []
    for box in BOXES:
        path = folder / f"wd-{box}.tsv"
        fetch(path, URL, *QUERY, f"RA_ICRS={box}")
        lines = path.read_text().splitlines()
        start = lines.index("GaiaEDR3\tRA_ICRS\tDE_ICRS\tPwd\tpmRA\tpmDE") + 3
        for line in lines[start:]:
            if line.strip() and not line.startswith("#"):
                key, *values = line.split("\t")
                rows.append((int(key), *map(float, values)))
    rows.sort()
    ids = np.array([row[0] for row in rows], "i8")
    ra, dec, pwd, pmra, pmdec = np.array([row[1:] for row in rows]).T
    require(np.all(np.diff(ids) > 0) and (pwd >= 0.75).all(), "VizieR candidates")
    require(np.isfinite([ra, dec, pmra, pmdec]).all(), "missing astrometry")
    fingerprint = hashlib.sha256(
        json.dumps(rows, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()
    pos = SkyCoord(ra, dec, unit="deg").spherical_offsets_by(5 * pmra * u.mas, 5 * pmdec * u.mas)
    return ids, pos, fingerprint


def prepare(cache, archive):
    import pyarrow.parquet as pq

    cache.mkdir(exist_ok=True, parents=True)
    ids, positions, source = sources(cache)
    print("Gaia candidates", len(ids), source, flush=True)
    matches = {}
    for part in PARTS:
        file = input_path(cache, part)
        fetch(file, f"{BASE}/Npix={part}/part0.snappy.parquet")
        require(sha(file) == FILES[part][1], file.name)
        # Positions are per object. The bounded visit reader preserves
        # their one-based file ordinals without expanding coordinates.
        columns = pq.ParquetFile(file).read(
            columns=["objectid", "objra", "objdec"], use_threads=False
        )
        catalog = {k: columns[k].to_numpy() for k in columns.column_names}
        for batch in iter_ztf_batches(file, batch_objects=16384):
            a = batch.arrays
            good = a["valid"] & (a["filterid"] == 2)
            valid = np.flatnonzero(good)
            obj, starts, counts = np.unique(
                a["object_row"][valid], return_index=True, return_counts=True
            )
            select = np.flatnonzero(counts >= 64)
            if not len(select):
                continue
            first = valid[starts[select]]
            rows = obj[select] - 1
            require(np.array_equal(a["objectid"][first], catalog["objectid"][rows]), "ZTF identity")
            c = SkyCoord(
                catalog["objra"][rows].astype(float),
                catalog["objdec"][rows].astype(float),
                unit="deg",
            )
            ix, sep, _ = c.match_to_catalog_sky(positions)
            for j in np.flatnonzero(sep.arcsec < 1.0):
                row = select[j]
                idx = valid[starts[row] : starts[row] + counts[row]]
                key = int(ids[ix[j]])
                objid = int(a["objectid"][idx[0]])
                candidate = (float(sep.arcsec[j]), objid)
                if key in matches and matches[key][0] <= candidate:
                    continue
                series = np.array([a[name][idx] for name in ("hmjd", "mag", "magerr")], dtype="<f8")
                matches[key] = (candidate, part, series)
        print(part, len(matches), flush=True)
    keys = sorted(matches)
    require(len({matches[k][0][1] for k in keys}) == len(keys), "duplicate ZTF object")
    metadata = []
    for k in keys:
        (_, obj), part, series = matches[k]
        metadata.append(
            [k, obj, part, series.shape[1], hashlib.sha256(series.tobytes()).hexdigest()]
        )
    by_part = [[row for row in metadata if row[2] == part] for part in PARTS]
    require(min(map(len, by_part)) >= 16, "insufficient matches")
    selected = [group[i] for i in range(16) for group in by_part]
    np.savez(archive, **{str(k): matches[k][2] for k, *_ in selected})
    return dict(
        sources=source,
        rows=len(ids),
        counts=list(map(len, by_part)),
        all_matches=hashlib.sha256(
            json.dumps(metadata, separators=(",", ":")).encode()
        ).hexdigest(),
        targets=selected,
    )


if __name__ == "__main__":
    cache, archive = map(Path, sys.argv[1:])
    result = prepare(cache, archive)
    archive.with_suffix(".json").write_text(json.dumps(result, indent=2) + "\n")
