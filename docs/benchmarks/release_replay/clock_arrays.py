"""Regenerate the first-year arrays for the cross-architecture transit-time comparison."""

import argparse
import json
import sys
import warnings
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.eclipse_grid.study import canonical
from docs.benchmarks.release_replay import public


def measure(path):
    require(__debug__ and "rastropy" not in sys.modules, "clean interpreter")
    path.mkdir(exist_ok=False)
    evidence = json.loads((public.HERE / "x86.json").read_bytes())
    public.check(evidence)
    before = public.bindings()
    public.data.conf.allow_internet = False
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        import rastropy
        from rastropy import _native

        require(
            sha(Path(_native.__file__)) == evidence["scoped"]["native"],
            "install the Linux CPython 3.12 preview",
        )
        inputs = public.worker.prepare("j1637")
        model, t, _, periods, widths = inputs[:5]
        start = public.worker.snapshot(*inputs[:5])
        with rastropy.accelerate_transit_search(workers=1) as scope:
            output = public.peak(model, t, periods, widths)
        route = [scope.accepted, scope.declined, scope.last_workers, scope.restored]
        require(route == [1, 0, 1, True] and public.bindings() == before, "runtime")
        outcome = public.worker.outcome(inputs, output, start)
        require(canonical(outcome) == canonical(evidence["original"]["science"]), "x86 result")
    for name in ("period", "duration", "transit_time"):
        np.save(path / f"{name}.npy", output[0][name], allow_pickle=False)
    print("Complete power and mask agreement", outcome["winner"], outcome["inside"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    measure(p.parse_args().out)
