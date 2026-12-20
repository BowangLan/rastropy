"""Recover the small public single-exposure sample and remove variable service headers."""

import csv
import io
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlencode

import numpy as np
from astropy.table import Table

from docs.benchmarks.development275.schedule import require, sha

HERE = Path(__file__).resolve().parent
FROZEN = HERE / "neowise.csv"
FIELDS = "mjd ra dec w1mpro w1sigmpro w2mpro w2sigmpro cc_flags ph_qual qual_frame qi_fact".split()
QUERY = {
    "catalog": "neowiser_p1bs_psd",
    "spatial": "Cone",
    "objstr": "15.8349583333 14.03125",
    "radius": "2",
    "radunits": "arcsec",
    "outfmt": "1",
    "selcols": ",".join(FIELDS),
}
URL = "https://irsa.ipac.caltech.edu/cgi-bin/Gator/nph-query?" + urlencode(QUERY)


def fetch():
    return subprocess.check_output(
        [
            "curl",
            "-fsSL",
            "--proto",
            "=https",
            "--max-time",
            "120",
            "--max-filesize",
            "1048576",
            URL,
        ]
    )


def normalize(raw):
    rows = Table.read(io.BytesIO(raw), format="ascii.ipac")
    require(len(rows) == 288, "exposure count")
    rows.sort(["mjd", "ra", "dec"])
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(FIELDS)
    for row in rows:
        writer.writerow(["" if np.ma.is_masked(row[name]) else str(row[name]) for name in FIELDS])
    return stream.getvalue().encode("ascii")


if __name__ == "__main__":
    source = Path(sys.argv[1]).read_bytes() if len(sys.argv) > 1 else fetch()
    require(normalize(source) == FROZEN.read_bytes(), "NEOWISE fields changed")
    print("Matched all 288 rows", sha(FROZEN))
