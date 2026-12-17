"""Verify clock pairing, outputs, source and input identity for the TESS archive."""

import argparse
import hashlib
import json
import re
import subprocess
from copy import deepcopy
from pathlib import Path

from study import (
    CUTOUTS,
    HERE,
    PIPELINES,
    SIZES,
    STATIC,
    TASKS,
    VERSIONS,
    digest,
    expected,
    inputs,
    orders,
    sources,
)

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha

REVISION = "b50feb058d25cb9d673d7dd9271ec47f4a42ceb9"
LOCAL = "4c49f8c6756b7f22823ea91df5c9cf55a299ebec887d4d7545c5550bd15a37b3"


def read(p):
    return json.loads(p.read_bytes())


def hashed(h):
    return type(h) is str and bool(re.fullmatch("[a-f0-9]{64}", h))


def load():
    pins = read(HERE / "pins.json")
    require(set(pins) == set(TASKS), "archive list")
    results = {}
    for t, h in pins.items():
        path = HERE / (t + ".json")
        require(sha(path) == h, "archive " + t)
        results[t] = read(path)
    return results


def verify_item(t, d, probes):
    require(t == d["task"] and d["complete"] is True and d["versions"] == VERSIONS, "identity")
    require(d["inputs"] == inputs(t) and len(d["inputs"]) == PIPELINES.get(t, 1), "files")
    host = d["host"]
    require(
        host["environment"] == ENV
        and host["revision"] == REVISION
        and host["model"]
        and host["platform"]
        and host["python"] == VERSIONS[0]
        and len(host["cpus"]) == 1
        and type(host["cpus"][0]) is int
        and host["cpus"][0] >= 0
        and host["schedule"] == sha(HERE.parent / "development275/schedule.py")
        and hashed(d["native"]),
        "runtime",
    )
    require(d["reference"] == probes[t], "independent preflight")
    if t in PIPELINES:
        require(d["prepared"] == [], "pipeline setup")
    else:
        n = SIZES[t] if t in SIZES else CUTOUTS[t]
        a, x, y = d["prepared"]
        require(
            a["shape"] == [2048, 2048]
            and a["finite"] == 2048**2
            and a["dtype"] == "<f8"
            and a["flags"] == 1285
            and a["strides"] == [16384, 8]
            and a["sha256"] == "d2b2906d676283aec6902e45009f0d49b756d2ea4b89baffb96a8433b062c4d7",
            "background subtracted image",
        )
        for q in (x, y):
            require(
                q["shape"] == [n]
                and q["flags"] == 1287
                and q["strides"] == [8]
                and q["finite"] == n
                and q["dtype"] == "<f8"
                and hashed(q["sha256"]),
                "coordinates",
            )
    target = digest(d["reference"])
    used = set()
    for i, (group, order) in enumerate(zip(d["rounds"], orders(t), strict=True)):
        require(
            group["order"] == order and group["index"] == i and set(group["samples"]) == set(order),
            "schedule",
        )
        for arm, visit in group["samples"].items():
            require(
                visit["restored"] is True
                and visit["warnings"] == []
                and visit["observed"] == target,
                "outputs and bindings",
            )
            require(
                visit["calls"] == (expected(t) if i == 0 and arm == "current" else {}), "dispatch"
            )
            require(
                all(type(visit[k]) is int and visit[k] > 0 for k in ("wall", "cpu", "rss_kib")),
                "timer",
            )
            clocks = visit["wall"], visit["cpu"]
            require(clocks not in used, "duplicate")
            used.add(clocks)


def local():
    p = HERE / "local.json"
    require(sha(p) == LOCAL, "local archive")
    return read(p)


def verify(data, git=False):
    require(set(data) == set(TASKS), "complete jobs")
    src = data["medium"]["sources"]
    current = sources()
    require(set(src) == set(current) and all(map(hashed, src.values())), "manifest")
    for f in STATIC:
        require(current[f] == src[f], "protocol drift " + f)
    if git:
        for f, h in src.items():
            payload = subprocess.check_output(["git", "show", REVISION + ":" + f], cwd=ROOT)
            require(hashlib.sha256(payload).hexdigest() == h, "measured file " + f)
    probes = local()
    for t, d in data.items():
        verify_item(t, d, probes)
        require(d["sources"] == src, "mixed source")
    for k in ("prepared", "reference"):
        require(data["astropy"][k] == data["photutils"][k], "cutouts " + k)
    ref = data["exposure"]["reference"]
    require(ref[1] == data["series"]["reference"][1], "positions")
    require(ref[2]["sha256"] == data["super"]["reference"][2]["sha256"], "whole vs prepared")
    return sum(len(g["samples"]) for d in data.values() for g in d["rounds"])


def negative(data):
    sample = ("rounds", 2, "samples", "current")
    edits = [
        (("task",), "super"),
        (("complete",), False),
        (("versions",), []),
        (("native",), "missing"),
        (("host", "revision"), ""),
        (("host", "cpus"), [1, 2]),
        (("host", "environment"), {}),
        (("inputs",), {}),
        (("prepared",), [None]),
        (("reference", 1, "shape"), [0]),
        (("reference", 2, "sha256"), "0" * 64),
        (("rounds", 0, "samples", "current", "calls"), {}),
        (("rounds", 1, "order"), []),
        (("rounds", 1, "index"), 2),
        ((*sample, "restored"), False),
        ((*sample, "observed"), "a" * 64),
        ((*sample, "warnings"), ["warning"]),
        ((*sample, "calls"), {"extra": 1}),
        ((*sample, "wall"), 0),
        ((*sample, "cpu"), -1),
        ((*sample, "rss_kib"), "1"),
    ]
    for keys, v in edits:
        bad = deepcopy(data["series"])
        x = bad
        for k in keys[:-1]:
            x = x[k]
        x[keys[-1]] = v
        try:
            verify_item("series", bad, local())
        except ValueError:
            continue
        raise AssertionError(keys)
    print(len(edits), "altered measurement records rejected")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--git", action="store_true")
    p.add_argument("--repeat", type=Path)
    args = p.parse_args()
    data = load()
    print(verify(data, args.git), "visits checked")
    negative(data)
    if args.repeat:
        replay = {t: read(args.repeat / t / "run.json") for t in TASKS}
        print(verify(replay, args.git), "repeat visits checked")
        require(data["medium"]["sources"] == replay["medium"]["sources"], "repeat source")
        from report import calculate

        print(json.dumps(calculate(replay), indent=2, allow_nan=False))
