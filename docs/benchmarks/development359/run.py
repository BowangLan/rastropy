"""Pair stock, stock again, prior Rastropy and the new release wheel on SDSS."""

import os
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha
from docs.benchmarks.development309.run import (
    CASES,
    CATALOG,
    SIZES,
    canonical,
    digest,
    read,
    worker,
)
from docs.benchmarks.development309.run import (
    SOURCES as BASE,
)

HERE = Path(__file__).resolve().parent
PRIOR = "3101479c3d841a9a0bc617160906099b3e6989fa"
ARMS = ("stock", "control", "prior", "current")
BLOCKS = 3
SOURCES = (
    *BASE,
    "rust/src/jackknife/lanes.rs",
    "docs/benchmarks/development359/run.py",
    "docs/benchmarks/development359/measure.sh",
    "docs/benchmarks/development359/prove.py",
    "docs/benchmarks/development359/METHOD.md",
    ".github/workflows/sdss-variance.yml",
)


def qualify(out, tier, path):
    """Independent direct check, outside all timed processes."""
    import hashlib

    import numpy as np

    from examples.sdss_jackknife import measurements, samples
    from rastropy import _native

    checksum = hashlib.sha256()
    rows = bins = squares = 0
    for _, _, x in samples(*measurements(path, tier), tier):
        saved = x.tobytes()
        x.flags.writeable = False
        actual = _native.jackknife_rows(x, False, True)
        independent = np.array([np.var(np.delete(x, i)) for i in range(len(x))])
        require(actual.tobytes() == independent.tobytes(), "variance rows")
        require(saved == x.tobytes() and not x.flags.writeable, "input changed")
        checksum.update(actual.tobytes())
        bins += 1
        rows += len(x)
        squares += len(x) * (len(x) - 1)
    require((rows, bins) == SIZES[tier][:2] and 8 * squares == SIZES[tier][3], "deletions")
    result = dict(
        binary=sha(Path(_native.__file__)),
        rows=rows,
        bins=bins,
        squares=squares,
        digest=checksum.hexdigest(),
    )
    print(canonical(result).decode(), flush=True)


def profile(out, arm):
    from rastropy import _native

    binary = Path(_native.__file__)
    require(binary.resolve().parent == (out / arm / "rastropy").resolve(), "wrong wheel")
    info = _native.build_info()
    require(info["profile"] == "release" and info["kernel_threads"] == 1, "build")
    require(not info["fast_math"] and not info["debug_assertions"], "compiler flags")
    if arm == "prior":
        require("jackknife_variance_lanes" not in info, "prior kernel")
    else:
        require(info["jackknife_variance_lanes"] in (1, 4, 8), "lane count")
        require(info["jackknife_variance_min_rows"] == 512, "threshold")
    print(canonical(info).decode(), flush=True)


def run(out, tier, path):
    target = out / "records" / (tier + ".json")
    target.parent.mkdir(exist_ok=True)
    require(not target.exists() and sha(path) == CATALOG, "input or output")
    sources = {k: sha(ROOT / k) for k in SOURCES}
    doc = dict(
        host=host(),
        tier=tier,
        prior=PRIOR,
        sources=sources,
        processes={},
        builds={},
        gate={},
        samples=[],
    )
    command = [sys.executable, "-B", str(HERE / "run.py"), str(out), tier, str(path)]
    children = {}

    def env(arm):
        roots = [str(ROOT)]
        if arm in ("current", "prior"):
            roots.insert(0, str(out / arm))
        return dict(os.environ, PYTHONPATH=os.pathsep.join(roots))

    def visit(arm, trace=False):
        p = children[arm]
        p.stdin.write("trace\n" if trace else "start\n")
        p.stdin.flush()
        results = read(p)
        require(set(results) == set(CASES), "cases")
        for case, sample in results.items():
            if trace:
                evidence = sample.pop("evidence")
                require(doc["gate"].setdefault(case, evidence) == evidence, "reference mismatch")
            require(sample["output"] == digest(canonical(doc["gate"][case])), "changed output")
        return results

    def separate(arm, mode):
        import json

        return json.loads(subprocess.check_output([*command, mode], env=env(arm)))

    for arm in ("prior", "current"):
        doc["builds"][arm] = separate(arm, "build-" + arm)
    doc["independent"] = separate("current", "qualify")
    print(tier, "NumPy agreed with every omitted row", doc["independent"], flush=True)
    try:
        for arm in ARMS:
            p = subprocess.Popen(
                [*command, arm],
                env=env(arm),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            children[arm] = p
            process = read(p)
            doc["processes"][arm] = process
            require(process["host"] == doc["host"] and process["inputs"] == CATALOG, "runtime")
            for key, value in process.items():
                if key not in ("pid", "binary"):
                    require(value == doc["processes"]["stock"][key], "worker profiles")
        hashes = [doc["processes"][a]["binary"] for a in ARMS]
        require(hashes[:2] == [None, None] and hashes[2] != hashes[3], "distinct binaries")
        require(hashes[3] == doc["independent"]["binary"], "qualification wheel")
        doc["warmup"] = {arm: visit(arm, True) for arm in ARMS}
        print(tier, "all warmups matched", flush=True)
        for i, order in enumerate(orders(ARMS, BLOCKS), 1):
            doc["samples"].append(dict(order=order, arms={arm: visit(arm) for arm in order}))
            print(tier, i, "verified", flush=True)
        for p in children.values():
            p.stdin.write("stop\n")
            p.stdin.flush()
            require(p.wait(timeout=60) == 0, "shutdown")
    finally:
        for p in children.values():
            if p.poll() is None:
                p.kill()
                p.wait()
    for arm in ("current", "prior"):
        (so,) = (out / arm / "rastropy").glob("_native*.so")
        require(doc["processes"][arm]["binary"] == sha(so), "wheel changed")
    require(host() == doc["host"] and sha(path) == CATALOG, "drift")
    require({k: sha(ROOT / k) for k in SOURCES} == sources, "source changed")
    with target.open("xb") as stream:
        stream.write(canonical(doc) + b"\n")


if __name__ == "__main__":
    folder, size, source = Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]).resolve()
    if len(sys.argv) == 4:
        run(folder, size, source)
    elif sys.argv[4] == "qualify":
        qualify(folder, size, source)
    elif sys.argv[4].startswith("build-"):
        profile(folder, sys.argv[4][6:])
    else:
        # Both wheels use the original scoped worker and identical batching.
        # They have different module roots and isolated export directories.
        mode = sys.argv[4]
        work = folder / ("work-" + mode)
        work.mkdir()
        worker(work, size, "current" if mode == "prior" else mode, source)
