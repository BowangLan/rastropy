"""Run only predeclared complete rounds. A stopped run remains a partial journal."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.gaussian_pruning import challenge
from docs.benchmarks.long_curve import worker

HERE = Path(__file__).resolve().parent
ORDERS = (
    (100_000, "ADS"),
    (100_000, "SDA"),
    (1_000_000, "DSA"),
    (100_000, "SAD"),
    (100_000, "DAS"),
    (1_000_000, "ADS"),
    (100_000, "DSA"),
    (100_000, "ASD"),
    (1_000_000, "SAD"),
)
REHEARSAL = ((2000, "ADS"),)
FILES = (
    "docs/benchmarks/development275/schedule.py",
    *(
        f"docs/benchmarks/gaussian_pruning/{f}"
        for f in ("million.py", "challenge.py", "pilot.json", "million.json")
    ),
    *(
        f"docs/benchmarks/long_curve/{f}"
        for f in ("METHOD.md", "run.py", "worker.py", "measure.sh")
    ),
)


def canonical(d):
    return (json.dumps(d, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()


def manifest():
    return {name: sha(ROOT / name) for name in FILES}


def check(visit, n, arm, host, expected):
    require(visit["host"] == host and visit["arm"] == arm, "host and position")
    require(visit["observation"] == expected and expected["observations"] == n, "observation")
    require(visit["start"] < visit["end"] and visit["kib"] > 0 and visit["pid"] > 0, "metadata")
    require(set(visit["fit"]) == set(visit["full"]) == {"cpu", "wall"}, "clocks")
    for clock in ("cpu", "wall"):
        a, b = visit["fit"][clock], visit["full"][clock]
        require(type(a) is int and type(b) is int and 0 < a < b, "clock order")
    pkg = visit["package"]
    if arm == "A":
        require(pkg is None and visit["dispatch"] == [], "reference route")
    else:
        require(visit["dispatch"] == [["stats.bayesian_blocks", "rust", "measures", 1]], "dispatch")
        require(pkg["wheel"] == worker.WHEEL and pkg["native"] == worker.NATIVE, "release digests")
        require(pkg["installed"] == 175 and pkg["build"]["profile"] == "release", "installation")
        require(
            pkg["build"]["fast_math"] is False and not pkg["build"]["debug_assertions"],
            "arithmetic",
        )


def execute(arm, n, wheel):
    cmd = [
        sys.executable,
        "-BPs",
        "-m",
        "docs.benchmarks.long_curve.worker",
        arm,
        str(n),
        str(wheel),
    ]
    raw = subprocess.check_output(cmd, cwd=wheel.parent)
    result = json.loads(raw)
    require(canonical(result) == raw, "unexpected standard output")
    return result


def run(wheel, output, practice):
    require("rastropy" not in sys.modules and __debug__, "driver isolation")
    require(sha(wheel) == worker.WHEEL and wheel.name == worker.BINARY, "wheel")
    host = worker.environment()
    sources = manifest()
    orders = REHEARSAL if practice else ORDERS
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if not practice:
        subprocess.run(["git", "diff", "--exit-code", "HEAD", "--", *FILES], cwd=ROOT, check=True)
        subprocess.run(
            ["git", "ls-files", "--error-unmatch", "--", *FILES],
            cwd=ROOT,
            check=True,
            stdout=subprocess.DEVNULL,
        )
    journal = hashlib.sha256()
    pids = set()
    with output.open("xb") as f:

        def write(value):
            line = canonical(value)
            f.write(line)
            f.flush()
            os.fsync(f.fileno())
            journal.update(line)
            print(journal.hexdigest(), flush=True)

        write(
            dict(
                started=worker.stamp(),
                host=host,
                plan=orders,
                practice=practice,
                revision=revision,
                source=sources,
            )
        )
        for i, (n, arms) in enumerate(orders):
            expected = None if practice else challenge.record(n)["result"]
            for pos, arm in enumerate(arms):
                require(
                    manifest() == sources and worker.environment() == host, "changes before visit"
                )
                print(worker.stamp(), i, n, pos, arm, "running", flush=True)
                result = execute(arm, n, wheel)
                write(dict(index=i, position=pos, n=n, visit=result))
                if expected is None:
                    expected = result["observation"]
                check(result, n, arm, host, expected)
                require(result["pid"] not in pids, "reused PID")
                pids.add(result["pid"])
                require(
                    manifest() == sources and worker.environment() == host, "changes after visit"
                )
                require(
                    sha(wheel) == worker.WHEEL and "rastropy" not in sys.modules,
                    "driver provenance",
                )
                print(worker.stamp(), i, n, pos, arm, "checked", flush=True)
        write(dict(completed=worker.stamp(), visits=len(pids), prefix=journal.hexdigest()))
    print("complete", sha(output), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--practice", action="store_true")
    options = parser.parse_args()
    run(options.wheel.resolve(), options.output.resolve(), options.practice)
