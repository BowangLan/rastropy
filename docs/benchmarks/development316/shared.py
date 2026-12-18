"""Repeat all solar sizes with a single interpreter and input allocation per job."""

import gc
import hashlib
import json
import os
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from importlib.metadata import version
from pathlib import Path

from run import (
    ARMS,
    ROOT,
    VERSIONS,
    bindings,
    counts,
    host,
    observe,
    orders,
    repeats,
    require,
    s,
    sha,
    solar,
    sources,
)

TASKS = ("fit", "basis", "values")
EXTRA = (
    "docs/benchmarks/development316/shared.py",
    "docs/benchmarks/development316/SHARED.md",
    ".github/workflows/continuum-shared.yml",
)


def run(folder, tier):
    import numpy as np

    x, y, _ = s._solar(folder / "solar", tier)
    for name, v in zip(("x", "y"), (x, y)):
        np.save(folder / f"{name}.npy", v)
    del x, y, v
    tasks, state = solar(folder)
    original = bindings()
    inputs = state()
    require("rastropy" not in sys.modules, "startup")
    sys.path.insert(0, str(folder / "site"))
    import rastropy as rt
    from rastropy import _polynomial

    path = Path(rt._native.__file__).resolve()
    require(
        (folder / "site") in path.parents and rt._native.build_info()["profile"] == "release",
        "build",
    )
    require(sha(Path(_polynomial.__file__)) == sha(ROOT / "src/rastropy/_polynomial.py"), "code")
    (wheel,) = (folder / "wheels").glob("*.whl")
    output = folder / "measurements.json"
    require(not output.exists() and original == bindings(), "clean start")
    data = dict(
        tier=tier,
        host=host(),
        source=sources(),
        extra={k: sha(ROOT / k) for k in EXTRA},
        atlas=s.ATLAS,
        versions={k: version(k) for k in VERSIONS},
        binary=sha(path),
        wheel=sha(wheel),
        pid=os.getpid(),
        inputs=inputs,
        reference={},
        rounds=[],
        complete=False,
    )

    def save():
        p = folder / "temp.json"
        p.write_text(json.dumps(data, sort_keys=True, allow_nan=False) + "\n")
        p.replace(output)

    for i, order in enumerate([list(ARMS), *orders(ARMS, 5)]):
        row = dict(index=i, order=order, samples={})
        data["rounds"].append(row)
        for arm in order:
            active = arm in ("previous", "current")
            group = row["samples"][arm] = {}
            for task in TASKS:
                require(original == bindings(), "prior bindings")
                fn = tasks[task]
                n = repeats(tier, task)
                gc.collect()
                with (
                    warnings.catch_warnings(record=True) as seen,
                    rt.capture_dispatch() if not i else nullcontext({}) as trace,
                ):
                    warnings.simplefilter("always")
                    cpu = time.process_time_ns()
                    start = time.perf_counter_ns()
                    with (
                        rt.accelerate_polynomial_fits(models=arm == "current")
                        if active
                        else nullcontext()
                    ) as scope:
                        for _ in range(n):
                            product = fn()
                    wall = time.perf_counter_ns() - start
                    cpu = time.process_time_ns() - cpu
                sample = group[task] = dict(
                    n=n,
                    wall=wall,
                    cpu=cpu,
                    peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    calls={"|".join(k): v for k, v in trace.items()},
                )
                require(original == bindings() and (not active or scope.restored), "restore")
                require(inputs == state(), "mutated input")
                obs = dict(
                    output=observe(task, product),
                    warnings=[[w.category.__name__, str(w.message)] for w in seen],
                )
                sample["digest"] = hashlib.sha256(
                    json.dumps(obs, sort_keys=True).encode()
                ).hexdigest()
                ref = data["reference"].setdefault(task, obs)
                if obs != ref:
                    sample["discrepancy"] = obs
                    save()
                    raise ValueError("shared output")
                require(sample["calls"] == (counts(tier, task, arm) if not i else {}), "dispatch")
                del product
            save()
        print(tier, i, order, flush=True)
    require(
        sha(folder / "solar") == s.ATLAS
        and data["source"] == sources()
        and all(sha(ROOT / k) == h for k, h in data["extra"].items()),
        "payload",
    )
    data["complete"] = True
    save()


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), sys.argv[2])
