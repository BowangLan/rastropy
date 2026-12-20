"""Recover the 823 published positions, then query AllWISE and NEOWISE one batch at a time."""

import argparse
import csv
import io
import math
import re
import subprocess
from pathlib import Path

from astropy.table import Table

from docs.benchmarks.development275.schedule import require, sha

HERE = Path(__file__).resolve().parent
CATALOG = (
    "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv?"
    "-source=J%2FA%2BA%2F695%2FA228&-out.all&-out.max=unlimited"
)
GATOR = "https://irsa.ipac.caltech.edu/cgi-bin/Gator/nph-query"
KEYS = (
    "ParentSamp Name RAJ2000 DEJ2000 RefTime startW1 endW1 startW2 endW2 npointsW1 npointsW2"
).split()
TABLES = {
    "all": (
        "allwise_p3as_mep",
        "mjd ra dec cntr_mf w1mpro_ep w1sigmpro_ep w2mpro_ep w2sigmpro_ep cc_flags".split(),
    ),
    "neo": (
        "neowiser_p1bs_psd",
        "mjd ra dec w1mpro w1sigmpro w2mpro w2sigmpro cc_flags ph_qual qual_frame qi_fact".split(),
    ),
}
SIZE = 64
NEO_SIZE = 16
TOTAL = 823


def hosts(raw):
    """Use the corrected catalog published under the original VizieR identifier."""
    text = raw.decode("utf-8")
    require("corrected version, 30-Jun-2026" in text, "check table version")
    require("10.26093/cds/vizier.36950228" in text, "catalog")
    lines = [line for line in text.splitlines() if line and not line.startswith("#")]
    fields = lines[0].split("\t")
    source = csv.DictReader(lines[3:], fieldnames=fields, delimiter="\t")
    rows = [{k: row[k].strip() for k in KEYS} for row in source]
    require(len(rows) == TOTAL and len({int(t["ParentSamp"]) for t in rows}) == TOTAL, "host count")
    for t in rows:
        require(int(t["ParentSamp"]) > 0 and t["Name"], "source identity")
        require(0 <= float(t["RAJ2000"]) < 360 and abs(float(t["DEJ2000"])) <= 90, "position")
        require(math.isfinite(float(t["RefTime"])), "published peak")
        for b in ("W1", "W2"):
            require(9 <= int(t["npoints" + b]) <= 21, "catalog sampling")
            a, z = (float(t[s + b]) for s in ("start", "end"))
            require(math.isfinite(a) and math.isfinite(z) and a <= z, "published interval")
    return sorted(rows, key=lambda t: int(t["ParentSamp"]))


def positions(rows):
    """Send just the public coordinates and the numeric public identifier."""
    table = Table(
        {
            "ra": [float(t["RAJ2000"]) for t in rows],
            "dec": [float(t["DEJ2000"]) for t in rows],
            "sample": [int(t["ParentSamp"]) for t in rows],
        }
    )
    f = io.StringIO()
    table.write(f, format="ascii.ipac")
    return f.getvalue().encode("ascii")


def fetch(table=None, rows=None):
    cmd = [
        "curl",
        "-fsSL",
        "--proto",
        "=https",
        "--connect-timeout",
        "30",
        "--max-time",
        "1200",
        "--max-filesize",
        "134217728",
    ]
    if table is None:
        return subprocess.check_output([*cmd, CATALOG])
    name, fields = TABLES[table]
    return subprocess.check_output(
        [
            *cmd,
            "-F",
            "filename=@-;filename=flaires.tbl",
            "-F",
            "spatial=Upload",
            "-F",
            "uradius=2",
            "-F",
            "uradunits=arcsec",
            "-F",
            f"catalog={name}",
            "-F",
            "outfmt=1",
            "-F",
            "selcols=" + ",".join(fields),
            GATOR,
        ],
        input=positions(rows),
    )


def count(raw, table):
    n = re.search(rb"(?m)^\\RowsRetrieved\s*=\s*(\d+)", raw)
    require(n and TABLES[table][0].encode() in raw[:2048], "Gator status")
    total = int(n[1])
    lines = raw.splitlines()
    index = next((i for i, line in enumerate(lines) if line.startswith(b"|")), None)
    require(index is not None and total == len(lines) - index - 4, "partial result")
    require(all(line.startswith(b"|") for line in lines[index : index + 4]), "IPAC header")
    require(total < 100_000 and raw.endswith(b"\n"), "check truncation")
    return total


def batches(rows):
    for start in range(0, len(rows), SIZE):
        for table in TABLES:
            # Keep the completed pilot intact. Smaller NEOWISE requests
            # avoid long server queries in the denser fields.
            size = NEO_SIZE if table == "neo" and start else SIZE
            group = rows[start : start + SIZE]
            for j in range(0, len(group), size):
                suffix = f"-{j // size}" if size < SIZE else ""
                name = f"{table}-{start // SIZE:02d}{suffix}.tbl"
                yield table, name, group[j : j + size]


def download(folder):
    folder.mkdir(exist_ok=True, parents=True)
    catalog = folder / "695.tsv"
    if not catalog.exists():
        raw = fetch()
        hosts(raw)
        with catalog.open("xb") as f:
            f.write(raw)
    targets = hosts(catalog.read_bytes())
    for table, filename, rows in batches(targets):
        dest = folder / filename
        cached = dest.exists()
        if not cached:
            print(f"Requesting {table} on {len(rows)} positions", filename, flush=True)
            raw = fetch(table, rows)
            try:
                count(raw, table)
            except ValueError:
                print("Unexpected archive response", len(raw), raw[:512], flush=True)
                raise
            with dest.open("xb") as f:
                f.write(raw)
        print(
            filename,
            count(dest.read_bytes(), table),
            sha(dest),
            "cached" if cached else "",
            flush=True,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    download(p.parse_args().folder)
