"""Collect only the unsaved suffix of a validated, interrupted trial. Diagnostic only."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from benchmarks import photon_confirmation as trial  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    trial.require(trial.sha(args.prefix) == args.sha256, "prefix digest")
    payload = args.prefix.read_bytes()
    trial.require(payload.endswith(b"\n"), "partial final line")
    records = list(map(json.loads, payload.splitlines()))
    trial.validate(records, complete=False)
    schedule = list(trial.plan())
    trial.require(2 <= len(records) < len(schedule), "interrupted after gates")
    cpu = records[0]["runtime"][-1]
    trial.require(cpu in os.sched_getaffinity(0), "CPU")
    path = Path("benchmark-results/inputs") / trial.FERMI
    env = {**os.environ, **dict.fromkeys(trial.THREADS, "1"), "PYTHONHASHSEED": "0"}
    with args.output.open("xb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
        for job in schedule[len(records) :]:
            cmd = [
                "taskset",
                "-c",
                str(cpu),
                sys.executable,
                "-B",
                "-m",
                "benchmarks.photon_confirmation",
                "worker",
                "--file",
                str(path),
                "--job",
                json.dumps(job),
            ]
            row = json.loads(subprocess.check_output(cmd, env=env, timeout=3600))
            stream.write((json.dumps(row, sort_keys=True) + "\n").encode())
            stream.flush()
            os.fsync(stream.fileno())
            records.append(row)
            trial.validate(records, complete=False)
            print(len(records), *job, flush=True)
    trial.validate(records)


if __name__ == "__main__":
    main()
