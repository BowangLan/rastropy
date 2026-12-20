"""Exercise the two public info forms and the saved file before the recorded run."""

import json
import sys
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory

from astropy.utils import data

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.development372 import run
from docs.benchmarks.development372.inputs import HERE, names, observe
from docs.benchmarks.development372.study import GROUPS, MODES, TASKS, accelerated, route, truth


def check(folder):
    data.conf.allow_internet = False
    original = run.bindings()
    before = observe(folder)
    require(
        canonical(before) == canonical(json.loads((HERE / "reference.json").read_bytes())),
        "independent rows",
    )
    with TemporaryDirectory() as out, chdir(folder):
        target = Path(out) / "report.txt"
        for task in TASKS:
            source = names(GROUPS[task])
            ref = truth(task)
            for arm in MODES:
                api = rt if accelerated(arm) else None
                sample = run.collect(source, ref, arm, api, True, task, target)
                require(sample["calls"] == route(arm, task), f"dispatch {arm}: {sample['calls']}")
                require(run.bindings() == original and not target.exists(), "state")
            print(task, "matched", len(source), "files in all three modes", flush=True)
    require(observe(folder) == before, "input drift")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
