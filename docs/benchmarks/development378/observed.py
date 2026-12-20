"""Measure no time. Save the full outcome digests from an isolated Astropy process."""

import gc
import io
import os
import sys
import warnings
from contextlib import redirect_stdout
from pathlib import Path

from astropy.utils import data

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.development378.bindings import bindings, restored
from docs.benchmarks.development378.inputs import identity, prepare
from docs.benchmarks.development378.outcome import arguments, outcome
from docs.benchmarks.development378.tasks import CASES, TASKS
from examples import common_calls


def capture(tier):
    orig = bindings()
    spec = CASES[tier]
    folder = Path(".")
    identity(folder, spec.group)
    args = prepare(folder, tier)
    before = arguments(tier, args)
    with warnings.catch_warnings(record=True) as notes, redirect_stdout(io.StringIO()) as stream:
        warnings.simplefilter("always")
        result = getattr(common_calls, spec.function)(*args)
        text = stream.getvalue()
        info = outcome(tier, args, before, result, text, notes)
        require(text == stream.getvalue(), "stdout during validation")
    restored(orig)
    require("rastropy" not in sys.modules, "reference isolation")
    return info


if __name__ == "__main__":
    data.conf.allow_internet = False
    os.chdir(sys.argv[1])
    for tier in sys.argv[2:] or TASKS:
        print(canonical({tier: capture(tier)}).decode(), flush=True)
        gc.collect()
