"""Compare CCDProc cosmic ray cleaning and the full guide in isolated warm processes."""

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
from contextlib import ExitStack, nullcontext
from pathlib import Path

from benchmarks import ccd_reduction as c
from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha

HERE = Path(__file__).resolve().parent
ARMS = ("stock", "control", "previous", "current")
BLOCKS = dict(guide=8, medium=4, large=3, super=2)
SOURCES = (
    "docs/benchmarks/development325/run.py",
    "docs/benchmarks/development325/METHOD.md",
    ".github/workflows/ccd-lacosmic.yml",
    "docs/benchmarks/development267/consumer/uv.lock",
    "docs/benchmarks/development267/frame.py",
    "benchmarks/ccd_reduction.py",
    "rust/src/separable_median.rs",
    "rust/src/lib.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/_separable_median.py",
    "src/rastropy/_ccd_median.py",
    "src/rastropy/_sigma_scope.py",
    "Cargo.lock",
    "uv.lock",
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def batches(tier):
    if tier == "guide":
        return {"reduction": 3}
    return dict(clean=1, filter7={"medium": 5, "large": 3, "super": 1}[tier])


def events(case):
    if case == "filter7":
        counts = {7: 1}
    else:
        iters = 1 if case == "reduction" else 4
        counts = {7: 1 + 2 * iters, 5: iters, 9: iters}
    return {f"astroscrappy.sepmedfilt{k}|rust|separable median": v for k, v in counts.items()}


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
        from astropy import units as u
        from astropy.nddata import CCDData

        source = CCDData(image, unit=u.adu)
        pixels = np.array(image * float(np.float32(1.1)), dtype="f4")
        initial = digest(pixels)
    detector = astroscrappy.astroscrappy
    scoped = arm in ("previous", "current")
    so = None
    if scoped:
        import rastropy as r
        from rastropy import _native

        binary = Path(_native.__file__).resolve()
        require(binary.parent == ROOT / "src/rastropy", "wrong installation")
        require(_native.build_info()["profile"] == "release", "use optimized builds")
        require(hasattr(_native, "separable_median"), "wrong build")
        so = sha(binary)
    methods = ["_propagate_" + op for op in ("add", "subtract", "multiply", "divide")]

    def bindings():
        return [
            ccdproc.cosmicray_lacosmic,
            astroscrappy.detect_cosmics,
            detector.sepmedfilt5,
            detector.sepmedfilt7,
            detector.sepmedfilt9,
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

                    capture = r.capture_dispatch() if scoped and trace else nullcontext({})
                    with capture as calls:
                        cpu = time.process_time_ns()
                        start = time.perf_counter_ns()
                        with ExitStack() as stack:
                            if scoped:
                                cp = stack.enter_context(
                                    r.accelerate_ccdproc(lacosmic=arm == "current")
                                )
                                if tier == "guide":
                                    ua = stack.enter_context(r.accelerate_uncertainties())
                            if tier == "guide":
                                values = c._guide_run(blocks)
                            elif case == "clean":
                                filtered = ccdproc.cosmicray_lacosmic(
                                    source, sigclip=5, gain=1.1, readnoise=5.0
                                )
                            else:
                                filtered = detector.sepmedfilt7(pixels)
                        wall = time.perf_counter_ns() - start
                        cpu = time.process_time_ns() - cpu
                if case != "reduction":
                    products = c._Outputs()
                    if case == "clean":
                        require(
                            type(filtered) is CCDData and filtered.mask.dtype == bool, "product"
                        )
                        require(not np.shares_memory(filtered.data, image), "alias")
                        products.frame(case, filtered)
                        products.meta["flags"] = int(filtered.mask.sum())
                        require(products.meta["flags"] > 0, "no detections")
                    else:
                        products.array(case, filtered)
                        require(
                            filtered.flags.owndata and not np.shares_memory(filtered, pixels),
                            "storage",
                        )
                    values = products.finish()
                    del products, filtered
                    require(not image.flags.writeable and digest(image) == input_hash, "image")
                    require(
                        digest(pixels) == initial and source.mask is None and not source.meta,
                        "inputs",
                    )
                require(bindings() == original, "changed binding")
                route = None
                if scoped:
                    require(cp.restored, "scope")
                    route = cp.separable_medians
                    expected = sum(events(case).values()) if arm == "current" else 0
                    require(route == expected, f"{case}: {route} filters, expected {expected}")
                    if tier == "guide":
                        require(cp.spatial_medians == cp.deviations == 1, "guide dispatch")
                        require(ua.restored and [ua.accepted, ua.declined] == [8, 0], "uncertainty")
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
        run=os.getenv("GITHUB_RUN_ID"),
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
                path = str(ROOT / "src") + os.pathsep + path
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
                actual = {k: v for k, v in sample["calls"].items() if k.startswith("astroscrappy.")}
                require(actual == events(case), "detector dispatch")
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
        (so,) = (ROOT / "src/rastropy").glob("_native*.so")
        require(doc["processes"][arm]["binary"] == sha(so), "wheel changed")
    with target.open("xb") as fp:
        fp.write(canonical(doc) + b"\n")


if __name__ == "__main__":
    args = (Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]).resolve())
    if len(sys.argv) == 5:
        worker(*args, sys.argv[4])
    else:
        run(*args)
