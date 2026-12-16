"""Unscored notebook replays retaining raw log probabilities for comparison."""

import base64
import gzip
import importlib.metadata
import os
import sys
from pathlib import Path

import numpy as np
from protocol import WRAPPERS, dispatch, prior, require, sha
from worker import notebook, replay

from docs.benchmarks.development275.schedule import host


def capture(path, arm):
    # The observer runs after drawing, the scope exit and the final clocks.
    # Keep the ordinary observation and an exact copy of the vector it hashed.
    values = []
    observe = replay.observe

    def keep(ns, failure):
        result = observe(ns, failure)
        values.append(ns["log_prob_cosmo"].tobytes(order="C"))
        return result

    replay.observe = keep
    try:
        row = notebook(path, arm, True)
    finally:
        replay.observe = observe
    (raw,) = values
    require(row["restored"] and row["calls"] == dispatch("lens", 17940, arm), "routing")
    require(len(raw) == 80000 and replay.sha(raw) == row["result"]["logp"]["sha256_c"], "logp")
    return row, raw


def run(folder, arm, tag):
    require(arm in ("stock", "current") and "rastropy" not in sys.modules, "isolation")
    meta = host()
    cpu = np._core._multiarray_umath
    features = [k for k in cpu.__cpu_dispatch__ if cpu.__cpu_features__.get(k, False)]
    build = None
    if arm == "current":
        from rastropy import _native

        native = Path(_native.__file__)
        require(_native.build_info()["profile"] == "release", "release build")
        build = dict(native=sha(native), wrappers={k: sha(native.with_name(k)) for k in WRAPPERS})
    row, raw = capture(folder / "lens.ipynb", arm)
    require(("rastropy" in sys.modules) == (arm == "current"), "isolation after replay")
    record = dict(
        arm=arm,
        tag=tag,
        host=meta,
        features=features,
        disabled=os.environ.get("NPY_DISABLE_CPU_FEATURES", ""),
        versions={p: importlib.metadata.version(p) for p in replay.PACKAGES},
        build=build,
        notebook=prior.NOTEBOOK,
        source=sha(Path(__file__)),
        measurement=row["result"],
        trace=row["trace"],
        calls=row["calls"],
        array=base64.b64encode(raw).decode(),
    )
    payload = prior.canonical(record) + b"\n"
    (folder / f"{tag}.json").write_bytes(payload)
    print("LOGP_ARRAY", tag, record["host"]["model"], features, row["result"]["logp"]["sha256_c"])
    print("LOGP_HASH", tag, replay.sha(payload))
    packed = base64.b64encode(gzip.compress(payload, mtime=0)).decode()
    for start in range(0, len(packed), 900):
        print("LOGP_CHUNK", tag, start // 900, packed[start : start + 900])


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
