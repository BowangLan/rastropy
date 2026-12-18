"""Paired Astropy bootstrap runs on observed SDSS redshift differences."""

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
ARMS = ("stock", "control", "numpy", "current")
CASES = ("median", "mean", "std", "survey")
# Survey sample size, group count, lower edge and size of separate prepared bin.
SIZES = {
    "medium": (7441, 1, 4.7, 16),
    "large": (55027, 8, 4.225, 64),
    "super": (283225, 199, 2.25, 7441),
}
CATALOG = "199776ca1f3778deb87d0c7d3ac65ce816ce9dc5836c31d9becbfe81b4f46a84"
SEED = 3192026
SOURCES = (
    "Cargo.toml",
    "Cargo.lock",
    "pyproject.toml",
    "uv.lock",
    "build.rs",
    "rust/src/bootstrap.rs",
    "rust/src/lib.rs",
    "rust/src/short_stack_mad.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/stats/__init__.py",
    "src/rastropy/stats/_bootstrap.py",
    "src/rastropy/stats/funcs.py",
    "src/rastropy/_config.py",
    "src/rastropy/_compat.py",
    "examples/sdss_jackknife.py",
    "examples/sdss_bootstrap.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development319/run.py",
    "docs/benchmarks/development319/measure.sh",
    "docs/benchmarks/development319/METHOD.md",
    ".github/workflows/sdss-bootstrap.yml",
)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def expected(arm, tier, case):
    if arm != "current":
        return {}
    if case == "survey":
        return {"stats.bootstrap|rust|median": SIZES[tier][1]}
    return {"stats.bootstrap|rust|" + case: 1}


def worker(out, tier, arm, path):
    import astropy
    import numpy as np
    from astropy import stats

    from examples.sdss_bootstrap import analyze, measurements, samples

    original = stats.bootstrap
    active = arm == "current"
    if active:
        import rastropy as rt
        from rastropy import _native

        require(_native.build_info()["profile"] == "release", "release build")
    rows, groups, edge, n = SIZES[tier]
    sizes = [len(x) for _, _, x in samples(*measurements(path, tier), tier)]
    (data,) = (x for lo, _, x in samples(*measurements(path, "super"), "super") if lo == edge)
    require(len(sizes) == groups and sum(sizes) == rows and len(data) == n, "sample")
    require(data.dtype == np.float64 and np.isfinite(data).all(), "measurements")
    data.flags.writeable = False
    info = dict(
        pid=os.getpid(),
        versions=[astropy.__version__, np.__version__],
        binary=sha(Path(_native.__file__)) if active else None,
        astropy=sha(Path(stats.funcs.__file__)),
        sizes=sizes,
        short=digest(data),
        inputs=sha(path),
        host=host(),
    )
    require(info["versions"] == ["7.2.4", "2.5.5"], "reference versions")
    print(canonical(info).decode(), flush=True)

    def vectorized(x, bootnum, bootfunc):
        result = np.empty(bootnum)
        step = (1 << 19) // len(x)
        for i in range(0, bootnum, step):
            block = result[i : i + step]
            ix = np.random.randint(0, len(x), size=(len(block), len(x)))
            block[:] = bootfunc(x[ix], axis=1)
        return result

    def run_case(case, export):
        with rt.accelerate_bootstrap() if active else nullcontext():
            method = vectorized if arm == "numpy" else stats.bootstrap
            if case == "survey":
                return analyze(path, export, tier, estimator=method)
            return method(data, bootnum=10000, bootfunc=getattr(np, case))

    def evidence(case, result, export):
        kind, words, pos, has, cached = np.random.get_state()
        state = [kind, digest(words), pos, has, float(cached).hex(), digest(np.random.bytes(256))]
        if case == "survey":
            require(result["n"].tolist() == sizes, "bin counts")
            return dict(
                state=state,
                table=sha(export),
                metadata=result.meta,
                fields=[
                    [k, result[k].dtype.str, digest(result[k].tobytes())] for k in result.colnames
                ],
            )
        require(
            type(result) is np.ndarray
            and result.dtype == np.float64
            and result.shape == (10000,)
            and result.flags.owndata
            and result.flags.writeable
            and result.strides == (8,),
            "distribution",
        )
        return dict(state=state, distribution=digest(result))

    export = out / (arm + ".ecsv")
    for line in sys.stdin:
        if line.strip() == "stop":
            return
        trace = line.strip() == "trace"
        answer = {}
        for case in CASES:
            require(not export.exists(), "fresh export")
            gc.collect()
            np.random.seed(SEED)
            np.random.standard_normal()
            with (
                warnings.catch_warnings(record=True) as seen,
                rt.capture_dispatch() if trace and active else nullcontext({}) as counts,
            ):
                warnings.simplefilter("always")
                cpu = time.process_time_ns()
                start = time.perf_counter_ns()
                result = run_case(case, export)
                wall = time.perf_counter_ns() - start
                cpu = time.process_time_ns() - cpu
            require(not seen and ("rastropy" in sys.modules) == active, "warnings or imports")
            require(original is stats.bootstrap is stats.funcs.bootstrap, "restoration")
            require(digest(data) == info["short"] and not data.flags.writeable, "input mutation")
            observations = evidence(case, result, export)
            if case == "survey":
                export.unlink()
            calls = {"|".join(k): v for k, v in counts.items()}
            require(calls == (expected(arm, tier, case) if trace else {}), "dispatch")
            answer[case] = dict(
                wall=wall,
                cpu=cpu,
                rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                output=digest(canonical(observations)),
                calls=calls,
            )
            if trace:
                answer[case]["evidence"] = observations
            del result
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
        for i, order in enumerate(orders(ARMS, 3), 1):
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
