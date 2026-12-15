"""Run randomized fresh processes and admit a timing only after exact comparisons."""

import argparse
import hashlib
import itertools
import json
import os
import platform
import random
import subprocess
import sys
from pathlib import Path

from .m17 import ARMS, MANIFEST, SEED, STUDY, TIERS, digest, prepare, require

ROOT = Path(__file__).resolve().parents[1]
ROUNDS = 7
THREADS = ("OMP", "MKL", "OPENBLAS", "RAYON", "NUMEXPR")


def protocol():
    rng = random.Random(SEED)
    for tier in TIERS:
        orders = list(itertools.permutations(ARMS))
        rng.shuffle(orders)
        for i, order in enumerate([ARMS, *orders, rng.choice(orders)]):
            for arm in order:
                yield tier, i, arm


def signature(data):
    return digest(json.dumps(data, sort_keys=True, allow_nan=False).encode())


def file_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def revision():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    require(not git("status", "--porcelain"), "run from a clean checkout")
    return git("rev-parse", "HEAD")


def environment():
    keys = {
        **{f"{name}_NUM_THREADS": "1" for name in THREADS},
        "TZ": "UTC",
        "SOURCE_DATE_EPOCH": "1483228800",
        "MPLBACKEND": "Agg",
        "PYTHONHASHSEED": "0",
    }
    require(all(os.getenv(k) == v for k, v in keys.items()), "use run.sh to set environment")
    affinity = sorted(os.sched_getaffinity(0))
    require(len(affinity) == 1, "use one logical CPU")
    return dict(
        commit=revision(),
        platform=platform.platform(),
        affinity=affinity,
        settings=keys,
        manifest_sha256=MANIFEST,
        consumer_lock=file_hash(STUDY / "consumer/uv.lock"),
        worker_sha256=file_hash(ROOT / "benchmarks/m17.py"),
        series_sha256=file_hash(Path(__file__)),
        seed=SEED,
        rounds=ROUNDS,
    )


def admit(data, row, tier, index, arm):
    require(row["tier"] == tier and row["arm"] == arm, "unexpected worker")
    identity = {k: row[k] for k in ("native_sha256", "versions", "python")}
    require(data.setdefault("build", identity) == identity, "build changed")
    evidence = row["evidence"]
    expected = data["observations"].setdefault(tier, evidence)
    require(
        expected == evidence,
        f"{tier} observation differs in "
        + str([k for k in expected if expected[k] != evidence.get(k)]),
    )
    point = {k: row[k] for k in ("arm", "tier", "route", "elapsed_ns", "stages_ns", "peak_kib")}
    point.update(round=index, evidence_sha256=signature(evidence), record_sha256=signature(row))
    data["samples"].append(point)


def run(directory, out):
    prepare(directory, False)
    env = environment()
    out.mkdir(parents=True, exist_ok=False)
    data = dict(environment=env, observations={}, samples=[])
    with (out / "events.jsonl").open("x") as events:
        for tier, index, arm in protocol():
            path = out / f"{tier}-{index}-{arm}.json"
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
            print("start", path.name, flush=True)
            subprocess.run(command, timeout=600, check=True, cwd=ROOT)
            row = json.loads(path.read_bytes())
            admit(data, row, tier, index, arm)
            events.write(json.dumps(data["samples"][-1], allow_nan=False) + "\n")
            events.flush()
            print("accepted", path.name, round(row["elapsed_ns"] / 1e9, 4), "s", flush=True)
    require(environment() == env, "machine or checkout changed")
    prepare(directory, False)
    with (out / "measurements.json").open("x") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.inputs.resolve(), args.out.resolve())


if __name__ == "__main__":
    main()
