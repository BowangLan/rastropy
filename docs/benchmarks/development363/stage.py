"""Fetch or verify the requested unmodified source objects before benchmarking."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.development275.schedule import require

HERE = Path(__file__).resolve().parent
DATA = json.loads((HERE / "inputs.json").read_bytes())
WEEKS = tuple(f"lat_1sec_spacecraft_weekly_w{n}_p310_v001.fits" for n in range(500, 508))
SITE = "sites.json"
STANDARD = "lat_spacecraft_weekly_w510_p310_v001.fits"
FILES = dict(sites=(SITE,), standard=(STANDARD,), medium=WEEKS[:1], large=WEEKS[:4], super=WEEKS)
SIZES = dict(sites=113, standard=17_061, medium=509_780, large=2_042_312, super=4_076_144)
WEEKLY = "https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/"
SITE_URL = (
    "https://raw.githubusercontent.com/astropy/astropy-data/"
    "268364ef8954367a4d3defadd6bf5fc8b1445542/coordinates/sites.json"
)


def url(name):
    if name == SITE:
        return SITE_URL
    require(name in WEEKS or name == STANDARD, "unexpected instrument file")
    return WEEKLY + ("spacecraft/" if name == STANDARD else "1s_spacecraft/") + name


def checksum(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def verify(source, tier):
    require(tier in FILES and set(DATA) == {SITE, STANDARD, *WEEKS}, "tier or manifest")
    require(sum(DATA[k]["rows"] for k in FILES[tier]) == SIZES[tier], "row count")
    hashes = {}
    for name in FILES[tier]:
        f, entry = source / name, DATA[name]
        require(f.stat().st_size == entry["size"], f"size {name}")
        hashes[name] = checksum(f)
        require(hashes[name] == entry["sha256"], f"digest {name}")
    return hashes


def stage(tier, out, source=None):
    """Stage exactly the files for one tier. Local sources are left untouched."""
    out.mkdir(exist_ok=False)
    for name in FILES[tier]:
        dest = out / name
        if source is not None:
            dest.symlink_to((source / name).resolve(strict=True))
        else:
            subprocess.run(
                [
                    "curl",
                    "-fsSL",
                    "--proto",
                    "=https",
                    "--retry",
                    "4",
                    "--max-time",
                    "600",
                    "--max-filesize",
                    str(DATA[name]["size"]),
                    "-o",
                    str(dest),
                    url(name),
                ],
                check=True,
            )
    print(tier, verify(out, tier))


if __name__ == "__main__":
    stage(sys.argv[1], *map(Path, sys.argv[2:]))
