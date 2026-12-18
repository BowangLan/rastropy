"""Compare CCDProc cosmic ray cleaning and the full guide in isolated warm processes."""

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
from docs.benchmarks.development325 import run as protocol
from docs.benchmarks.development325.run import ARMS, BLOCKS, canonical, digest

HERE = Path(__file__).resolve().parent
SOURCES = (
    *protocol.SOURCES,
    "docs/benchmarks/development326/run.py",
    "docs/benchmarks/development326/METHOD.md",
    "src/rastropy/_lacosmic.py",
    "rust/src/lacosmic.rs",
)


def batches(tier):
    return {"reduction": 3} if tier == "guide" else {"clean": 1}


def events(case, arm="current"):
    if arm == "current":
        return {"astroscrappy.detect_cosmics|rust|tiled detector": 1}
    if arm == "previous":
        return protocol.events(case)
    return {}


def route(case, arm):
    if arm in ("stock", "control"):
        return None
    if arm == "previous":
        return [0, 0, 5 if case == "reduction" else 17]
    return [1, 1 if case == "reduction" else 4, 0]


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
    detector = astroscrappy.astroscrappy
    scoped = arm in ("previous", "current")
    so = None
    if scoped:
        import rastropy as r
        from rastropy import _native

        binary = Path(_native.__file__).resolve()
        require(binary.parent == ROOT / "src/rastropy", "wrong installation")
        require(_native.build_info()["profile"] == "release", "use optimized builds")
        require(hasattr(_native, "lacosmic"), "wrong build")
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
                                    r.accelerate_ccdproc(fused_lacosmic=arm == "current")
                                )
                                if tier == "guide":
                                    ua = stack.enter_context(r.accelerate_uncertainties())
                            if tier == "guide":
                                values = c._guide_run(blocks)
                            else:
                                filtered = ccdproc.cosmicray_lacosmic(
                                    source, sigclip=5, gain=1.1, readnoise=5.0
                                )
                        wall = time.perf_counter_ns() - start
                        cpu = time.process_time_ns() - cpu
                if case != "reduction":
                    products = c._Outputs()
                    require(type(filtered) is CCDData and filtered.mask.dtype == bool, "product")
                    require(not np.shares_memory(filtered.data, image), "alias")
                    products.frame(case, filtered)
                    products.meta["flags"] = int(filtered.mask.sum())
                    require(products.meta["flags"] > 0, "no detections")
                    values = products.finish()
                    del products, filtered
                    require(not image.flags.writeable and digest(image) == input_hash, "image")
                    require(
                        source.mask is None and not source.meta,
                        "inputs",
                    )
                require(bindings() == original, "changed binding")
                actual = None
                if scoped:
                    require(cp.restored, "scope")
                    actual = [cp.detectors, cp.detector_iterations, cp.separable_medians]
                    require(actual == route(case, arm), "wrong detector route")
                    if trace:
                        detector_calls = {
                            "|".join(k): v
                            for k, v in calls.items()
                            if k[0].startswith("astroscrappy.")
                        }
                        require(detector_calls == events(case, arm), "detector dispatch")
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
