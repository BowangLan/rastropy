"""Run the exact snippets from both chart columns with fresh arguments."""

import gc
import io
import os
import sys
import warnings
from contextlib import redirect_stdout
from pathlib import Path

from astropy.utils import data

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development378.bindings import bindings, restored
from docs.benchmarks.development378.inputs import identity, prepare
from docs.benchmarks.development378.outcome import arguments, outcome
from docs.benchmarks.development378.run import reference
from docs.benchmarks.development378.snippets import ARGUMENTS, examples
from docs.benchmarks.development378.study import MODES, route
from docs.benchmarks.development378.tasks import CASES, TASKS


def verify(tier, ref):
    original = bindings()
    folder = Path(".")
    files = identity(folder, CASES[tier].group)
    text = examples(tier)
    for arm in MODES:
        args = prepare(folder, tier)
        before = arguments(tier, args)
        ns = dict(zip(ARGUMENTS[tier].split(", "), args, strict=True))
        exec(text["setup"], ns)
        with (
            rt.capture_dispatch() as trace,
            redirect_stdout(io.StringIO()) as stream,
            warnings.catch_warnings(record=True) as notes,
        ):
            warnings.simplefilter("always")
            # Execute locally generated Python, never the survey notebooks.
            exec(text[arm], ns)
            result = ns.get("original" if arm == "stock" else "fast")
            summary = outcome(tier, args, before, result, stream.getvalue(), notes)
            require(ref == summary, (tier, arm, "observation"))
        require({"|".join(k): n for k, n in trace.items()} == route(arm, tier), "calls")
        restored(original)
        del ns, result, args
        gc.collect()
    require(identity(folder, CASES[tier].group) == files, "input drift")
    print(tier, "matched both columns", flush=True)


if __name__ == "__main__":
    data.conf.allow_internet = False
    folder = Path(sys.argv[1]).resolve()
    os.chdir(folder / "inputs")
    for tier in sys.argv[2:] or TASKS:
        verify(tier, reference(folder, tier))
