"""Recheck current outputs against the archived runs without timing them."""

import json
import tempfile
from pathlib import Path

import numpy as np
from construction import BUILDS, dates
from construction import visit as build
from run import DATA, observe, setup, visit
from study import CASES, HERE, SEED, TASKS, inputs

from docs.benchmarks.development275.schedule import require


def check(task, observation):
    reference = json.loads((HERE / (task + ".json")).read_bytes())["reference"]
    require(reference == observation, "local replay " + task)
    print(task, "matched", flush=True)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        for task in TASKS:
            if task == "super":
                # Low-memory local oracle for the random indices only.
                _, n, k = CASES[task]
                check(task, observe(np.random.default_rng(SEED).choice(n, k, replace=False)))
            else:
                paths = [DATA / n for n in inputs(task)]
                prepared = setup(task, paths)
                for arm in ("current", "stock"):
                    obs, _ = visit(task, paths, prepared, arm, True, Path(tmp) / "events.ecsv")
                    check(task, obs)
    for task in BUILDS:
        prepared = dates(task)
        ref = prepared[0].argsort()
        for arm in ("current", "stock"):
            obs, _ = build(task, prepared, ref, arm, True)
            check(task, obs)


if __name__ == "__main__":
    main()
