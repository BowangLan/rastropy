"""Preserve start, failure or completion for each planned measurement. Never retry."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.double_wd import protocol
from docs.benchmarks.eclipse_grid.study import canonical, digest


def visit(item, mode, wheel):
    args = [
        sys.executable,
        "-BPs",
        "-m",
        "docs.benchmarks.double_wd.worker",
        item["star"],
        str(item["through"]),
        item["arm"],
        mode,
        str(wheel),
    ]
    result = subprocess.run(args, capture_output=True, cwd=wheel.parent)
    if result.returncode or result.stderr:
        sys.stderr.buffer.write(result.stderr)
        raise RuntimeError(
            f"worker returned {result.returncode}, {len(result.stderr)} stderr bytes"
        )
    record = json.loads(result.stdout)
    require(canonical(record) + b"\n" == result.stdout, "single unambiguous record")
    return record


def run(dest, shard, mode, wheel):
    require(protocol.isolated() and __debug__, "parent isolation")
    require(mode in ("full", "practice"), "record kind")
    plan = protocol.plan(shard)
    host = protocol.machine()
    sources = protocol.sources()
    with dest.open("xb") as f:

        def append(kind, **fields):
            raw = canonical(dict(kind=kind, at_ns=time.time_ns(), **fields))
            f.write(raw + b"\n")
            f.flush()
            os.fsync(f.fileno())
            print(kind, fields.get("index", ""), digest(raw), flush=True)

        append(
            "begin",
            mode=mode,
            shard=shard,
            host=host,
            plan=plan,
            sources=sources,
            run=os.environ.get("GITHUB_RUN_ID"),
            attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        )
        for i, item in enumerate(plan):
            append("start", index=i, item=item)
            try:
                record = visit(item, mode, wheel)
                require(host == record["host"] and sources == protocol.sources(), "host and files")
            except BaseException as exc:
                append("error", index=i, error=type(exc).__name__, message=str(exc))
                raise
            append("finish", index=i, result=record)
        append("end", visits=len(plan))


if __name__ == "__main__":
    _, dest, shard, mode, wheel = sys.argv
    run(Path(dest), int(shard), mode, Path(wheel).resolve())
