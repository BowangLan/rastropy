"""Run the four inputs once against stock and a locally built release extension."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from run import BLOCKS, HERE, ROOT, batches, canonical, digest, events, require


def compare(tier, logs):
    out = {}
    for arm, lines in logs.items():
        header, data = map(json.loads, lines.splitlines())
        candidate = arm == "current"
        require(bool(header.pop("binary")) == candidate, "import isolation")
        require(set(data) == set(batches(tier)), "cases")
        evidence = {}
        for key, n in batches(tier).items():
            evidence[key] = data[key]["evidence"]
            rows = data[key]["samples"]
            require(len(rows) == n, "count")
            for row in rows:
                require(row["output"] == digest(canonical(evidence[key])), "per-call output")
                trace = {k: v for k, v in row["calls"].items() if k.startswith("astroscrappy.")}
                require(trace == (events(key) if candidate else {}), "native calls")
        out[arm] = dict(**header, observed=evidence)
    require(out["stock"] == out["current"], "independent replay")
    return out["stock"]


def replay(guide, frame):
    for tier in BLOCKS:
        logs = {}
        for arm in ("stock", "current"):
            path = guide if tier == "guide" else frame
            env = dict(
                os.environ,
                PYTHONPATH=str(ROOT)
                if arm == "stock"
                else os.pathsep.join(map(str, (ROOT / "src", ROOT))),
            )
            logs[arm] = subprocess.check_output(
                [sys.executable, "-B", str(HERE / "run.py"), ".", tier, str(path), arm],
                input=b"trace\n",
                env=env,
            )
        yield tier, compare(tier, logs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("guide", type=Path)
    parser.add_argument("frame", type=Path)
    args = parser.parse_args()
    print(json.dumps(dict(replay(args.guide, args.frame)), sort_keys=True, indent=2))
