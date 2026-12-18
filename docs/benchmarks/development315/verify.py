"""Validate the recorded designs, measurements and cross-host reconstruction."""

import argparse
import hashlib
import re
import subprocess
from copy import deepcopy
from pathlib import Path

import numpy as np
from analysis import CAMPAIGNS, read
from run import ARMS, FILES, HERE, INPUT, TIERS

from docs.benchmarks.development275.schedule import ENV, ROOT, orders, require, sha

ROUTE = "convolution.convolve_fft|rust|reused spectrum and weights"
COLD = "convolution.convolve_fft|astropy|prepare"
VERSIONS = {"numpy": "2.5.5", "astropy": "7.2.4", "scipy": "1.18.1", "spectral-cube": "0.7.0"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def valid_sha(value):
    return isinstance(value, str) and bool(re.fullmatch("[0-9a-f]{64}", value))


def check(doc, tier, revision, ref):
    h = doc["host"]
    require(doc["complete"] is True and doc["tier"] == tier and doc["input"] == INPUT, "run")
    require(
        h["environment"] == ENV
        and len(h["cpus"]) == 1
        and h["python"] == "3.12.16"
        and h["revision"] == revision
        and h["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"),
        "environment",
    )
    require(
        doc["source"].keys() == set(FILES) and all(map(valid_sha, doc["source"].values())), "inputs"
    )
    require(valid_sha(doc["wheel"]) and doc["reference"] == ref, "output")
    procs = doc["processes"]
    require(set(procs) == set(ARMS) and len({p["pid"] for p in procs.values()}) == 4, "processes")
    for name, v in procs.items():
        require(v["arm"] == name and v["versions"] == VERSIONS and v["cpu"] == h["cpus"], "worker")
        require(valid_sha(v["binary"]) if name == "current" else v["binary"] is None, "isolation")
    plan = [list(ARMS), *orders(ARMS, 3)]
    require(len(doc["rounds"]) == len(plan), "visits")
    for i, (r, order) in enumerate(zip(doc["rounds"], plan, strict=True)):
        require(r["index"] == i and r["order"] == order and set(r["samples"]) == set(ARMS), "order")
        for a, m in r["samples"].items():
            require(set(m) == {"wall", "cpu", "peak", "calls"}, "metrics")
            values = [m[k] for k in ("cpu", "wall", "peak")]
            require(all(type(v) is int and v > 0 for v in values), "clock")
            expected = {COLD: 1, ROUTE: ref["planes"] - 1} if i == 0 and a == "current" else {}
            require(m["calls"] == expected, "trace")


def corrupt(doc, *args):
    for path, value in [
        (("complete",), False),
        (("host", "cpus"), [0, 1]),
        (("input",), None),
        (("processes", "control", "binary"), "0" * 64),
        (("processes", "current", "binary"), None),
        (("rounds", 1, "samples", "current", "wall"), -1),
        (("rounds", 0, "samples", "current", "calls"), {}),
        (("rounds", 4, "order"), []),
        (("rounds", 12, "samples", "numpy", "cpu"), 0),
        (("reference", "file"), "0" * 64),
        (("reference", "mask"), "0" * 64),
        (("reference", "warnings"), ["new warning"]),
    ]:
        damaged = deepcopy(doc)
        target = damaged
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        try:
            check(damaged, *args)
        except ValueError:
            continue
        raise ValueError(f"Accepted modified record at {path}")


def reconstruct(path, local, other):
    from astropy.io import fits

    raw = path.read_bytes()
    a = fits.getdata(path).copy()
    require(a.shape == (450, 150, 150) and a.dtype.str == ">f4", "cube")
    offset = raw.index(a.tobytes())
    reverse = digest(raw) == other["file"]
    for data in ("original", "changed"):
        expected = other if reverse else local
        product = raw[:offset] + a.tobytes() + raw[offset + a.nbytes :]
        require(digest(product) == expected["file"], "all FITS bytes")
        if reverse:
            for tier, n in TIERS.items():
                i = (450 - n) // 2
                require(digest(a[i : i + n].tobytes()) == other["arrays"][tier], "cut")
        else:
            raw_words = a.view(">u4").reshape(-1, 1500)
            totals, moments = np.array(local["sums"]).T
            require(
                np.array_equal(raw_words.sum(axis=1, dtype="i8"), totals)
                and np.array_equal(raw_words @ np.arange(1500, dtype="i8"), moments)
                and digest(a.tobytes()) == local["data"],
                "local pixels",
            )
        if data == "original":
            words = a.view(">u4")
            for z, y, x, b, c in other["changes"]:
                require(words[z, y, x] == (c if reverse else b), "changed value")
                words[z, y, x] = b if reverse else c
            reverse = not reverse
    print("Reconstructed both full FITS files and all hosted data cuts")


def main():
    arg = argparse.ArgumentParser()
    arg.add_argument("--git", action="store_true")
    arg.add_argument("--file", type=Path)
    opts = arg.parse_args()
    pins = read("pins.json")
    files = {p + k + ".json" for _, p, _, _ in CAMPAIGNS for k in TIERS}
    files.update({"audit.json", "stock-local.json", "hosted.json", "upstream.json"})
    require(files == pins.keys() and all(sha(HERE / f) == v for f, v in pins.items()), "archive")
    up = read("upstream.json")
    require(
        up["counts"] == {"passed": 731}
        and up["phases"] == 2193
        and up["dispatch"] == {COLD: 37, ROUTE: 1},
        "installed tests",
    )
    audit = read("audit.json")
    local = read("stock-local.json")
    other = read("hosted.json")
    require(
        audit["output"] == local["file"]
        and audit["source"] == other["source"] == INPUT
        and audit["routes"] == {COLD: 1, ROUTE: 380},
        "replay",
    )
    require(
        other["local"] == sha(HERE / "stock-local.json")
        and other["script"] == sha(HERE / "reference.py"),
        "comparison sources",
    )
    require(
        len(other["changes"]) == 4 and all(abs(b - c) == 1 for _, _, _, b, c in other["changes"]),
        "adjacent float32 values",
    )
    if opts.file:
        reconstruct(opts.file, local, other)
    for _, prefix, rev, _ in CAMPAIGNS:
        sources = read(prefix + "medium.json")["source"]
        for path, h in sources.items():
            if path.startswith("docs/") or path.startswith("examples/"):
                require(sha(ROOT / path) == h, path)
            if opts.git:
                blob = subprocess.check_output(["git", "show", f"{rev}:{path}"], cwd=ROOT)
                require(digest(blob) == h, path)
        for tier, n in TIERS.items():
            doc = read(prefix + tier + ".json")
            ref = doc["reference"]
            planes = min(n, 381)
            require(
                ref["shape"] == [n, 150, 150]
                and ref["planes"] == planes
                and ref["valid"] == planes * 22500
                and ref["units"] == ["K", "m / s"]
                and ref["dtype"] == ">f4"
                and ref["strides"] == [90000, 600, 4]
                and ref["warnings"] == []
                and doc["source"] == sources,
                "science",
            )
            for key in ("mask", "wcs", "size", "valid"):
                require(
                    ref[key] == read("initial/" + tier + ".json")["reference"][key],
                    "same selection",
                )
            target = local if tier == "super" and not prefix else other
            require(
                ref["data"] == (local["data"] if target is local else other["arrays"][tier]),
                "pixels",
            )
            if tier == "super":
                require(ref["file"] == target["file"], "full product")
            else:
                require(ref == read("initial/" + tier + ".json")["reference"], "same product")
            check(doc, tier, rev, ref)
            corrupt(doc, tier, rev, ref)
    print("Verified 312 visits including 24 warmups and rejected 72 altered records")


if __name__ == "__main__":
    main()
