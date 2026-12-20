"""Fetch only the ten verified Hubble files needed to try the COS example."""

import argparse
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development370.inputs import MAST, files


def fetch_cos(directory):
    entries = {k: s for k, s in files().items() if s["group"] in {"list", "hst"}}
    require(len(entries) == 10 and sum(s["size"] for s in entries.values()) == 11759040, "inputs")
    directory.mkdir(parents=True, exist_ok=True)
    for name, spec in entries.items():
        path = directory / name
        if path.exists():
            require(path.is_file() and path.stat().st_size == spec["size"], f"check {path}")
            require(sha(path) == spec["sha256"], f"check {path}")
            continue
        with TemporaryDirectory(dir=directory) as temp:
            staged = Path(temp) / name
            subprocess.run(
                [
                    "curl",
                    "--proto",
                    "=https",
                    "-fsSL",
                    "--retry",
                    "2",
                    "--max-time",
                    "180",
                    "--max-filesize",
                    str(spec["size"]),
                    "-o",
                    str(staged),
                    MAST + "HST/product/" + name,
                ],
                check=True,
            )
            require(staged.stat().st_size == spec["size"] and sha(staged) == spec["sha256"], name)
            path.hardlink_to(staged)
    print("Verified 2 COS associations and 8 segment-A files in", directory)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    fetch_cos(parser.parse_args().directory)
