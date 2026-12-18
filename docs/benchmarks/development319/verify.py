"""Check all clocks, paths, observations and the published NumPy stream endpoints."""

import argparse
import json
import os
import re
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from run import (
    ARMS,
    CASES,
    CATALOG,
    HERE,
    SEED,
    SIZES,
    SOURCES,
    canonical,
    digest,
    expected,
    orders,
    require,
    sha,
)

from docs.benchmarks.development275.schedule import ENV, ROOT

REVISION = "70bb8014ebd4212dc112bd63ff172261dd556e8d"


def stream(lengths, repeats):
    # Independent partition of the same stream. Never call Rastropy.
    rng = np.random.RandomState(SEED)
    rng.standard_normal()
    for size in lengths:
        remaining = size * repeats
        while remaining:
            n = min(remaining, 999983)
            rng.randint(0, size, size=n)
            remaining -= n
    kind, state, pos, has, cached = rng.get_state()
    return [kind, digest(state), pos, has, float(cached).hex(), digest(rng.bytes(256))]


def verify(tier, doc, sources, *, replay=False):
    host = doc["host"]
    require(host["revision"] == REVISION and doc["tier"] == tier, "publication")
    require(len(host["cpus"]) == 1 and host["environment"] == ENV, "CPU and threads")
    require(host["python"] == "3.12.16" and doc["sources"] == sources, "runtime and sources")
    require(set(sources) == set(SOURCES) and set(doc["gate"]) == set(CASES), "coverage")
    workers = doc["processes"]
    require(set(workers) == set(ARMS) and len({x["pid"] for x in workers.values()}) == 4, "arms")
    stock = workers["stock"]
    rows, groups, _, n = SIZES[tier]
    require(len(stock["sizes"]) == groups and sum(stock["sizes"]) == rows, "spectra")
    require(stock["inputs"] == CATALOG and stock["host"] == host, "host and catalog")
    require(stock["versions"] == ["7.2.4", "2.5.5"], "versions")
    for arm, worker in workers.items():
        require(worker == dict(stock, pid=worker["pid"], binary=worker["binary"]), "same input")
        if arm == "current":
            require(re.fullmatch("[0-9a-f]{64}", worker["binary"]), "wheel")
        else:
            require(worker["binary"] is None, "stock isolation")
    if replay:
        short = stream([n], 10000)
        full = stream(stock["sizes"], 1000)
        for case, observed in doc["gate"].items():
            require(observed["state"] == (full if case == "survey" else short), "RNG replay")

    def visit(arms, trace):
        require(set(arms) == set(ARMS), "missing arm")
        for arm, results in arms.items():
            require(set(results) == set(CASES), "missing case")
            for case, row in results.items():
                require(row["calls"] == (expected(arm, tier, case) if trace else {}), "path")
                require(row["output"] == digest(canonical(doc["gate"][case])), "output or RNG")
                for k in ("wall", "cpu", "rss_kib"):
                    require(type(row[k]) is int and row[k] > 0, k)

    visit(doc["warmup"], True)
    for order, row in zip(orders(ARMS, 3), doc["samples"], strict=True):
        require(order == row["order"], "unbalanced")
        visit(row["arms"], False)


def negative_checks(doc, sources):
    for change in (
        lambda d: d["samples"].pop(),
        lambda d: d["samples"][1]["order"].reverse(),
        lambda d: d["processes"]["numpy"].update(binary="0" * 64),
        lambda d: d["gate"]["median"]["state"].pop(),
        lambda d: d["warmup"]["current"]["survey"]["calls"].clear(),
        lambda d: d["samples"][0]["arms"]["current"]["median"].update(wall=0),
        lambda d: d["samples"][-1]["arms"]["stock"]["std"].update(output="0" * 64),
    ):
        broken = deepcopy(doc)
        change(broken)
        try:
            verify("medium", broken, sources)
        except ValueError:
            continue
        raise AssertionError("accepted damaged evidence")


def check_catalog(tier, doc, path):
    """Replay one complete visit using the installed build and the public FITS file."""
    require(sha(path) == CATALOG, "SDSS release")
    cpu = min(os.sched_getaffinity(0))
    with TemporaryDirectory() as out:
        for arm in ("stock", "current"):
            command = [
                "taskset",
                "-c",
                str(cpu),
                sys.executable,
                "-B",
                str(HERE / "run.py"),
                out,
                tier,
                str(path),
                arm,
            ]
            proc = subprocess.run(
                command,
                cwd=ROOT,
                env=dict(os.environ, **ENV, PYTHONPATH=str(ROOT)),
                text=True,
                input="trace\n",
                stdout=subprocess.PIPE,
                check=True,
            )
            info, observations = map(json.loads, proc.stdout.splitlines())
            for key in ("inputs", "sizes", "short", "versions", "astropy"):
                require(info[key] == doc["processes"][arm][key], key)
            for case in CASES:
                require(observations[case]["evidence"] == doc["gate"][case], f"{arm} {case}")
            print(tier, arm, "matched all archived results and generator states")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, help="also reproduce outputs on SDSS DR12Q")
    args = parser.parse_args()
    pins = json.loads((HERE / "pins.json").read_bytes())
    for path in ("run.py", "measure.sh", "METHOD.md"):
        current = HERE / path
        require(sha(current) == pins["sources"][str(current.relative_to(ROOT))], path)
    for tier in SIZES:
        source = HERE / f"{tier}.json"
        require(sha(source) == pins["records"][tier], "archived record")
        doc = json.loads(source.read_bytes())
        verify(tier, doc, pins["sources"], replay=True)
        if tier == "medium":
            negative_checks(doc, pins["sources"])
        print(tier, "verified 208 observations and independently replayed both streams")
        if args.catalog:
            check_catalog(tier, doc, args.catalog.resolve())
