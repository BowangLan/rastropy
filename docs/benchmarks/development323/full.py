"""Differential replay of the complete ZTF target list without reporting timings."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from measure import INPUT, ROOT, TEXT, prepare, require, sha, validate
from worker import HERE


def check(path):
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        lines = work / "targets.txt"
        prepare(path, "full", lines)
        (binary,) = (ROOT / "src/rastropy").glob("_native*.so")
        stock = None
        checks = {}
        for arm in ("stock", "current", "numeric"):
            dest = work / f"{arm}.txt"
            command = [
                sys.executable,
                "-sB",
                str(HERE / "worker.py"),
                str(lines),
                "full",
                arm,
                str(dest),
                "warm",
            ]
            row = json.loads(subprocess.check_output(command, cwd=work))
            if stock is None:
                stock = row
            validate(row, stock, arm, sha(binary), True)
            require(
                sha(lines) == TEXT["full"]
                and dest.read_bytes() == (work / "stock.txt").read_bytes(),
                "files",
            )
            checks[arm] = dict(calls=row["calls"], observed=row["observed"])
    return dict(input=INPUT, text=TEXT["full"], versions=stock["versions"], checks=checks)


if __name__ == "__main__":
    print(json.dumps(check(Path(sys.argv[1])), indent=2))
