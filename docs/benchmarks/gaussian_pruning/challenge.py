"""Check the original stock records without rerunning a multi-hour dynamic program."""

import hashlib
import json
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.gaussian_pruning import million

HERE = Path(__file__).resolve().parent
SOURCE = "bd06b4ff614fe637cdd56018ea737926dc89dfc75a47d6e4b01ddbdfe2c7fd48"
PHOTOMETRY = {
    100_000: ("pilot", "f2c4d2259479063e552e800a8300cfe5d73f411385e73046221df85f65ce7c5e"),
    1_000_000: ("million", "5432ce92aec79e77601b46fdee7c9ee19dca69e961420e09e5c0e701733e9baf"),
}
NUMPY_BINARY = "_multiarray_umath.cpython-312-x86_64-linux-gnu.so"
FILES = {
    NUMPY_BINARY: "1650f5b6a42b0022f9821b475725469237dbc77595f1d5c7ae7bbc0288002095",
    "bayesian_blocks.py": "9d922d69ab0836413480f421614d86750eb9bca2012c8542a03bf9df57b8b950",
}


def record(n):
    name, expected = PHOTOMETRY[n]
    raw = (HERE / (name + ".json")).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == expected, "stock record")
    d = json.loads(raw)
    require(d["source_sha256"] == sha(HERE / "million.py") == SOURCE, "source file")
    require(
        [d[k] for k in ("python", "astropy", "numpy")] == ["3.12.16", "7.2.4", "2.5.5"], "stack"
    )
    require(d["files"] == FILES and d["cpus"] == [1], "binary or affinity")
    require(
        all(type(d[k]) is int and d[k] > 0 for k in ("wall_ns", "cpu_ns", "peak_kib")), "resources"
    )
    out = d["result"]
    require(out["observations"] == n and out["seed"] == 3862026 and out["p0"] == 0.05, "design")
    return d


def check_result(result, n):
    """Rebuild the returned edges from cell indices, independent of the fitted model."""
    expected = record(n)["result"]
    require(result == expected, "different fitted result")
    t, x, e, truth = million.sample(n)
    require([million.snapshot(v) for v in (t, x, e)] == result["inputs"], "input identity")
    require(truth == (47 * n // 100, 47 * n // 100 + 180) == tuple(result["injected"]), "injection")
    cells = np.empty(n + 1, dtype=np.float64)
    cells[0], cells[-1] = t[0], t[-1]
    cells[1:-1] = np.add(t[1:], t[:-1]) / 2
    indices = np.asarray(result["boundaries"])
    require(
        indices.tolist() == ([0, 47_010, 47_180, n] if n == 100_000 else [0, 470_001, 470_179, n]),
        "cuts",
    )
    edges = cells[indices]
    require(
        million.snapshot(edges) == result["edges"] and edges.tolist() == result["values"],
        "cell edges",
    )
    return indices[1:-1] - np.array(truth)


def replay(n):
    import rastropy
    from rastropy.stats import bayesian_blocks

    require(n in PHOTOMETRY, "known input")
    # Avoid inadvertently starting hours of stock work on an unsupported build.
    with rastropy.capture_dispatch(details=True) as probe:
        million.observation(bayesian_blocks, 600)
    native = {("stats.bayesian_blocks", "rust", "measures"): 1}
    require(dict(probe) == native, f"native support required for the replay, saw {dict(probe)}")
    with rastropy.capture_dispatch(details=True) as trace:
        result = million.observation(bayesian_blocks, n)
    require(dict(trace) == native, "native dispatch")
    return check_result(result, n)


if __name__ == "__main__":
    for n in PHOTOMETRY:
        print(f"{n:,} points, offsets from injection", replay(n).tolist())
