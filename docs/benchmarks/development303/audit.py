"""Verify clock pairing, outputs, source and input identity for the Kepler and simulated archive."""

import argparse
import hashlib
import json
import re
import subprocess
from copy import deepcopy

from construction import BUILDS, EXTRA, calls
from study import (
    CASES,
    HERE,
    SOURCE,
    STATIC,
    VERSIONS,
    digest,
    expected,
    inputs,
    orders,
)
from study import (
    TASKS as SEARCH,
)

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha

REVISION = "c38b5abb645333a6242be19ae69f70e15dea0907"
CONSTRUCTION = "5b06e3b84f0e07027c11cc87489db9669dc4fb36"
TASKS = (*SEARCH, *BUILDS)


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


def verify_item(t, d):
    build = t in BUILDS
    require(t == d["task"] and d["complete"] is True and d["versions"] == VERSIONS, "identity")
    k = ("large" if t in ("sampled", "binned") else "super") if build else t
    require(d["inputs"] == inputs(k) and len(d["inputs"]) == CASES[k][0], "files")
    host = d["host"]
    require(
        host["environment"] == ENV
        and host["revision"] == (CONSTRUCTION if build else REVISION)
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
    ref = d["reference"]
    values = d["prepared"]
    require(
        all(type(item) is dict and hashed(item.get("sha256")) for item in values),
        "prepared digests",
    )
    if build:
        n = 66388 if t in ("sampled", "binned") else (1 << 20)
        require(d["builds"] == BUILDS[t] and len(values) == 3, "construction repeats")
        require(
            ref["source"] == values[:2]
            and values[2]["unit"] == ""
            and ref["row"] == {**values[2], "unit": "None"},
            "index content",
        )
        require(all(a["shape"] == [n] for a in values), "input length")
        require((ref["width"] is not None) == (t == "binned"), "bin widths")
        require((ref["source"] == ref["ordered"]) == (t != "shuffled"), "ordering")
        route = calls(t)
    else:
        _, n, count = CASES[t]
        require(len(values) == (7 if t == "windows" else 4), "input arrays")
        require(all(a["shape"] == [n] for a in values[:3]), "index length")
        require(all(a["shape"] == [count] for a in values[3:]), "query count")
        if t == "super":
            require(ref == values[-1], "sampled labels")
        elif t == "windows":
            require(ref["shape"] == [count, 4] and ref["dtype"] == "<i8", "window summaries")
        else:
            require(ref["scale"] == "tdb" and ref["format"] == "jd", "time scale")
            require(ref["columns"] == ["time", "cadence", "sap", "corrected", "quality"], "columns")
            require(
                all(
                    a["shape"] == [count] and hashed(a["sha256"])
                    for a in ref["dates"] + ref["data"]
                ),
                "returned rows",
            )
            require(hashed(ref["ecsv"]) if t == "export" else ref["ecsv"] is None, "ECSV")
        route = expected(t)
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
            require(visit["calls"] == (route if i == 0 and arm == "current" else {}), "dispatch")
            require(
                all(type(visit[k]) is int and visit[k] > 0 for k in ("wall", "cpu", "rss_kib")),
                "timer",
            )
            clocks = visit["wall"], visit["cpu"]
            require(clocks not in used, "duplicate")
            used.add(clocks)


def verify(data, git=False):
    require(set(data) == set(TASKS), "complete jobs")
    for tasks, revision, names in (
        (SEARCH, REVISION, SOURCE),
        (tuple(BUILDS), CONSTRUCTION, (*SOURCE, *EXTRA)),
    ):
        src = data[tasks[0]]["sources"]
        require(set(src) == set(names) and all(map(hashed, src.values())), "source set")
        for f in (*STATIC, *(EXTRA[2:] if revision == CONSTRUCTION else ())):
            require(sha(ROOT / f) == src[f], "protocol drift " + f)
        if git:
            for f, h in src.items():
                raw = subprocess.check_output(["git", "show", revision + ":" + f], cwd=ROOT)
                require(hashlib.sha256(raw).hexdigest() == h, "source at revision " + f)
        for t in tasks:
            require(data[t]["sources"] == src, "mixed source")
            verify_item(t, data[t])
    large, export = data["large"], data["export"]
    require(large["prepared"] == export["prepared"], "export index")
    require(large["reference"] == {**export["reference"], "ecsv": None}, "export match")
    require(
        data["sampled"]["prepared"][:2] + [data["sampled"]["reference"]["row"]]
        == large["prepared"][:3],
        "same date and label bytes",
    )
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
        (("reference", "dates", 1, "shape"), [0]),
        (("reference", "data", 2, "sha256"), "0" * 64),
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
        bad = deepcopy(data["large"])
        x = bad
        for k in keys[:-1]:
            x = x[k]
        x[keys[-1]] = v
        try:
            verify_item("large", bad)
        except ValueError:
            continue
        raise AssertionError(keys)
    print(len(edits), "altered measurement records rejected")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--git", action="store_true")
    args = p.parse_args()
    data = load()
    print(verify(data, args.git), "visits checked")
    negative(data)
