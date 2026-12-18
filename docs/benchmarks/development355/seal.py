"""Attach the measured source revision, CPU feature and exact build inputs."""

import json
import os
import sys
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, host, require, sha

FILES = (
    "rust/src/bls/short.rs",
    "rust/src/bls.rs",
    "src/rastropy/_bls_scope.py",
    "Cargo.toml",
    "build.rs",
    "pyproject.toml",
    "docs/benchmarks/development355/measure.sh",
    "docs/benchmarks/development355/seal.py",
    "docs/benchmarks/development355/METHOD.md",
    ".github/workflows/transit-sparse.yml",
)


def main(out, task, prior):
    path = out / "records" / f"{task}.json"
    record = json.loads(path.read_bytes())
    require(record["complete"] and record["host"] == host(), "host or run changed")
    require("avx2" in Path("/proc/cpuinfo").read_text().split(), "missing AVX2")
    for arm in ("previous", "current"):
        (binary,) = (out / arm / "rastropy").glob("_native*.so")
        require(sha(binary) == record["native"][arm], "changed binary")
    record.update(
        prior=prior,
        task=task,
        avx2=True,
        job=os.environ.get("GITHUB_RUN_ID"),
        build_inputs={file: sha(ROOT / file) for file in FILES},
    )
    path.write_text(json.dumps(record, sort_keys=True, allow_nan=False) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]), *sys.argv[2:])
