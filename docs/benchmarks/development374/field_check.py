"""Exercise the images, headers, flag counts and two FITS exports before the recorded run."""

import sys
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory

from astropy.utils import data

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development373.inputs import identity, names
from docs.benchmarks.development374 import run
from docs.benchmarks.development374.study import MODES, TASKS, accelerated, route, truth
from docs.benchmarks.development374.tasks import TASKS as SPEC


def check(folder):
    data.conf.allow_internet = False
    original = run.bindings()
    before = identity(folder)
    require(before == truth("horse")["inputs"], "inputs")
    with TemporaryDirectory() as out, chdir(folder):
        target = Path(out) / "export.fits"
        for task in TASKS:
            source = names(SPEC[task].group)
            ref = truth(task)
            for arm in MODES:
                api = rt if accelerated(arm) else None
                sample = run.collect(source, ref, arm, api, True, task, target)
                require(sample["calls"] == route(arm, task), f"dispatch {arm}: {sample['calls']}")
                require(run.bindings() == original and not target.exists(), "state")
            print(task, "matched", len(source), "files in all five modes", flush=True)
    require(identity(folder) == before, "input drift")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
