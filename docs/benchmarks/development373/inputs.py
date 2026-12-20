"""Fetch a reproducible set of ordinary and scaled FITS images, with per-file checks."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development309.run import canonical, digest

HERE = Path(__file__).resolve().parent
DATA = "268364ef8954367a4d3defadd6bf5fc8b1445542"
INDEX = "949697dac66fcaf595176576d8475827ad44d8da4cb7a0f63b002f66d9f89b09"
ORIGINAL = f"https://raw.githubusercontent.com/astropy/astropy-data/{DATA}/tutorials/FITS-images/"
MAST = "https://mast.stsci.edu/api/v0.1/Download/file?uri=mast:"
TESS = "https://stpubdata.s3.amazonaws.com/tess/public/ffi/s0001/2018/206/4-3/"
COUNTS = {"horse": 1, "hst": 2, "jwst": 15, "tess": 10, "m13": 5}
WFC = "jd0q14ctq_flc.fits"


def files():
    index = HERE / "files.json"
    require(sha(index) == INDEX, "manifest")
    items = json.loads(index.read_bytes())
    require(list(items) == sorted(items) and len(items) == 33, "image list")
    require(sum(v["bytes"] for v in items.values()) == 591379200, "archive size")
    for name, spec in items.items():
        require(
            re.fullmatch(r"[\w-]+\.fits", name) and re.fullmatch("[0-9a-f]{64}", spec["sha256"]),
            "file",
        )
        require(
            type(spec["bytes"]) is int and spec["bytes"] > 0 and spec["bytes"] % 2880 == 0, "length"
        )
    for group, count in COUNTS.items():
        require(sum(s["group"] == group for s in items.values()) == count, "image group")
    return items


def names(group):
    require(group in COUNTS or group in ("all", "chips"), "input group")
    if group == "chips":
        require(files()[WFC]["group"] == "hst", "HST WFC file")
        return (WFC,)
    return tuple(k for k, v in files().items() if group == "all" or v["group"] == group)


def url(name, group):
    if group in ("m13", "horse"):
        return ORIGINAL + name
    if group == "tess":
        return TESS + name
    require(group in ("jwst", "hst"), "mission")
    return MAST + group.upper() + "/product/" + name


def checked(path, spec):
    require(path.stat().st_size == spec["bytes"], path.name)
    with path.open("rb") as f:
        require(hashlib.file_digest(f, "sha256").hexdigest() == spec["sha256"], path.name)


def download(directory, group):
    directory.mkdir(exist_ok=True, parents=True)
    items = files()
    for name in names(group):
        dest = directory / name
        spec = items[name]
        if dest.exists():
            checked(dest, spec)
            continue
        with TemporaryDirectory(dir=directory) as tmp:
            path = Path(tmp) / name
            subprocess.run(
                [
                    "curl",
                    "-fsSL",
                    "--connect-timeout",
                    "20",
                    "--max-time",
                    "260",
                    "--max-filesize",
                    str(spec["bytes"]),
                    "--retry",
                    "3",
                    "--proto",
                    "=https",
                    "-o",
                    str(path),
                    url(name, spec["group"]),
                ],
                check=True,
            )
            checked(path, spec)
            dest.hardlink_to(path)


def identity(directory, *, full=False):
    prefixes = {}
    items = files()
    for name, spec in items.items():
        path = directory / name
        if full:
            checked(path, spec)
        require(path.stat().st_size == spec["bytes"], name)
        with path.open("rb") as f:
            prefixes[name] = digest(f.read(32 * 2880))
    return dict(
        count=len(items),
        bytes=sum(v["bytes"] for v in items.values()),
        manifest=INDEX,
        prefixes=digest(canonical(prefixes)),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--group", choices=[*COUNTS, "all"], default="all")
    args = parser.parse_args()
    download(args.directory, args.group)
    print(len(names(args.group)), "verified images in", args.directory)
