"""Authenticate all nine source objects and compare independent field digests."""

import subprocess
import sys
from pathlib import Path

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.development363.stage import DATA, url
from docs.benchmarks.development364.storage import HERE, NAMES, freeze


def stage(out, local=None):
    out.mkdir(exist_ok=False)
    for name in NAMES:
        f = out / name
        if local is None:
            subprocess.run(
                [
                    "curl",
                    "--fail",
                    "--show-error",
                    "--silent",
                    "--location",
                    "--proto",
                    "=https",
                    "--retry",
                    "2",
                    "--connect-timeout",
                    "16",
                    "--max-time",
                    "360",
                    "--max-filesize",
                    str(DATA[name]["size"]),
                    "-o",
                    str(f),
                    url(name),
                ],
                check=True,
            )
        else:
            f.symlink_to((local / name).resolve(strict=True))
    result = freeze(out)
    require(canonical(result) + b"\n" == (HERE / "fields.json").read_bytes(), "raw columns")
    print("All inputs and", len(NAMES) * 31, "field digests matched", flush=True)


if __name__ == "__main__":
    stage(*map(Path, sys.argv[1:]))
