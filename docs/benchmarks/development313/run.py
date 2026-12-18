"""Compare CCDProc uncertainty propagation and the full guide in isolated warm processes."""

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
PRIOR = "1fc651292d187f7505b0443cd029a65f8fdf4bc2"
MISSING = dict(medium=14156, large=42547, super=141300)
SOURCES = (
    "docs/benchmarks/development313/run.py",
    "docs/benchmarks/development313/measure.sh",
    "docs/benchmarks/development313/METHOD.md",
    "docs/benchmarks/development267/consumer/uv.lock",
    "docs/benchmarks/development267/frame.py",
    "benchmarks/ccd_reduction.py",
    "rust/src/ccd.rs",
    "rust/src/uncertainty.rs",
    "rust/src/short_stack_mad.rs",
    "src/rastropy/_ccd_deviation.py",
    ".github/workflows/ccd-errors.yml",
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
    count = {"medium": 5, "large": 3, "super": 1}[tier]
    return dict(multiply=count, subtract=count)


def prepare(image):
    import ccdproc as cp
    import numpy as np
    from astropy import units as u
    from astropy.nddata import CCDData

    raw = CCDData(image, unit=u.adu)
    debiased = cp.subtract_overscan(raw, overscan=raw[:, -32:], overscan_axis=1)
    gain = 1.1 * u.electron / u.adu
    source = cp.create_deviation(debiased, gain=gain, readnoise=5 * u.electron)
    # Treat the measured column medians as a fixed background model.
    columns = np.median(debiased.data, axis=0)
    model = CCDData(np.broadcast_to(columns, image.shape).copy(), unit=u.adu)
    return source, gain, model


def worker(out, tier, file, arm):
    import astropy
    import astroscrappy
    import ccdproc
    import numpy as np
    import scipy
    from astropy.nddata import StdDevUncertainty

    # The observer records CCDProc's reduction log separately.
    logging.getLogger().addHandler(logging.NullHandler())
    versions = {x.__name__: x.__version__ for x in (np, astropy, ccdproc, scipy, astroscrappy)}
    if tier == "guide":
        blocks = c._blocks(file)
        input_hash = c.BLOCKS
    else:
        image = c._frame_input(tier, file)
        input_hash = digest(image)
        source, gain, model = prepare(image)
        require(np.isnan(source.uncertainty.array).sum() == MISSING[tier], "missing values")

        def frame_hash():
            state = c._Outputs()
            state.frame("source", source)
            state.frame("model", model)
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
        require(hasattr(_native, "ccd_deviation"), "wrong build")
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
                                if tier == "guide":
                                    cp = stack.enter_context(r.accelerate_ccdproc())
                                ua = stack.enter_context(r.accelerate_uncertainties())
                            if tier == "guide":
                                values = c._guide_run(blocks)
                            elif case == "multiply":
                                filtered = source.multiply(gain)
                            else:
                                filtered = source.subtract(model)
                        wall = time.perf_counter_ns() - start
                        cpu = time.process_time_ns() - cpu
                if case != "reduction":
                    a = filtered.data
                    require(
                        type(a) is np.ndarray
                        and a.dtype is np.dtype("f8")
                        and a.shape == image.shape
                        and a.flags.writeable
                        and a.flags.c_contiguous,
                        "storage",
                    )
                    sigma = filtered.uncertainty.array
                    for original_frame in (
                        source.data,
                        source.uncertainty.array,
                        model.data,
                        image,
                    ):
                        require(not np.shares_memory(a, original_frame), "data alias")
                        require(not np.shares_memory(sigma, original_frame), "sigma alias")
                    require(not np.shares_memory(sigma, a), "shared output")
                    require(filtered.uncertainty.parent_nddata is filtered, "parent")
                    require(np.isnan(sigma).sum() == MISSING[tier], "missing errors")
                    products = c._Outputs()
                    products.frame(case, filtered)
                    values = products.finish()
                    del products, filtered, a, sigma
                    require(not image.flags.writeable and digest(image) == input_hash, "image")
                    require(initial == frame_hash(), "mutated detector input")
                require(bindings() == original, "changed binding")
                route = None
                if scoped:
                    require(ua.restored, "uncertainty scope")
                    route = [ua.accepted, ua.declined]
                    if tier == "guide":
                        require(cp.restored and cp.spatial_medians == cp.deviations == 1, "scopes")
                        expected = [8, 0] if arm == "current" else [5, 3]
                    else:
                        expected = [1, 0] if arm == "current" else [0, 1]
                    require(route == expected, "uncertainty routing")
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
                if tier == "guide":
                    require(
                        sample["calls"].get("ccdproc.create_deviation|rust|detector noise") == 1,
                        "noise route",
                    )
                else:
                    require(sample["calls"] == {f"StdDevUncertainty.{case}|rust|": 1}, "native")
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
