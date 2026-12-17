"""Paired SDSS jackknife measurements on a single CPU, isolated by process."""

import gc
import hashlib
import json
import os
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha

HERE = Path(__file__).resolve().parent
ARMS = ("stock", "control", "stream", "current")
BLOCKS = dict(medium=4, large=3, super=2)
CASES = ("survey", "mean", "median", "std")
EDGES = dict(medium=2.255, large=2.26, super=2.275)
# Selected rows, groups, isolated sample size, total dense bytes per statistic.
SIZES = {
    "medium": (7441, 1, 1573, 442888320),
    "large": (55027, 8, 3067, 3033088000),
    "super": (283225, 199, 7441, 7787591696),
}
CATALOG = "199776ca1f3778deb87d0c7d3ac65ce816ce9dc5836c31d9becbfe81b4f46a84"
SOURCES = (
    "Cargo.toml",
    "Cargo.lock",
    "pyproject.toml",
    "uv.lock",
    "build.rs",
    "rust/src/jackknife.rs",
    "rust/src/lib.rs",
    "rust/src/short_stack_mad.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/stats/__init__.py",
    "src/rastropy/stats/jackknife.py",
    "src/rastropy/_config.py",
    "src/rastropy/_compat.py",
    "examples/sdss_jackknife.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    "docs/benchmarks/development309/measure.sh",
    "docs/benchmarks/development309/METHOD.md",
    ".github/workflows/sdss-jackknife.yml",
)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def batch(arm, tier, case):
    if arm == "current":
        if case in ("mean", "median"):
            return 64
        if case == "std" and tier == "medium":
            return 4
    return 1


def expected(arm, tier, case):
    if arm != "current":
        return {}
    functions = CASES[1:] if case == "survey" else [case]
    return {
        "stats.jackknife_stats|rust|" + f: SIZES[tier][1] if case == "survey" else 1
        for f in functions
    }


def worker(out, tier, arm, path):
    import astropy
    import numpy as np
    import scipy
    from astropy import stats
    from scipy.special import erfinv

    from examples.sdss_jackknife import analyze, measurements, samples

    original = stats.jackknife_stats
    active = arm == "current"
    if active:
        import rastropy as rt
        from rastropy import _native

        require(_native.build_info()["profile"] == "release", "release build")
    rows, groups, n, total = SIZES[tier]
    visual, residual = measurements(path, tier)
    sizes = [len(v) for _, _, v in samples(visual, residual, tier)]
    data = residual[(visual >= 2.25) & (visual < EDGES[tier])]
    require(
        len(visual) == len(residual) == sum(sizes) == rows
        and len(sizes) == groups
        and len(data) == n,
        "sample",
    )
    require(max(sizes) == 7441 and sum(8 * k * (k - 1) for k in sizes) == total, "bins")
    data.flags.writeable = False
    short = digest(data)
    info = dict(
        pid=os.getpid(),
        versions=[astropy.__version__, np.__version__, scipy.__version__],
        binary=sha(Path(_native.__file__)) if active else None,
        astropy=sha(Path(stats.jackknife.__file__)),
        sizes=sizes,
        z=digest(visual),
        residual=digest(residual),
        short=short,
        inputs=sha(path),
        host=host(),
    )
    print(canonical(info).decode(), flush=True)

    def stream(v, func):
        # Straightforward exact NumPy alternative, one deletion at a time.
        size = len(v)
        full = func(v)
        r = np.fromiter((func(np.delete(v, i)) for i in range(size)), float, size)
        center = np.mean(r)
        bias = (size - 1) * (center - full)
        err = np.sqrt((size - 1) * np.mean((r - center) * (r - center)))
        value = full - bias
        return value, bias, err, value + np.sqrt(2.0) * erfinv(0.95) * np.array([-err, err])

    def run_case(case, export):
        with rt.accelerate_jackknife() if active else nullcontext():
            method = stream if arm == "stream" else stats.jackknife_stats
            if case == "survey":
                return analyze(path, export, tier, estimator=method)
            return method(data, getattr(np, case))

    def evidence(case, result, export):
        if case == "survey":
            require(len(result) == 3 * groups and result["n"][::3].tolist() == sizes, "table")
            require(result["statistic"].tolist() == list(CASES[1:]) * groups, "statistics")
            return dict(
                table=sha(export),
                metadata=result.meta,
                rows=len(result),
                fields=[
                    [k, result[k].dtype.str, digest(result[k].tobytes())] for k in result.colnames
                ],
            )
        a, b, c, ci = result
        require(type(result) is tuple and all(type(v) is np.float64 for v in (a, b, c)), "scalars")
        require(
            type(ci) is np.ndarray
            and ci.dtype == np.float64
            and ci.shape == (2,)
            and ci.flags.owndata
            and ci.flags.writeable,
            "interval",
        )
        return dict(raw=np.array([a, b, c, *ci]).tobytes().hex(), strides=list(ci.strides))

    export = out / (arm + ".ecsv")
    for line in sys.stdin:
        if line.strip() == "stop":
            return
        trace = line.strip() == "trace"
        answer = {}
        for case in CASES:
            count = 1 if trace else batch(arm, tier, case)
            require(not export.exists(), "use a new export")
            gc.collect()
            with (
                warnings.catch_warnings(record=True) as seen,
                rt.capture_dispatch() if trace and active else nullcontext() as counts,
            ):
                warnings.simplefilter("always")
                cpu = time.process_time_ns()
                start = time.perf_counter_ns()
                results = [run_case(case, export) for _ in range(count)]
                wall = time.perf_counter_ns() - start
                cpu = time.process_time_ns() - cpu
            require(not seen and ("rastropy" in sys.modules) == active, "warnings or imports")
            require(
                original is stats.jackknife_stats is stats.jackknife.jackknife_stats, "restoration"
            )
            require(digest(data) == short and not data.flags.writeable, "input mutation")
            observations = evidence(case, results[0], export)
            require(
                all(evidence(case, r, export) == observations for r in results[1:]),
                "batch mismatch",
            )
            if case == "survey":
                export.unlink()
            calls = {"|".join(k): v for k, v in (counts or {}).items()}
            require(calls == (expected(arm, tier, case) if trace else {}), "dispatch")
            answer[case] = dict(
                count=count,
                wall=wall,
                cpu=cpu,
                rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                output=digest(canonical(observations)),
                calls=calls,
            )
            if trace:
                answer[case]["evidence"] = observations
            del results
        print(canonical(answer).decode(), flush=True)


def read(p):
    line = p.stdout.readline()
    if not line:
        raise RuntimeError(f"worker exited early ({p.wait()})")
    return json.loads(line)


def run(out, tier, path):
    target = out / "records" / (tier + ".json")
    target.parent.mkdir(exist_ok=True)
    require(not target.exists() and sha(path) == CATALOG, "input or output")
    doc = dict(
        host=host(),
        tier=tier,
        processes={},
        gate={},
        samples=[],
        sources={k: sha(ROOT / k) for k in SOURCES},
    )
    command = [sys.executable, "-B", str(HERE / "run.py"), str(out), tier, str(path)]
    children = {}

    def visit(arm, trace=False):
        p = children[arm]
        p.stdin.write("trace\n" if trace else "start\n")
        p.stdin.flush()
        results = read(p)
        require(set(results) == set(CASES), "cases")
        for case, sample in results.items():
            if trace:
                observed = sample.pop("evidence")
                require(doc["gate"].setdefault(case, observed) == observed, "stock mismatch")
            require(sample["output"] == digest(canonical(doc["gate"][case])), "changed outcome")
        return results

    try:
        for arm in ARMS:
            roots = [str(ROOT)]
            if arm == "current":
                roots.insert(0, str(out / "current"))
            p = subprocess.Popen(
                [*command, arm],
                env=dict(os.environ, PYTHONPATH=os.pathsep.join(roots)),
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
        doc["warmup"] = {arm: visit(arm, True) for arm in ARMS}
        print(tier, "all warmups matched", flush=True)
        for i, order in enumerate(orders(ARMS, BLOCKS[tier]), 1):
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
    require(
        host() == doc["host"]
        and sha(path) == CATALOG
        and {k: sha(ROOT / k) for k in SOURCES} == doc["sources"],
        "drift",
    )
    (so,) = (out / "current" / "rastropy").glob("_native*.so")
    require(doc["processes"]["current"]["binary"] == sha(so), "wheel")
    with target.open("xb") as stream:
        stream.write(canonical(doc) + b"\n")


if __name__ == "__main__":
    args = (Path(sys.argv[1]).resolve(), sys.argv[2])
    source = Path(sys.argv[3]).resolve()
    if len(sys.argv) == 5:
        worker(*args, sys.argv[4], source)
    else:
        run(*args, source)
