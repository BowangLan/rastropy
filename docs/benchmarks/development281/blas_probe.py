"""Unscored factorial replay of the stock notebook on Linux x86-64.

A fresh interpreter initializes each OpenBLAS independently. Only import
numerical packages once the corresponding environment variables are set.
"""

import base64
import ctypes
import gzip
import hashlib
import itertools
import json
import os
import subprocess
import sys
import sysconfig
from pathlib import Path

HERE = Path(__file__).resolve().parent
SELF = Path(__file__).resolve()
FLAGS = ("X86_V4", "AVX512_ICL", "AVX512_SPR")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")).encode() + b"\n"


def library(package):
    # Require a loaded library. Do not inadvertently initialize it here.
    (path,) = Path(sysconfig.get_path("platlib")).glob(package + ".libs/*openblas*.so")
    lib = ctypes.CDLL(str(path), mode=os.RTLD_NOLOAD)
    symbol = "scipy_openblas_get_corename" + ("64_" if package == "numpy" else "")
    func = getattr(lib, symbol)
    func.restype = ctypes.c_char_p
    func.argtypes = []
    return dict(core=func().decode("ascii"), library=sha(path.read_bytes()))


def select(limit):
    if limit:
        os.environ["OPENBLAS_CORETYPE"] = "Haswell"
    else:
        os.environ.pop("OPENBLAS_CORETYPE", None)


def initialize(limit_numpy, limit_scipy):
    require("numpy" not in sys.modules and "scipy" not in sys.modules, "late initialization")
    select(limit_numpy)
    import numpy as np

    cpu = np._core._multiarray_umath
    require(cpu.__cpu_features__.get("X86_V3"), "requires x86-64-v3")
    features = [k for k in cpu.__cpu_dispatch__ if cpu.__cpu_features__.get(k, False)]
    first = library("numpy")
    require("scipy" not in sys.modules, "early SciPy import")
    select(limit_scipy)
    import scipy.linalg  # noqa: F401

    second = library("scipy")
    select(False)
    require(first == library("numpy"), "NumPy core changed during SciPy import")
    for actual, limit in ((first, limit_numpy), (second, limit_scipy)):
        require(not limit or actual["core"] == "Haswell", "requested core unavailable")
    return dict(numpy=first, scipy=second, features=features)


def run(folder, tag):
    info = initialize(tag[0] == "1", tag[1] == "1")
    if tag == "detect":
        print(json.dumps(info))
        return
    import importlib.metadata

    from recover import capture, prior, replay

    from docs.benchmarks.development275.schedule import host

    require("rastropy" not in sys.modules, "stock process")
    row, vector = capture(folder / "lens.ipynb", "stock")
    require("rastropy" not in sys.modules and row["calls"] == {}, "stock replay")
    for pkg in ("numpy", "scipy"):
        require(info[pkg] == library(pkg), "core changed during replay")

    reference = json.loads((HERE / "lens.json").read_bytes())
    stock = reference["rounds"][0]["entries"]["stock"]["rows"]["notebook"]
    result = json.loads(canonical(row["result"]))
    key = result["logp"]["sha256_c"]
    require(sha(vector) == key and len(vector) == 80000, "vector integrity")
    stock["result"]["logp"]["sha256_c"] = key
    require(result == stock["result"] and row["trace"] == stock["trace"], "other output changed")
    record = dict(
        tag=tag,
        info=info,
        host=host(),
        disabled=os.environ.get("NPY_DISABLE_CPU_FEATURES", ""),
        notebook=prior.NOTEBOOK,
        source=sha(SELF.read_bytes()),
        versions={p: importlib.metadata.version(p) for p in replay.PACKAGES},
        result=sha(canonical(result)),
        trace=row["trace"],
        logp=key,
    )
    (folder / f"{tag}.json").write_bytes(canonical(record))
    (folder / f"{tag}.bin").write_bytes(vector)
    print("BLAS_RESULT", tag, info["numpy"]["core"], info["scipy"]["core"], info["features"], key)


def sweep(folder):
    for key in ("OPENBLAS_CORETYPE", "NPY_DISABLE_CPU_FEATURES"):
        require(key not in os.environ, "unexpected environment override")
    command = [sys.executable, "-sB", str(SELF), str(folder)]
    baseline = json.loads(subprocess.check_output([*command, "detect"]))
    disable = ",".join(f for f in baseline["features"] if f in FLAGS)
    options = ["0" if baseline[pkg]["core"] == "Haswell" else "01" for pkg in ("numpy", "scipy")]
    options.append("01" if disable else "0")
    vectors = json.loads((HERE / "replays.json").read_bytes())["vectors"]
    records = {}
    unseen = {}
    print("BLAS_BASELINE", baseline, flush=True)
    for choice in itertools.product(*options):
        tag = "".join(choice)
        env = os.environ.copy()
        if choice[2] == "1":
            env["NPY_DISABLE_CPU_FEATURES"] = disable
        subprocess.run([*command, tag], check=True, env=env)
        r = json.loads((folder / f"{tag}.json").read_bytes())
        records[tag] = r
        for pkg, limit in zip(("numpy", "scipy"), choice[:2], strict=True):
            expected = baseline[pkg].copy()
            if limit == "1":
                expected["core"] = "Haswell"
            require(r["info"][pkg] == expected, "unexpected library or core")
        features = baseline["features"] if choice[2] == "0" else ["X86_V3"]
        require(r["info"]["features"] == features, "unexpected dispatch")
        vector = (folder / f"{tag}.bin").read_bytes()
        require(sha(vector) == r["logp"], "vector changed")
        encoded = base64.b64encode(vector).decode()
        if r["logp"] in vectors:
            require(vectors[r["logp"]] == encoded, "archived bytes")
        else:
            unseen[r["logp"]] = encoded

    raw = canonical(dict(records=records, unseen=unseen))
    (folder / "sweep.json").write_bytes(raw)
    print("BLAS_HASH", sha(raw))
    payload = base64.b64encode(gzip.compress(raw, mtime=0)).decode()
    for i in range(0, len(payload), 900):
        print("BLAS_CHUNK", i // 900, payload[i : i + 900])


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    if len(sys.argv) == 2:
        sweep(folder)
    else:
        run(folder, sys.argv[2])
