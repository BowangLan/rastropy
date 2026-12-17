"""CCDProc noise and full reduction comparison with sequential, isolated and warmed processes."""

import ctypes
import gc
import hashlib
import io
import json
import logging
import os
import resource
import subprocess
import sys
import time
import warnings
from contextlib import ExitStack
from pathlib import Path

from benchmarks import ccd_reduction as c
from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha

HERE = Path(__file__).resolve().parent
ARMS = ("stock", "control", "previous", "current")
BLOCKS = dict(guide=8, medium=4, large=3, super=2)
PRIOR = "be2e3f8a663e0480b674f8917a0689b93b27e9a1"
RESOLVED = {"medium": (792, 741), "large": (3986, 3329), "super": (30529, 28203)}
SOURCES = (
    "docs/benchmarks/development306/run.py",
    "docs/benchmarks/development306/measure.sh",
    "docs/benchmarks/development306/METHOD.md",
    "docs/benchmarks/development267/consumer/uv.lock",
    "docs/benchmarks/development267/frame.py",
    "benchmarks/ccd_reduction.py",
    "rust/src/ccd.rs",
    "rust/src/uncertainty.rs",
    "rust/src/short_stack_mad.rs",
    "src/rastropy/_ccd_deviation.py",
    ".github/workflows/ccd-noise.yml",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development267/consumer/pyproject.toml",
    "pyproject.toml",
    "uv.lock",
    "rust/src/spatial_median.rs",
    "rust/src/spatial_median/palette.rs",
    "rust/src/lib.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/_uncertainty.py",
    "src/rastropy/_ccd_median.py",
    "src/rastropy/_sigma_scope.py",
    "Cargo.lock",
    "Cargo.toml",
    "build.rs",
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def batches(tier):
    if tier == "guide":
        return {"reduction": 3}
    return {"reduction": 1, "noise": {"medium": 5, "large": 3, "super": 2}[tier]}


def worker(out, tier, file, arm):
    import astropy
    import astroscrappy
    import ccdproc
    import numpy as np
    import scipy
    from astropy import units as u
    from astropy.nddata import CCDData, StdDevUncertainty

    # The observer records CCDProc's reduction log separately.
    logging.getLogger().addHandler(logging.NullHandler())
    versions = {x.__name__: x.__version__ for x in (np, astropy, ccdproc, scipy, astroscrappy)}
    if tier == "guide":
        blocks = c._blocks(file)
        input_hash = c.BLOCKS
    else:
        image = c._frame_input(tier, file)
        input_hash = digest(image)
        source = CCDData(image, unit=u.adu, meta={"INSTRUME": "LFC"})

        def frame_hash():
            state = c._Outputs()
            state.frame("source", source)
            return {k: digest(v) for k, v in state.finish().items()}

        initial = frame_hash()

    scoped = arm in ("previous", "current")
    so = None
    if scoped:
        import rastropy as r
        from rastropy import _native

        binary = Path(_native.__file__).resolve()
        require(binary.parent == (out / arm / "rastropy").resolve(), "wrong installation")
        require(_native.build_info()["profile"] == "release", "use optimized builds")
        require(hasattr(_native, "ccd_deviation") == (arm == "current"), "wrong build")
        so = sha(binary)
    methods = ["_propagate_" + op for op in ("add", "subtract", "multiply", "divide")]

    def bindings():
        return [
            ccdproc.create_deviation,
            ccdproc.core.create_deviation,
            ccdproc.cosmicray_median,
            ccdproc.median_filter,
            *(getattr(StdDevUncertainty, name) for name in methods),
        ]

    original = bindings()
    trim = ctypes.CDLL(None).malloc_trim
    print(
        json.dumps(dict(versions=versions, binary=so, source=sha(file), input=input_hash)),
        flush=True,
    )
    for line in sys.stdin:
        if line.strip() == "stop":
            return
        trace = line.strip() == "trace"
        record = {}
        for case, count in batches(tier).items():
            samples = []
            for _ in range(count):
                gc.collect()
                with warnings.catch_warnings(record=True) as seen:
                    warnings.simplefilter("always")
                    from contextlib import nullcontext

                    capture = r.capture_dispatch() if scoped and trace else nullcontext({})
                    with capture as calls:
                        cpu = time.process_time_ns()
                        start = time.perf_counter_ns()
                        with ExitStack() as stack:
                            if scoped:
                                cp = stack.enter_context(r.accelerate_ccdproc())
                                ua = stack.enter_context(r.accelerate_uncertainties())
                            if case != "reduction":
                                filtered = ccdproc.create_deviation(
                                    source, gain=1.1 * u.electron / u.adu, readnoise=5 * u.electron
                                )
                            elif tier == "guide":
                                values = c._guide_run(blocks)
                            else:
                                values = c._frame_run(image)
                        wall = time.perf_counter_ns() - start
                        cpu = time.process_time_ns() - cpu
                if case != "reduction":
                    a = filtered.data
                    require(
                        type(a) is np.ndarray
                        and a.dtype is np.dtype("f8")
                        and a.shape == image.shape
                        and a.flags.owndata
                        and a.flags.writeable
                        and a.flags.c_contiguous,
                        "storage",
                    )
                    require(
                        not np.shares_memory(a, image) and source.meta is not filtered.meta, "alias"
                    )
                    products = c._Outputs()
                    require(filtered.uncertainty.parent_nddata is filtered, "parent")
                    require(not np.shares_memory(filtered.uncertainty.array, image), "sigma alias")
                    products.frame("noise", filtered)
                    values = products.finish()
                    del products, filtered, a
                if tier != "guide":
                    require(not image.flags.writeable and digest(image) == input_hash, "image")
                    require(initial == frame_hash(), "mutated detector input")
                require(bindings() == original, "changed binding")
                route = None
                if scoped:
                    require(
                        cp.restored
                        and ua.restored
                        and cp.spatial_medians == int(case == "reduction"),
                        "scopes",
                    )
                    route = dict(medians=cp.spatial_medians, errors=[ua.accepted, ua.declined])
                    require(
                        route["errors"]
                        == ([5, 3] if tier == "guide" else [int(case == "reduction"), 0]),
                        "propagation",
                    )
                    route.update(palette=cp.palette_medians, resolved=cp.resolved_windows)
                    use_palette = tier != "guide" and case == "reduction"
                    require(cp.palette_medians == int(use_palette), "palette")
                    require(
                        cp.resolved_windows == (RESOLVED[tier][0] if use_palette else 0),
                        "exact windows",
                    )
                    if arm == "current":
                        require(cp.deviations == 1, "noise")
                        route.update(deviations=cp.deviations)
                else:
                    require("rastropy" not in sys.modules, "stock imported accelerator")
                keys = {}
                for key, value in values.items():
                    buf = io.BytesIO()
                    np.save(buf, value, allow_pickle=False)
                    keys[key] = digest(buf.getbuffer())
                del buf, value, values
                evidence = dict(
                    arrays=keys,
                    warnings=[[c._type(w.message), str(w.message)] for w in seen],
                )
                token = digest(canonical(evidence))
                samples.append(
                    dict(
                        wall=wall,
                        cpu=cpu,
                        rss_kib=resource.getrusage(0).ru_maxrss,
                        output=token,
                        calls={"|".join(k): v for k, v in calls.items()},
                        route=route,
                    )
                )
            record[case] = dict(samples=samples, evidence=evidence)
        gc.collect()
        trim(0)
        print(json.dumps(record, allow_nan=False), flush=True)


def read(child):
    line = child.stdout.readline()
    if not line:
        raise RuntimeError(f"worker exited early ({child.wait()})")
    return json.loads(line)


def run(out, tier, file):
    target = out / "records" / (tier + ".json")
    target.parent.mkdir(exist_ok=True)
    require(not target.exists(), "choose a fresh directory")
    doc = dict(
        tier=tier,
        host=host(),
        previous=PRIOR,
        processes={},
        gate={},
        samples=[],
        sources={path: sha(ROOT / path) for path in SOURCES},
    )
    command = [sys.executable, "-B", str(HERE / "run.py"), str(out), tier, str(file)]
    children = {}

    def measure(arm, trace=False):
        p = children[arm]
        p.stdin.write("trace\n" if trace else "start\n")
        p.stdin.flush()
        records = read(p)
        for case, record in records.items():
            truth = doc["gate"].setdefault(case, record["evidence"])
            require(record["evidence"] == truth, "observations")
            token = digest(canonical(truth))
            for sample in record["samples"]:
                require(sample["output"] == token, f"{tier} {case} {arm} output changed")
        return {case: record["samples"] for case, record in records.items()}

    try:
        for arm in ARMS:
            path = str(ROOT)
            if arm in ("current", "previous"):
                path = str(out / arm) + os.pathsep + path
            p = subprocess.Popen(
                [*command, arm],
                env=dict(os.environ, PYTHONPATH=path),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            children[arm] = p
            doc["processes"][arm] = read(p)
        doc["warmup"] = {arm: measure(arm, True) for arm in ARMS}
        for case, group in doc["warmup"]["current"].items():
            for sample in group:
                require(
                    sample["calls"].get("ccdproc.create_deviation|rust|detector noise") == 1,
                    "noise route",
                )
                require(
                    sample["calls"].get("ccdproc.cosmicray_median|rust|residual and mask", 0)
                    == int(case == "reduction"),
                    "growth route",
                )
        print(tier, "verified warmup", flush=True)
        for i, order in enumerate(orders(ARMS, BLOCKS[tier])):
            row = {arm: measure(arm) for arm in order}
            doc["samples"].append(dict(order=order, arms=row))
            print(tier, i + 1, "verified", flush=True)
        for p in children.values():
            p.stdin.write("stop\n")
            p.stdin.flush()
            require(p.wait(timeout=60) == 0, "child process shutdown")
    finally:
        for p in children.values():
            if p.poll() is None:
                p.kill()
                p.wait()
    require(
        doc["host"] == host() and {path: sha(ROOT / path) for path in SOURCES} == doc["sources"],
        "drift",
    )
    require(all(proc["source"] == sha(file) for proc in doc["processes"].values()), "input changed")
    for arm in ("previous", "current"):
        (so,) = (out / arm / "rastropy").glob("_native*.so")
        require(doc["processes"][arm]["binary"] == sha(so), "wheel changed")
    with target.open("xb") as fp:
        fp.write(canonical(doc) + b"\n")


if __name__ == "__main__":
    args = (Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]).resolve())
    if len(sys.argv) == 5:
        worker(*args, sys.argv[4])
    else:
        run(*args)
