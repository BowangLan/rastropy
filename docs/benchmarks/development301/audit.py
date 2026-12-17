"""Check archived inputs, code, eligibility, matched visits and decisions."""

import argparse
import hashlib
import json
import math
import re
import subprocess
from copy import deepcopy

from study import (
    CASES,
    CHEAPER,
    HERE,
    MODES,
    SIZES,
    STATIC,
    VERSIONS,
    digest,
    hits,
    input_file,
    manifest,
    method,
    orders,
)

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha

REVISION = "f42246ce92dd1873172905b1632974b60ce36c66"
LOCAL_HASH = "888dd075eb851613181d084b98735c7c93c4b5900ca3b9d80627b2f94473ecdd"
PLATE = "50a6b3f476a02ad50ff94c30d0552c31661ebad67181cda06c9f19770cf77990"
FLUX = "a68d5e28132c950042cab1a08cbadd7d2568a2cc1e8f722917f659d348961eb1"
COLUMNS = (
    "x_mean y_mean amplitude x_stddev y_stddev theta before after increment area flags".split()
)


def read(path):
    return json.loads(path.read_bytes())


def hashed(v):
    return type(v) is str and bool(re.fullmatch("[a-f0-9]{64}", v))


def product(a, shape, column=False, flags=False, view=False):
    require(
        a["shape"] == shape
        and a["finite"] == math.prod(shape)
        and a["strides"] == [8 * math.prod(shape[i + 1 :]) for i in range(len(shape))]
        and a["kind"] == ("Column" if column else "ndarray")
        and a["flags"] == (1283 if column else 1287 if len(shape) == 1 else 1285) - 4 * view
        and a["dtype"] == ("<i8" if flags else "<f8")
        and hashed(a["sha256"]),
        "array type, extent or digest",
    )


def observation(task, obs, mode):
    require(obs["warnings"] == [], "unexpected warning")
    shape = [3827] if task == "spectrum" else [1059, 1059]
    raw = obs["plate" if task in SIZES else "data"]
    product(raw, shape)
    require(raw["sha256"] == (FLUX if task == "spectrum" else PLATE), "pixel input")
    if task not in SIZES:
        product(obs["kernel"], [17] if task == "spectrum" else [9, 9], view=mode == "center")
        product(obs["result"], shape)
        return
    for k in ("sources", "injected"):
        product(obs[k], shape)
    table = obs["table"]
    require(obs["columns"] == COLUMNS and set(table) == set(COLUMNS), "column order")
    for name, a in table.items():
        product(a, [SIZES[task]], column=True, flags=name == "flags")
    require(table["flags"]["sha256"] == hashlib.sha256(bytes(8 * SIZES[task])).hexdigest(), "flags")


def local():
    path = HERE / "local.json"
    require(sha(path) == LOCAL_HASH, "local probes")
    rows = read(path)
    require(set(rows) == set(CASES), "local coverage")
    for task, arms in rows.items():
        paired = task not in ("large", "super")
        checked = {"current", *CHEAPER} | ({"stock"} if paired else set())
        require(
            set(arms) == checked and (not paired or arms["stock"] == arms["current"]), "local pair"
        )
        for arm, value in arms.items():
            observation(task, value, method(arm))
    return rows


def record(task, data):
    require(
        data["task"] == task and data["input"] == input_file(task)[1] and data["complete"] is True,
        "study identity",
    )
    host = data["host"]
    require(
        host["environment"] == ENV
        and host["revision"] == REVISION
        and host["model"]
        and host["platform"]
        and host["python"] == VERSIONS[0]
        and data["versions"] == VERSIONS
        and len(host["cpus"]) == 1
        and type(host["cpus"][0]) is int
        and host["cpus"][0] >= 0
        and host["schedule"] == sha(HERE.parent / "development275/schedule.py")
        and hashed(data["native"])
        and hashed(data["wheel"]),
        "runtime",
    )
    refs = data["reference"]
    require(set(refs) == set(data["differences"]) == set(MODES), "methods")
    n = SIZES.get(task, 3827 if task == "spectrum" else 1059**2)
    for mode, obs in refs.items():
        observation(task, obs, mode)
        delta = data["differences"][mode]
        require(
            delta["count"] == n
            and 0 <= delta["changed"] <= n
            and math.isfinite(delta["maximum"])
            and 0 <= delta["mean"] <= delta["maximum"]
            and ((delta["changed"] == 0) == (delta["maximum"] == 0) == (mode == "integrate")),
            "method sensitivity",
        )
        if task in SIZES:
            for col in (*COLUMNS[:7], "area", "flags"):
                require(
                    obs["table"][col] == refs["integrate"]["table"][col], "fixed input or aperture"
                )
    ref = {k: digest(v) for k, v in refs.items()}
    seen = set()
    expected = orders()
    require(len(data["rounds"]) == len(expected), "round count")
    for i, (group, order) in enumerate(zip(data["rounds"], expected, strict=True)):
        require(
            group["index"] == i and group["order"] == order and set(group["samples"]) == set(order),
            "balanced order",
        )
        for arm, s in group["samples"].items():
            require(s["observed"] == ref[method(arm)] and s["restored"] is True, "comparison")
            require(s["calls"] == hits(task, i, arm), "dispatch")
            require(
                all(type(s[k]) is int and s[k] > 0 for k in ("wall", "cpu", "rss_kib")), "clock"
            )
            key = (s["wall"], s["cpu"])
            require(key not in seen, "duplicate visit")
            seen.add(key)


def audit(data, git=False):
    require(set(data) == set(CASES), "datasets")
    source = data["field"]["sources"]
    current = manifest()
    require(set(source) == set(current) and all(map(hashed, source.values())), "manifest")
    for p in STATIC:
        require(source[p] == current[p], "protocol " + p)
    if git:
        for p, h in source.items():
            blob = subprocess.check_output(["git", "show", REVISION + ":" + p], cwd=ROOT)
            require(hashlib.sha256(blob).hexdigest() == h, "historical source " + p)
    for task, item in data.items():
        require(item["sources"] == source, "mixed revisions")
        record(task, item)


def load():
    pins = read(HERE / "pins.json")
    require(set(pins) == set(CASES), "archive list")
    rows = {}
    for task, expected in pins.items():
        path = HERE / (task + ".json")
        require(sha(path) == expected, "measurement checksum " + task)
        rows[task] = read(path)
    return rows


def negative_tests(data):
    sample = ("rounds", 1, "samples", "current")
    edits = [
        (("complete",), False),
        (("host", "environment"), {}),
        (("host", "cpus"), [0, 1]),
        (("host", "revision"), "0" * 40),
        (("input",), "0" * 64),
        (("versions",), []),
        (("wheel",), None),
        (("reference", "integrate", "columns"), []),
        (("reference", "integrate", "table", "area", "finite"), 0),
        (("reference", "integrate", "table", "flags", "sha256"), "f" * 64),
        (("reference", "integrate", "plate", "sha256"), "f" * 64),
        (("differences", "center", "changed"), 0),
        (("rounds", 0, "samples", "current", "calls"), {}),
        (("rounds", 1, "order"), []),
        ((*sample, "calls"), {"unexpected": 1}),
        ((*sample, "observed"), "f" * 64),
        ((*sample, "restored"), False),
        ((*sample, "cpu"), 0),
        ((*sample, "wall"), -1),
        ((*sample, "rss_kib"), 0),
    ]
    for keys, v in edits:
        modified = deepcopy(data["super"])
        node = modified
        for k in keys[:-1]:
            node = node[k]
        node[keys[-1]] = v
        try:
            record("super", modified)
        except ValueError:
            continue
        raise AssertionError(keys)
    print(len(edits), "malformed records rejected")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--git", action="store_true")
    data = load()
    audit(data, p.parse_args().git)
    local()
    negative_tests(data)
    print(sum(len(r["samples"]) for v in data.values() for r in v["rounds"]), "visits checked")
