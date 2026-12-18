"""Check archived clocks, validation observations, route counts and source commitments."""

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development296.study import ARMS, FRAMES, inputs
from docs.benchmarks.development354.analysis import read
from docs.benchmarks.development354.study import CASES, FILES, HERE, expected, schedule

REV = "1731f9faf0c07a262738eb168d9c992a2732b512"
HOST_REV = "2b03001efebce53f0f62a1f9b9abcf8c023e4943"
RUN = "50401411114"
CPU_RUN = "50402109250"
VERSIONS = dict(
    astropy="7.2.4",
    matplotlib="3.11.2",
    numpy="2.5.5",
    photutils="3.1.1",
    pillow="13.0.0",
    scipy="1.18.1",
)
AUX = (
    "stock.json",
    "current.json",
    "independent.json",
    "numpy246.json",
    "boundaries.py",
    "edges.json",
    "cpu-local.json",
    "cpu-1.json",
    "cpu-2.json",
    "compare_hosts.py",
    "independent.py",
    "upstream.py",
    "../development296/independent.py",
    "../development296/guide.json",
)


def digest(a):
    return hashlib.sha256(json.dumps(a, sort_keys=True, allow_nan=False).encode()).hexdigest()


def hash64(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


def check_host(h, rev):
    require(
        h["revision"] == rev and h["model"] and h["platform"] and h["python"] == "3.12.16", "host"
    )
    require(len(h["cpus"]) == 1 and h["cpus"][0] >= 0 and h["environment"] == ENV, "worker")
    require(h["schedule"] == sha(HERE.parent / "development275/schedule.py"), "schedule source")


def guide_checks():
    old = read("../development296/guide.json")["audit"]["stock"]["output"]
    current = read("guide.json")["output"]
    require(len(current) == 28 and current.keys() == old.keys(), "observations")
    for k, v in current.items():
        require(
            v["shape"] == old[k]["shape"]
            and v["dtype"] == old[k]["dtype"]
            and v["strides"] == [1]
            and v["writable"] is False
            and hash64(v["sha256"]),
            "descriptor",
        )
    changed = {k for k in current if current[k]["sha256"] != old[k]["sha256"]}
    require(changed == {"data", "plot_data"}, "stock changes")
    for result in (old, current):
        require(result["data"] == result["plot_data"], "same source image")
    images = {"X86_V3": old["data"]["sha256"], "X86_V4": current["data"]["sha256"]}
    for i in ("local", 1, 2):
        row = read(f"cpu-{i}.json")
        require(row["job"] == (None if i == "local" else CPU_RUN), "CPU study")
        check_host(row["host"], REV if i == "local" else HOST_REV)
        require(row["script"] == sha(HERE / "compare_hosts.py"), "source")
        for mode, v in row["runs"].items():
            target = "X86_V4" if mode == "default" and i == 2 else "X86_V3"
            require(
                v["versions"]
                == {k: VERSIONS[k] for k in ("astropy", "numpy", "scipy", "photutils")},
                "stack",
            )
            require(v["disabled"] == ("X86_V4" if mode == "reduced" else None), "setting")
            require(v["dispatch"] == dict.fromkeys(("exp", "cos", "sin"), target), "ufunc target")
            require(v["sha256"] == images[target], "stock photutils")
        require(set(row["runs"]) == {"default", "reduced"} and hash64(row["mask_sha256"]), "pair")
        require(
            (row["changed"], row["max_abs"]) == ((275, 2**-47) if i == 2 else (0, 0)),
            "changed pixels",
        )


def independent_checks():
    a, b = read("stock.json"), read("current.json")
    require(
        a.pop("hits") == {} and b.pop("hits") == {"matplotlib.Colormap|rust|bytes": 10}, "calls"
    )
    require(
        a == b
        and a["counts"] == dict(passed=484, skipped=1)
        and a["deselected"] == a["notices"] == a["returned"] == 0
        and len(a["png"]) == 6,
        "upstream",
    )
    require(
        Counter(row[2] for row in a["outcomes"]) == a["counts"]
        and digest(a["outcomes"]) == a["cases"],
        "case identities",
    )
    edges = read("edges.json")
    for name, route in (
        ("normalize", "visualization.ImageNormalize:rust:sqrt"),
        ("color", "matplotlib.Colormap:rust:bytes"),
    ):
        sizes = [4095, 4096, 4097, 2**26, 2**26 + 1]
        require([v["n"] for v in edges[name]] == sizes, "sizes")
        for entry in edges[name]:
            require(hash64(entry["sha256"]) and hash64(entry["input"]), "image digest")
            wanted = {route: 1} if 4096 <= entry["n"] <= 2**26 else {}
            require(entry["calls"] == wanted, "dispatch edge")
    ref = read("independent.json")
    require(
        ref["calls"] == expected("super", "current") and ref["images"].keys() == FRAMES.keys(),
        "reconstruction",
    )
    other = read("numpy246.json")
    older_calls = {k: v for k, v in ref["calls"].items() if not k.startswith("fits.")}
    require(other == dict(ref, calls=older_calls), "same pixels with NumPy 2.4.6 and original FITS")
    for frame in ref["images"].values():
        require(
            hash64(frame["normalized"])
            and hash64(frame["rgba"])
            and frame["limits"][0] < frame["limits"][1],
            "image",
        )


def verify(key, d, sources, ref):
    check_host(d["host"], REV)
    require(d["job"] == RUN and d["task"] == key and d["inputs"] == inputs(key), "job")
    require(d["sources"] == sources and d["identity"]["versions"] == VERSIONS, "inputs")
    require(
        hash64(d["wheel"])
        and hash64(d["identity"]["binary"])
        and d["identity"]["cpus"] == d["host"]["cpus"],
        "runtime",
    )
    require(d["output"] == ref, "reference")
    fingerprint = digest(ref)

    def visit(v, arm, audit):
        require(v["arm"] == arm and v["restored"] is True and v["warnings"] == [], "call state")
        require(
            v["calls"] == (expected(key, arm) if audit else {}) and v["digest"] == fingerprint,
            "calls or output",
        )
        require(all(type(v[k]) is int and v[k] > 0 for k in ("wall", "cpu", "rss")), "timers")
        if key == "guide":
            require(v["normalize"] is v["color"] is None, "guide clocks")
        else:
            require(
                all(type(v[k]) is int and v[k] > 0 for k in ("normalize", "color"))
                and v["normalize"] + v["color"] < v["wall"],
                "nested clocks",
            )

    require(set(d["audit"]) == set(ARMS), "audits")
    for arm in ARMS:
        visit(d["audit"][arm], arm, True)
    groups = d["rounds"]
    require(
        len(groups) == CASES[key] + 1 and [g["order"] for g in groups] == schedule(key), "order"
    )
    for i, g in enumerate(groups):
        require(g["index"] == i and set(g["entries"]) == set(ARMS), "round")
        for arm in g["order"]:
            visit(g["entries"][arm], arm, False)
    pairs = Counter(p for g in groups[1:] for p in pairwise(g["order"]))
    blocks = CASES[key] // 4
    require(pairs == dict.fromkeys(permutations(ARMS, 2), blocks), "adjacency")
    for pos in range(4):
        require(
            Counter(g["order"][pos] for g in groups[1:]) == dict.fromkeys(ARMS, blocks), "positions"
        )


def reject(check, d):
    prefix = "rounds.1.entries.current."
    mutations = {
        "job": "bad",
        "host.cpus": [],
        "host.revision": "bad",
        "sources": {},
        "identity.versions": {},
        "inputs": {},
        "wheel": None,
        "identity.binary": "bad",
        "output": None,
        "audit.current.calls": {},
        "audit.previous.restored": False,
        "rounds.0.entries.stock.digest": "bad",
        "rounds.4.index": 0,
        "rounds.3.order": [],
        "rounds.1.entries.control.arm": "stock",
        prefix + "calls": {"bad": 0},
        prefix + "cpu": 0,
        prefix + "wall": 0,
        prefix + "rss": -1,
        prefix + "restored": False,
        prefix + "warnings": [1],
        prefix + "digest": None,
        prefix + "color": -2,
        prefix + "normalize": 2**60,
    }
    for path, change in mutations.items():
        obj = copy = deepcopy(d)
        *steps, last = path.split(".")
        for part in steps:
            obj = obj[int(part) if part.isdecimal() else part]
        require(obj[last] != change, "mutation")
        obj[last] = change
        try:
            check(copy)
        except ValueError:
            continue
        raise ValueError("accepted " + path)
    return len(mutations)


def reference(key):
    if key == "guide":
        return read("guide.json")["output"]
    independent = read("independent.json")["images"]
    return [
        dict(
            dtype="|u1",
            shape=[4128, 2080, 4],
            strides=[8320, 4, 1],
            writable=True,
            limits=independent[name]["limits"],
            sha256=independent[name]["rgba"],
        )
        for name in inputs(key)
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    pins = read("pins.json")
    require({k: sha(HERE / k) for k in AUX} == pins["checks"], "checks")
    require(set(pins["records"]) == set(CASES) and set(pins["sources"]) == set(FILES), "inventory")
    for path, value in pins["sources"].items():
        if path.startswith(("examples/", "benchmarks/", "docs/")):
            require(sha(ROOT / path) == value, "measurement code " + path)
        if args.git:
            raw = subprocess.check_output(["git", "show", REV + ":" + path], cwd=ROOT)
            require(hashlib.sha256(raw).hexdigest() == value, path)
    independent_checks()
    guide_checks()
    for key in CASES:
        require(sha(HERE / (key + ".json")) == pins["records"][key], "archive")
        doc = read(key + ".json")
        ref = reference(key)

        def check(d):
            verify(key, d, pins["sources"], ref)

        check(doc)
        print(
            key,
            len(doc["rounds"]) * 4 + 4,
            "visits verified,",
            reject(check, doc),
            "mutations rejected",
        )


if __name__ == "__main__":
    main()
