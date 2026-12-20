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
from docs.benchmarks.development379.outcome import arguments, outcome
from docs.benchmarks.development379.run import reference
from docs.benchmarks.development379.tasks import BIG, CASES, TASKS, prepare
from examples import quantity_scalars


def tamper(tier, ref, *, corrupt):
    args = prepare(Path("."), tier)
    before = arguments(tier, args)
    with warnings.catch_warnings(record=True) as notes, redirect_stdout(StringIO()) as stream:
        warnings.simplefilter("always")
        result = getattr(quantity_scalars, CASES[tier].function)(*args)
        text = stream.getvalue()
        if corrupt == "data":
            q = result if tier in BIG else result[-1]
            q.view(np.ndarray).reshape(-1).view(np.uint8)[-1] ^= 1
        elif corrupt == "owner":
            q = result if tier in BIG else result[-1]
            q.base.flags.writeable = False
        elif corrupt == "alias":
            result[-1] = result[0]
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
        for corrupt in ("data", "owner") if tier in BIG else ("data", "owner", "alias"):
            tamper(tier, ref, corrupt=corrupt)
            count += 1
        gc.collect()
    require(count == 36 and "rastropy" not in sys.modules, "coverage")
    print(count, "changed values, owners or aliases rejected")
