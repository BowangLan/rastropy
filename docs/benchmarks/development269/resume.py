"""Continue an interrupted M17 series, preserving and rechecking all completed workers."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from benchmarks import m17_series as m


def resume(directory, out, stop):
    m.prepare(directory, False)
    env = m.environment()
    data = dict(environment=env, observations={}, samples=[])
    journal = out / "events.jsonl"
    prior = [json.loads(line) for line in journal.read_bytes().splitlines()]
    plan = list(m.protocol())
    m.require(not (out / "measurements.json").exists(), "already complete")
    m.require(0 < len(prior) <= stop <= len(plan), "stop index")
    names = [f"{tier}-{index}-{arm}.json" for tier, index, arm in plan]
    files = {p.name for p in out.glob("*.json")}
    m.require(files == set(names[: len(prior)]), "journal differs from worker files")
    for k, p in enumerate(prior):
        row = json.loads((out / names[k]).read_bytes())
        m.admit(data, row, *plan[k])
        m.require(data["samples"][-1] == p, "changed earlier worker")
    print("verified", len(prior), "workers", flush=True)
    with journal.open("a") as events:
        for k in range(len(prior), stop):
            tier, index, arm = plan[k]
            path = out / names[k]
            print("start", path.name, flush=True)
            command = [
                sys.executable,
                "-B",
                "-m",
                "benchmarks.m17",
                str(directory),
                "--tier",
                tier,
                "--arm",
                arm,
                "--output",
                str(path),
            ]
            subprocess.run(command, timeout=600, check=True, cwd=m.ROOT)
            row = json.loads(path.read_bytes())
            m.admit(data, row, tier, index, arm)
            events.write(json.dumps(data["samples"][-1], allow_nan=False) + "\n")
            events.flush()
            print("accepted", path.name, round(row["elapsed_ns"] / 1e9, 4), "s", flush=True)
    m.require(m.environment() == env, "machine or checkout changed")
    m.prepare(directory, False)
    if stop == len(plan):
        with (out / "measurements.json").open("x") as stream:
            json.dump(data, stream, indent=2, allow_nan=False)
            stream.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--stop", type=int, default=72)
    args = parser.parse_args()
    resume(args.inputs.resolve(), args.out.resolve(), args.stop)
