"""Reproduce the archived guide and Palomar output digests on this host."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from run import BLOCKS, HERE, ROOT, batches, canonical, digest, events, require, route


def replay(tier, path):
    cases = batches(tier)
    truth = None
    for arm in ("stock", "current"):
        paths = [ROOT] if arm == "stock" else [ROOT / "src", ROOT]
        lines = subprocess.check_output(
            [sys.executable, "-B", str(HERE / "run.py"), ".", tier, str(path), arm],
            input=b"trace\n",
            env=dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, paths))),
        )
        header, data = map(json.loads, lines.splitlines())
        require(bool(header.pop("binary")) == (arm == "current"), "stock isolation")
        require(list(data) == list(cases), "cases")
        result = dict(**header, observed={k: v["evidence"] for k, v in data.items()})
        if truth is None:
            truth = result
        require(result == truth, "observations")
        for case, n in cases.items():
            samples = data[case]["samples"]
            token = digest(canonical(data[case]["evidence"]))
            require(len(samples) == n, "count")
            for row in samples:
                require(row["output"] == token, "product")
                require(row["route"] == route(case, arm), "route")
                trace = {k: v for k, v in row["calls"].items() if k.startswith("astroscrappy.")}
                require(trace == events(case, arm), "dispatch")
        print(tier, arm, "verified", file=sys.stderr, flush=True)
    return truth


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("guide", type=Path)
    parser.add_argument("frame", type=Path)
    args = parser.parse_args()
    records = {k: replay(k, args.guide if k == "guide" else args.frame) for k in BLOCKS}
    print(json.dumps(records, sort_keys=True, indent=2))
