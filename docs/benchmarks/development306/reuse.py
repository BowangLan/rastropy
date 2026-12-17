"""Exploratory single-process scope lifetime comparison on the medium observation."""

import argparse
import gc
import io
import json
import logging
import time
import warnings
from contextlib import ExitStack
from pathlib import Path
from statistics import median

import numpy as np
from analysis import ci, read
from run import HERE, canonical, digest

from benchmarks import ccd_reduction as c
from docs.benchmarks.development275.schedule import ENV, host, orders, require, sha
from docs.benchmarks.development284.analysis import estimates

ARMS = ("stock", "control", "each", "batch")
COUNT = 8
PAIRS = (("stock", "each"), ("stock", "batch"), ("each", "batch"), ("stock", "control"))


def measure(frame):
    import astropy
    import ccdproc as cp
    import scipy
    from astropy import units as u
    from astropy.nddata import CCDData

    import rastropy
    from rastropy import _native

    logging.getLogger().addHandler(logging.NullHandler())
    a = c._frame_input("medium", frame)
    ref = read("medium")
    proc = ref["processes"]["stock"]
    for mod in (astropy, cp, scipy, np):
        require(proc["versions"][mod.__name__] == mod.__version__, "version")
    source = CCDData(a, unit=u.adu, meta={"INSTRUME": "LFC"})
    binary = sha(Path(_native.__file__))
    funcs = (cp.create_deviation, cp.cosmicray_median)
    data = dict(
        host=host(),
        binary=binary,
        file=sha(frame),
        input=digest(a),
        script=sha(Path(__file__)),
        count=COUNT,
        samples=[],
    )
    require(data["input"] == proc["input"] and data["file"] == proc["source"], "source")

    def visit(arm):
        gc.collect()
        products = []
        scopes = []
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            start = time.perf_counter_ns()
            with ExitStack() as block:
                if arm == "batch":
                    scopes.append(block.enter_context(rastropy.accelerate_ccdproc()))
                    block.enter_context(rastropy.accelerate_uncertainties())
                for _ in range(COUNT):
                    with ExitStack() as single:
                        if arm == "each":
                            scopes.append(single.enter_context(rastropy.accelerate_ccdproc()))
                            single.enter_context(rastropy.accelerate_uncertainties())
                        products.append(
                            cp.create_deviation(
                                source, gain=1.1 * u.electron / u.adu, readnoise=5 * u.electron
                            )
                        )
            wall = time.perf_counter_ns() - start
        require(
            not seen
            and digest(a) == data["input"]
            and source.meta == {"INSTRUME": "LFC"}
            and source.uncertainty is None
            and not a.flags.writeable,
            "input or warning",
        )
        require(
            (cp.create_deviation, cp.cosmicray_median) == funcs and all(s.restored for s in scopes),
            "bindings",
        )
        for output in products:
            obs = c._Outputs()
            obs.frame("noise", output)
            hashes = {}
            for k, v in obs.finish().items():
                buffer = io.BytesIO()
                np.save(buffer, v, allow_pickle=False)
                hashes[k] = digest(buffer.getbuffer())
            require(hashes == ref["gate"]["noise"]["arrays"], "stock agreement")
        return dict(
            wall=wall,
            deviations=[s.deviations for s in scopes],
            checked=len(products),
            output=digest(canonical(hashes)),
        )

    data["warmup"] = {arm: visit(arm) for arm in ARMS}
    for order in orders(ARMS, 8):
        data["samples"].append(dict(order=order, arms={arm: visit(arm) for arm in order}))
    require(data["host"] == host(), "drift")
    return data


def check(doc, published):
    ref = read("medium")
    require(doc["script"] == sha(Path(__file__)) and doc["count"] == COUNT, "configuration")
    require(doc["host"]["environment"] == ENV and len(doc["host"]["cpus"]) == 1, "environment")
    require(doc["file"] == c.LFC and doc["input"] == ref["processes"]["stock"]["input"], "detector")
    if published:
        guide = read("guide")
        require(doc["binary"] == guide["processes"]["current"]["binary"], "public wheel")
        require(doc["host"]["revision"] == guide["host"]["revision"], "checkout")
    require([v["order"] for v in doc["samples"]] == orders(ARMS, 8), "order")
    token = digest(canonical(ref["gate"]["noise"]["arrays"]))
    for visit in [doc["warmup"], *(v["arms"] for v in doc["samples"])]:
        require(visit.keys() == set(ARMS), "arms")
        for arm, row in visit.items():
            require(
                row["wall"] > 0 and row["output"] == token and row["checked"] == COUNT,
                "observation",
            )
            require(
                row["deviations"] == {"each": [1] * COUNT, "batch": [COUNT]}.get(arm, []), "route"
            )
    values = {arm: [v["arms"][arm]["wall"] / COUNT for v in doc["samples"]] for arm in ARMS}
    print("Milliseconds per frame", {a: round(median(v) / 1e6, 3) for a, v in values.items()})
    for (a, b), p in zip(PAIRS, estimates(values, PAIRS), strict=True):
        print(a, b, ci(p))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--measure", nargs=2, type=Path, metavar=("FITS", "DESTINATION"))
    args = parser.parse_args()
    if args.measure:
        frame, out = args.measure
        result = measure(frame)
        check(result, False)
        with out.open("xb") as fp:
            fp.write(canonical(result) + b"\n")
    else:
        check(json.loads((HERE / "reuse.json").read_bytes()), True)
