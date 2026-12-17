"""Quantify stock-to-stock differences on one host under two NumPy dispatch settings."""

import gc
import os
import platform
import sys
import warnings
from contextlib import nullcontext
from importlib.metadata import version
from pathlib import Path

import numpy as np
from numpy._core import _multiarray_umath as umath
from run import bindings, measure, observe, smooth
from study import CASES, MODES, SIZES, VERSIONS, digest, encode, hits, input_file, manifest

import rastropy as rt
from docs.benchmarks.development275.schedule import host, require, sha
from rastropy import _native, _quadrature


def evaluate(task, path, mode, scoped):
    original = bindings()
    gc.collect()
    with (
        warnings.catch_warnings(record=True) as seen,
        rt.capture_dispatch() as trace,
        rt.accelerate_gaussian_integration() if scoped else nullcontext(),
    ):
        warnings.simplefilter("always")
        out = measure(path, SIZES[task], mode) if task in SIZES else smooth(path, task, mode)
        obs, _ = observe(task, out)
    counts = {"|".join(k): n for k, n in trace.items()}
    require(
        counts == (hits(task, 0, "current") if scoped and mode == "integrate" else {}), "dispatch"
    )
    require(not seen and bindings() == original, "warnings or restoration")
    obs["warnings"] = []
    return obs, out, counts


def products(task, out):
    if task in SIZES:
        table, _, stars, injected = out
        return {
            "sources": stars,
            "injected": injected,
            **{k: np.asarray(table[k]) for k in table.colnames},
        }
    return {"kernel": out[1], "result": out[2]}


def compare(directory, key, array, first):
    filename = directory / (key + ".npy")
    if first:
        np.save(filename, array, allow_pickle=False)
        return None
    ref = np.load(filename, mmap_mode="r", allow_pickle=False)
    require(ref.shape == array.shape and ref.dtype == array.dtype, "cross-run layout")
    diff = np.abs(array - ref)
    return dict(
        count=int(diff.size),
        changed=int(np.count_nonzero(diff)),
        maximum=float(diff.max()),
        mean=float(diff.mean()),
        scale=float(np.max(np.abs(ref))),
    )


def run(folder, setting):
    first = setting == "default"
    expected = "" if first else "X86_V4"
    require(
        setting in ("default", "reduced")
        and os.environ.get("NPY_DISABLE_CPU_FEATURES", "") == expected,
        "CPU setting",
    )
    versions = [
        platform.python_version(),
        *(version(n) for n in ("astropy", "numpy", "scipy", "photutils")),
    ]
    require(
        versions == VERSIONS
        and _quadrature._SUPPORTED
        and _native.build_info()["profile"] == "release",
        "runtime",
    )
    profiles = {
        k: umath.__cpu_targets_info__[k]["dd"]["current"]
        for k in ("exp", "sin", "cos")
        if "dd" in umath.__cpu_targets_info__.get(k, {})
    }
    data = dict(
        host=host(),
        sources=manifest(),
        check=sha(Path(__file__)),
        launcher=sha(Path(__file__).with_name("compare.sh")),
        native=sha(Path(_native.__file__)),
        versions=versions,
        disabled=expected,
        targets=profiles,
        cases={},
    )
    for task in CASES:
        name, checksum = input_file(task)
        path = folder / name
        require(sha(path) == checksum, "input")
        results = data["cases"][task] = {}
        for mode in MODES:
            ref, out, _ = evaluate(task, path, mode, False)
            candidate, _, calls = evaluate(task, path, mode, True)
            require(ref == candidate, f"within-setting mismatch {task} {mode}")
            fields = products(task, out)
            deltas = {
                k: compare(folder, task + "-" + mode + "-" + k, a, first) for k, a in fields.items()
            }
            results[mode] = dict(
                observation=digest(ref),
                candidate=digest(candidate),
                dispatch=calls,
                differences=None if first else deltas,
            )
            print(setting, task, mode, profiles, digest(ref), flush=True)
            del out, fields, _
        require(sha(path) == checksum, "input drift")
    require(host() == data["host"] and manifest() == data["sources"], "drift")
    (folder / (setting + ".json")).write_bytes(encode(data) + b"\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
