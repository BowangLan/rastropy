"""Fresh local agreement checks with the measured CLI, without timing claims."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from run import BLOCKS, CASES, HERE, ROOT, canonical, digest, expected, require

from docs.benchmarks.development275.schedule import ENV


def replay(tier, folder, source):
    truth = None
    profile = None
    worker = {}
    for arm in ("stock", "stream", "current"):
        command = [sys.executable, "-B", str(HERE / "run.py"), str(folder), tier, str(source), arm]
        proc = subprocess.run(
            command,
            check=True,
            env=dict(os.environ, **ENV, PYTHONPATH=str(ROOT)),
            capture_output=False,
            stdout=subprocess.PIPE,
            input=b"trace\nstop\n",
        )
        info, results = map(json.loads, proc.stdout.splitlines())
        binary = info.pop("binary")
        info.pop("pid")
        require(bool(binary) == (arm == "current"), "reference isolation")
        if profile is None:
            profile = info
        require(profile == info, "inputs changed")
        require(set(results) == set(CASES), "cases")
        for case, sample in results.items():
            require(sample["output"] == digest(canonical(sample["evidence"])), "fingerprint")
            require(sample["calls"] == expected(arm, tier, case), "dispatch")
        witness = {k: v["evidence"] for k, v in results.items()}
        if truth is None:
            truth = witness
        require(witness == truth, "outcomes")
        worker[arm] = dict(binary=binary, result=digest(canonical(witness)))
        print(tier, arm, "verified", file=sys.stderr, flush=True)
    return dict(profile=profile, gate=truth, workers=worker)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as scratch:
        data = {tier: replay(tier, Path(scratch), Path(sys.argv[1]).resolve()) for tier in BLOCKS}
    print(json.dumps(data, sort_keys=True, indent=2))
