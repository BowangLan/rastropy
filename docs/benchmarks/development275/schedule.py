"""Shared pairing, host information and benchmark checks."""

import hashlib
import os
import platform
import random
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SEED = 2752026
THREADS = ("OPENBLAS", "MKL", "OMP", "NUMEXPR", "RAYON")
ENV = {f"{key}_NUM_THREADS": "1" for key in THREADS}
ENV.update(PYTHONHASHSEED="0", MPLBACKEND="Agg", TZ="UTC", SOURCE_DATE_EPOCH="1483228800")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def orders(arms, blocks, extra_pair=False):
    rng = random.Random(SEED)
    result = []
    arms = list(arms)
    for _ in range(blocks):
        rng.shuffle(arms)
        rows = [[arms[(start + offset) % 4] for offset in (0, 1, 3, 2)] for start in range(4)]
        rng.shuffle(rows)
        result.extend(rows)
    if extra_pair:
        rng.shuffle(arms)
        result.extend([arms, arms[::-1]])
    return result


def host():
    cpus = sorted(os.sched_getaffinity(0))
    require(len(cpus) == 1, "run pinned to a single logical CPU")
    require(ENV.items() <= os.environ.items(), "set the documented runtime environment")
    cpu = next(
        line.split(":", 1)[1].strip()
        for line in Path("/proc/cpuinfo").read_text().splitlines()
        if line.startswith("model name")
    )
    return dict(
        cpus=cpus,
        model=cpu,
        platform=platform.platform(),
        python=platform.python_version(),
        revision=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, cwd=ROOT).strip(),
        environment=ENV,
        schedule=sha(HERE / "schedule.py"),
    )
