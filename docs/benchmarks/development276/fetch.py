"""Fetch and authenticate the study inputs, reusing verified local files."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile

HERE = Path(__file__).resolve().parent
WEEK = (
    "https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/"
    "lat_photon_weekly_w448_p305_v001.fits",
    "d3454db4acd144c19da2a9c538e20f6b30bcd7f0766b62ad3fd3cf0fd93427b0",
)


def check(file, expected):
    with file.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != expected:
            raise ValueError(f"unexpected bytes in {file}")


def fetch(file, url, expected):
    if file.exists():
        check(file, expected)
        return
    file.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=file.parent) as f:
        subprocess.run(
            [
                "curl",
                "--proto",
                "=https",
                "--retry",
                "2",
                "--silent",
                "--show-error",
                "--fail",
                "--location",
                "--output",
                f.name,
                url,
            ],
            check=True,
        )
        check(Path(f.name), expected)
        file.hardlink_to(f.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--only", choices=["crab", "fermi"])
    args = parser.parse_args()
    if args.only != "crab":
        fetch(args.directory / "fermi-w448.fits", *WEEK)
    if args.only != "fermi":
        files = json.loads((HERE / "inputs.json").read_bytes())
        for name, entry in files.items():
            fetch(args.directory / name, *entry)
