"""Compare CCDProc CCDData arithmetic and the full guide in isolated warm processes."""

import ctypes
import gc
import io
import json
import logging
import resource
import sys
import time
import warnings
from contextlib import ExitStack, nullcontext
from pathlib import Path
from unittest.mock import patch

from benchmarks import ccd_reduction as c
from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.development313.run import MISSING, prepare
from docs.benchmarks.development325 import run as protocol
from docs.benchmarks.development325.run import ARMS, BLOCKS, canonical, digest
from docs.benchmarks.development325.run import events as filter_events

HERE = Path(__file__).resolve().parent
SOURCES = (
    *protocol.SOURCES,
    "docs/benchmarks/development313/run.py",
    "docs/benchmarks/development327/run.py",
    "docs/benchmarks/development327/METHOD.md",
    ".github/workflows/ccd-arithmetic.yml",
    "src/rastropy/_ccd_arithmetic.py",
    "src/rastropy/_uncertainty.py",
    "rust/src/uncertainty.rs",
    "rust/src/ccd_arithmetic.rs",
)


def batches(tier):
    if tier == "guide":
        return {"reduction": 3}
    n = {"medium": 5, "large": 3, "super": 1}[tier]
    return dict(multiply=n, subtract=n, copy=n, calibrate=n)


def events(case, arm="current"):
    if case == "reduction" and arm in ("current", "previous"):
        return filter_events(case)
    return {}


def route(case, arm):
    if arm in ("stock", "control"):
        return None
    # Whole operations, uncertainty results, copies, standalone propagations, declines.
    if case == "reduction":
        return [14, 8, 15, 0, 0] if arm == "current" else [0, 0, 0, 8, 0]
    n = {"copy": 0, "calibrate": 2}.get(case, 1)
    if arm == "previous":
        return [0, 0, 0, n, 0]
    return [n, n, int(case == "copy"), 0, 0]


def worker(out, tier, file, arm):
    import astropy
    import astroscrappy
    import ccdproc
    import numpy as np
    import scipy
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
        source, gain, model = prepare(image)
        require(np.isnan(source.uncertainty.array).sum() == MISSING[tier], "missing values")

        def frame_hash():
            state = c._Outputs()
            state.frame("source", source)
            state.frame("model", model)
            return {k: digest(v) for k, v in state.finish().items()}

        initial = frame_hash()

    detector = astroscrappy.astroscrappy
    scoped = arm in ("previous", "current")
    so = None
    if scoped:
        import rastropy as r
        from rastropy import _native

        binary = Path(_native.__file__).resolve()
        require(binary.parent == ROOT / "src/rastropy", "wrong installation")
        require(_native.build_info()["profile"] == "release", "use optimized builds")
        require(hasattr(_native, "ccd_arithmetic"), "wrong build")
        so = sha(binary)
    methods = ["_propagate_" + op for op in ("add", "subtract", "multiply", "divide")]

    def bindings():
        return [
            *(vars(CCDData)[op] for op in ("copy", "add", "subtract", "multiply", "divide")),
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
                                if tier == "guide":
                                    cp = stack.enter_context(r.accelerate_ccdproc())
                                ua = stack.enter_context(
                                    r.accelerate_uncertainties(ccd_arithmetic=arm == "current")
                                )
                            if tier == "guide":
                                values = c._guide_run(blocks)
                            elif case == "multiply":
                                filtered = source.multiply(gain)
                            elif case == "subtract":
                                filtered = source.subtract(model)
                            elif case == "copy":
                                filtered = source.copy()
                            else:
                                filtered = source.subtract(model).multiply(gain)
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
                actual = None
                if scoped:
                    require(ua.restored, "uncertainty scope")
                    actual = [ua.arithmetic, ua.propagated, ua.copies, ua.accepted, ua.declined]
                    require(actual == route(case, arm), f"unexpected {case} route {actual}")
                    if tier == "guide":
                        require(
                            cp.restored and cp.spatial_medians == cp.deviations == 1,
                            "guide dispatch",
                        )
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
                        route=actual,
                    )
                )
            record[case] = dict(samples=samples, evidence=evidence)
        gc.collect()
        trim(0)
        print(json.dumps(record, allow_nan=False), flush=True)


if __name__ == "__main__":
    args = (Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]).resolve())
    require(args[1] in BLOCKS, "unknown tier")
    if len(sys.argv) == 5:
        require(sys.argv[4] in ARMS, "unknown arm")
        worker(*args, sys.argv[4])
    else:
        # Reuse the balanced controller unchanged. Only the worker path,
        # source manifest and expected current dispatch differ. The four
        # measured processes start fresh interpreters without these patches.
        with patch.multiple(protocol, HERE=HERE, SOURCES=SOURCES, events=events):
            protocol.run(*args)
