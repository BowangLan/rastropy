"""Independent, unmodified Astropy run on one million observations of one simulated star."""

import argparse
import hashlib
import json
import os
import platform
import resource
import sys
import time
import warnings
from pathlib import Path

import astropy
import numpy as np
from astropy.stats import bayesian_blocks

SEED = 3862026
COUNT = 1_000_000
P0 = 0.05


def sample(n=COUNT):
    """An isolated dip with variable point uncertainties and gaps in the time series."""
    rng = np.random.default_rng(SEED)
    t = np.cumsum(rng.geometric(0.90, n), dtype=np.float64) / 1440
    s = rng.uniform(0.65, 1.55, n)
    y = rng.normal(size=n) * s
    start = 47 * n // 100
    finish = start + 180
    y[start:finish] -= 0.9
    return t, y, s, (start, finish)


def snapshot(a):
    return dict(
        sha256=hashlib.sha256(a.tobytes()).hexdigest(),
        dtype=a.dtype.str,
        shape=list(a.shape),
        strides=list(a.strides),
        owns=a.base is None,
        flags=a.flags.num,
    )


def observation(fit, n):
    t, x, e, truth = sample(n)
    inputs = [snapshot(a) for a in (t, x, e)]
    with warnings.catch_warnings(record=True) as messages:
        warnings.simplefilter("always")
        edges = fit(t, x, e, fitness="measures", p0=P0)
    cells = np.r_[t[0], 0.5 * (t[1:] + t[:-1]), t[-1]]
    indices = np.searchsorted(cells, edges)
    if not (
        type(edges) is np.ndarray
        and not messages
        and inputs == [snapshot(a) for a in (t, x, e)]
        and np.all(np.diff(indices) > 0)
        and indices[0] == 0
        and indices[-1] == n
        and cells[indices].tobytes() == edges.tobytes()
    ):
        raise ValueError("unexpected warning, mutation or edge structure")
    return dict(
        observations=n,
        seed=SEED,
        p0=P0,
        injected=list(truth),
        inputs=inputs,
        boundaries=indices.tolist(),
        edges=snapshot(edges),
        values=edges.tolist(),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    n = 100_000 if args.pilot else COUNT
    if args.output.exists() or len(os.sched_getaffinity(0)) != 1:
        raise ValueError("new file and one CPU required")
    if astropy.__version__ != "7.2.4" or np.__version__ != "2.5.5":
        raise ValueError("use the locked 3.12 environment")
    source = Path(__file__).read_bytes()
    start = time.perf_counter_ns(), time.process_time_ns()
    print(f"Stock Astropy on {n:,} observations", flush=True)
    result = observation(bayesian_blocks, n)
    elapsed = time.perf_counter_ns() - start[0], time.process_time_ns() - start[1]
    if "rastropy" in sys.modules or source != Path(__file__).read_bytes():
        raise ValueError("changed source or imported the candidate")
    doc = dict(
        result=result,
        wall_ns=elapsed[0],
        cpu_ns=elapsed[1],
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        python=platform.python_version(),
        astropy=astropy.__version__,
        numpy=np.__version__,
        cpus=sorted(os.sched_getaffinity(0)),
        platform=platform.platform(),
        source_sha256=hashlib.sha256(source).hexdigest(),
        files={
            str(Path(v.__file__).name): hashlib.sha256(Path(v.__file__).read_bytes()).hexdigest()
            for v in (sys.modules[bayesian_blocks.__module__], np._core._multiarray_umath)
        },
    )
    raw = json.dumps(doc, sort_keys=True, allow_nan=False, indent=2) + "\n"
    with args.output.open("x") as f:
        f.write(raw)
    print(result["boundaries"], elapsed, hashlib.sha256(raw.encode()).hexdigest(), flush=True)


if __name__ == "__main__":
    main()
