"""Pin the public job, exercise rejection cases, and check every plotted number."""

import json
import re
from copy import deepcopy

from report import analyze, audit, check_stock, check_trace, classify, read, render
from run import HERE, encode, require, sha

EXPECTED = "bc052bc7e5817910932c75c3f0dc151638385e775b7eec30f2ca02270e8bc4cb"
REVISION = "3095f1d12cfa49ceea44b6f02e8a21094424ca5c"


def mutations():
    gallery = ("series", "gallery")
    gate = ("rounds", 0, "entries")
    last = ("rounds", 10, "entries")
    yield ("plan", "seed"), 0
    yield ("plan", "cpus"), []
    yield ("plan", "builds", "previous", "wrapper"), "0" * 64
    yield ("plan", "environment", "OPENBLAS_NUM_THREADS"), "2"
    yield ("rounds", 1, "order", 1), "invalid arm"
    yield ("rounds", 3, "index"), 4
    yield (*gate, "stock", "source"), "0" * 64
    yield (*gate, "previous", "native"), None
    yield (*gate, "serial", *gallery, "checkpoints", 12, 1), []
    yield (*gate, "current", *gallery, "calls"), []
    yield (*gate, "current", "series", "super", "calls"), []
    yield (*last, "control", "sample"), "0" * 64
    yield (*last, "current", "versions", "astropy"), "7.2.3"
    yield (*last, "current", *gallery, "counts", 1), 0
    yield (*last, "current", *gallery, "arrays", 4), "0" * 64
    yield (*last, "serial", *gallery, "output"), "0" * 64
    yield (*last, "control", *gallery, "warnings"), []
    yield (*last, "previous", "series", "super", "cpu_ns"), -1
    yield (*last, "stock", "series", "medium", "peak_kib"), 1
    yield (*last, "current", "series", "large", "wall_ns"), True
    yield (*last, "stock", "series", "medium", "calls"), [["op", "rust", "trace", 1]]


def reject(record):
    try:
        audit(record)
    except ValueError:
        return
    raise AssertionError("invalid experiment accepted")


def negative_checks(data):
    reject(dict(data, rounds=data["rounds"][:-1]))
    for count, (path, replacement) in enumerate(mutations(), 1):
        record = deepcopy(data)
        obj = record
        for key in path[:-1]:
            obj = obj[key]
        require(obj[path[-1]] != replacement, "ineffective test mutation")
        obj[path[-1]] = replacement
        reject(record)
    return count + 1


def boundary_checks():
    for median, low, high, expected in (
        (1.05, 1.02, 1.1, "Inconclusive"),
        (1.06, 1, 1.1, "Inconclusive"),
        (1.06, 1.01, 1.1, "Gain"),
        (1 / 1.05, 0.9, 0.99, "Inconclusive"),
        (0.92, 0.9, 1, "Inconclusive"),
        (0.92, 0.9, 0.99, "Regression"),
        (102, 99.9999, 105, "Gain"),
        (102, 100, 105, "At least 100×"),
    ):
        pair = dict(ratio=median, low=low, high=high)
        require(classify(pair, True) == expected, "decision boundary")
        require(classify(pair, False) == "Inconclusive", "unstable control")


def local_comparison(data):
    """Keep exploratory observations separate from the timed experiment."""
    hashes = {
        "stock": "76d523693911da7e5d93ec77c6c470686a4617b496c740357f70332ebc2f8eb8",
        "current": "f5de553098562bad6fa11196c17e0df97cffc924997f226451f1a2f52d77c788",
    }
    pair = {}
    for arm, digest in hashes.items():
        path = HERE / f"local-{arm}.json"
        require(sha(path) == digest, "local observations")
        pair[arm] = entry = json.loads(path.read_bytes())
        require(entry["gate"] is True and entry["arm"] == arm, "local process")
        check_stock(entry)
    stock = pair["stock"]
    current = pair["current"]
    require(stock["cpus"] == current["cpus"], "local cpu set")
    require(stock["native"] is None and stock["wrapper"] is None, "local stock")
    require(current["wrapper"] == data["plan"]["builds"]["current"]["wrapper"], "adapter")
    check_trace(current["series"])
    hosted = data["rounds"][0]["entries"]["stock"]
    for name, row in stock["series"].items():
        require(row["calls"] == [], "local reference trace")
        for key in ("checkpoints", "counts", "arrays", "warnings", "output"):
            require(row[key] == current["series"][name][key], "different local results")
        # These comparisons record host-dependent differences in the two
        # stock references. Do not merge their per-host timing samples.
        public = hosted["series"][name]
        match = [a == b for a, b in zip(row["arrays"], public["arrays"], strict=True)]
        if name == "gallery":
            require(all(match) and row["warnings"] != public["warnings"], "gallery observations")
        else:
            require(match == [False, True, True], "grid observations")


def main():
    path = HERE / "measurements.json"
    require(sha(path) == EXPECTED, "public job SHA-256 mismatch")
    data = read(path)
    require(data["plan"]["revision"] == REVISION, "measured revision")
    rows = analyze(data)
    local_comparison(data)
    chart = (HERE / "results.html").read_text()
    (embedded,) = re.findall(r'<script id="records" type="application/json">(.+?)</script>', chart)
    require(embedded.encode() == encode(rows), "chart differs from raw results")
    require((HERE / "REPORT.md").read_text() == render(data, rows), "report differs")
    boundary_checks()
    rejected = negative_checks(data)
    print(f"Verified 55 processes, 220 cases, 20 intervals and {rejected} rejected archives")


if __name__ == "__main__":
    main()
