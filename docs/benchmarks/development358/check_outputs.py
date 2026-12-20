"""Match uninstrumented SDSS examples to independent earlier output records."""

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.development309.run import CATALOG
from rastropy._benchmark_report import fingerprint

HERE = Path(__file__).resolve().parent
SIZES = dict(medium=887, large=3538, super=75519)


def reference(tier):
    if tier == "maps":
        return json.loads((HERE.parent / "development357/medium.json").read_bytes())["rounds"][0][
            0
        ]["checks"]["files"]
    data = json.loads((HERE.parent / "development309/local.json").read_bytes())
    return data[tier]["gate"]["survey"]["table"]


def verify(path):
    require(sha(path) == CATALOG, "catalog")
    for tier in ("maps", *SIZES):
        data = json.loads((HERE / f"{tier}.json").read_bytes())["measurements"]
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            args = ["maps"] if tier == "maps" else ["sample.ecsv", "--tier", tier]
            process = subprocess.run(
                [sys.executable, "-B", ROOT / "examples" / data["script"], path, *args],
                cwd=work,
                capture_output=True,
                check=True,
            )
            require(not process.stdout and not process.stderr, "streams")
            entries, combined = [], hashlib.sha256()
            for target in sorted(work.rglob("*")):
                name = target.relative_to(work).as_posix()
                if target.is_dir():
                    entries.append([name])
                else:
                    entries.append([name, target.stat().st_size, sha(target)])
                    combined.update(target.read_bytes())
            require(combined.hexdigest() == reference(tier), "earlier reference")
            require(fingerprint(entries) == data["observed"]["tree"], "hosted output")
            print(tier, "stock file contents and directory fingerprint matched")
    require(sha(path) == CATALOG, "input changed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
