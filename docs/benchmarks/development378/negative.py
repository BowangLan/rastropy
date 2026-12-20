"""Each real observation must reject a deliberately different result."""

import gc
import os
import sys
import warnings
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import numpy as np
from astropy.utils import data

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development378.inputs import prepare
from docs.benchmarks.development378.outcome import arguments, outcome
from docs.benchmarks.development378.run import reference
from docs.benchmarks.development378.tasks import CASES, TASKS
from examples import common_calls


def tamper(tier, ref, *, remove_warning=False):
    args = prepare(Path("."), tier)
    before = arguments(tier, args)
    with warnings.catch_warnings(record=True) as notes, redirect_stdout(StringIO()) as stream:
        warnings.simplefilter("always")
        result = getattr(common_calls, CASES[tier].function)(*args)
        text = stream.getvalue()
        if remove_warning:
            notes.pop()
        elif tier == "open":
            result[-1] = result[-2]
        elif tier == "read":
            result["RA"].info.description = "incorrect metadata"
        elif tier == "getdata":
            result[-1][-1, -1] ^= 1
        elif tier == "table":
            result["PSFMAG"][1, -1] = -123.0
        elif tier == "header":
            result[-1]["ADDED"] = True
        elif tier == "sky":
            result.data.lat.view(np.ndarray)[1] = -88.0
        elif tier == "getval":
            result[-1] = "NRS1"
        elif tier == "wcs":
            result[-1].wcs.crpix[0] += 1
        elif tier == "info":
            text = text[:-1]
        elif tier == "scalar":
            result[2] = result[1]
        elif tier == "unit":
            result[-1] = ("ValueError", "wrong message")
        elif tier == "collect":
            result.view(np.ndarray)[-1] = -1
        else:
            raise ValueError(tier)
        try:
            altered = outcome(tier, args, before, result, text, notes)
        except ValueError:
            return
        require(altered != ref, "accepted corrupt " + tier)


if __name__ == "__main__":
    data.conf.allow_internet = False
    folder = Path(sys.argv[1]).resolve()
    os.chdir(folder / "inputs")
    count = 0
    for tier in TASKS:
        ref = reference(folder, tier)
        tamper(tier, ref)
        count += 1
        if ref["warnings"]:
            tamper(tier, ref, remove_warning=True)
            count += 1
        gc.collect()
    require(count == 14 and "rastropy" not in sys.modules, "coverage")
    print(count, "changed outputs and missing warnings rejected")
