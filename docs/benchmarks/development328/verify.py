"""Check the archived transactions without CCDProc, network access or survey files."""

import argparse
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy
from itertools import permutations

from run import ARMS, BLOCKS, HERE, SOURCES, batches, canonical, digest, events, orders, route

from benchmarks import ccd_reduction as c
from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha

REV = "bbb68f654aeaf6adb17270e3940bd7dec00834d2"
RUN = "50274855023"
GUIDE = {
    "ccdproc.create_deviation|rust|detector noise": 1,
    "ccdproc.cosmicray_median|rust|reflected spatial median": 1,
    "ccdproc.cosmicray_median|rust|residual and mask": 1,
}


def dispatch(case, arm):
    if arm in ("stock", "control"):
        return {}
    calls = events(case, arm)
    current = arm in ("current", "baseline")
    operations = {
        "copy": {},
        "multiply": {"multiply": 1},
        "subtract": {"subtract": 1},
        "calibrate": {"multiply": 1, "subtract": 1},
        "reduction": {
            "subtract": 3,
            "multiply": 5 if current else 2,
            "divide": 6 if current else 3,
        },
    }
    if case == "reduction":
        calls.update(GUIDE)
    if case in ("copy", "reduction") and current:
        calls["CCDData.copy|python|plain frame"] = 15 if case == "reduction" else 1
    for op, n in operations[case].items():
        key = f"CCDData.{op}|rust|pixels and errors" if current else f"StdDevUncertainty.{op}|rust|"
        calls[key] = n
    return calls


def profiles():
    path = HERE.parent / "development284/reference.json"
    require(
        sha(path) == "c23585279b7e8dbf86901f6dad6b34db86468b5340c7d031e23b46f65922dfd4",
        "stock controls",
    )
    return [v["arrays"] for v in json.loads(path.read_bytes())["reference"]["records"].values()]


def verify(doc, tier, local):
    host = doc["host"]
    require(
        doc["run"] == RUN and host["revision"] == REV and doc["tier"] == tier, "revision or task"
    )
    require(
        len(host["cpus"]) == 1 and host["environment"] == ENV and host["python"] == "3.12.16",
        "environment",
    )
    require(host["schedule"] == sha(HERE.parent / "development275/schedule.py"), "order generator")
    case_counts = batches(tier)
    require(set(doc["gate"]) == set(case_counts), "cases")
    if tier == "guide":
        for result in (doc["gate"], local["observed"]):
            gate = result["reduction"]
            require(gate["arrays"] in profiles() and not gate["warnings"], "stock guide profile")
        require(local["input"] == c.BLOCKS and local["source"] == c.MANUAL, "guide source")
    else:
        require(local["source"] == c.LFC and local["observed"] == doc["gate"], "detector outputs")
    archive = HERE.parent / "development325/local.json"
    require(
        sha(archive) == "118ce9eec2957baa421b36bef412715b9155bb1b9e17ec4e9ec929d7adcd6622",
        "prior stock reference",
    )
    prior = json.loads(archive.read_bytes())[tier]
    for field in ("input", "source", "versions"):
        require(local[field] == prior[field], field)
    if tier != "guide":
        reference = HERE.parent / "development313"
        file = reference / f"{tier}.json"
        require(
            sha(file) == json.loads((reference / "pins.json").read_bytes())[tier], "prior record"
        )
        baseline = json.loads(file.read_bytes())[tier]["gate"]
        for operation in ("multiply", "subtract"):
            require(local["observed"][operation] == baseline[operation], "prior Palomar reference")
    procs = doc["processes"]
    so = procs["current"]["binary"]
    base = procs["baseline"]["binary"]
    require(re.fullmatch("[0-9a-f]{64}", base) and so != base, "baseline extension")
    require(re.fullmatch("[0-9a-f]{64}", so), "extension")
    require(set(procs) == set(ARMS), "processes")
    for arm in ARMS:
        expected = {k: local[k] for k in ("versions", "source", "input")}
        expected["binary"] = so if arm in ("current", "previous") else None
        if arm == "baseline":
            expected["binary"] = base
        require(procs[arm] == expected, "binary or input")
    require([s["order"] for s in doc["samples"]] == orders(ARMS, BLOCKS[tier]), "schedule")
    rows = [s["order"] for s in doc["samples"]]
    require(len(rows) == 10 * BLOCKS[tier], "rounds")
    for j in range(0, len(rows), 10):
        block = rows[j : j + 10]
        for column in zip(*block, strict=True):
            require(Counter(column) == dict.fromkeys(ARMS, 2), "slot imbalance")
        adj = Counter(p for row in block for p in zip(row, row[1:]))
        require(adj == dict.fromkeys(permutations(ARMS, 2), 2), "carryover")
    peak = dict.fromkeys(ARMS, 0)
    count = 0
    visits = [doc["warmup"], *(s["arms"] for s in doc["samples"])]
    for i, visit in enumerate(visits):
        require(set(visit) == set(ARMS), "arms")
        for arm, group in visit.items():
            require(group.keys() == case_counts.keys(), "cases")
            for key, n in case_counts.items():
                calls = dispatch(key, arm)
                expected_route = route(key, arm)
                require(len(group[key]) == n, "batch")
                token = digest(canonical(doc["gate"][key]))
                for row in group[key]:
                    require(
                        row["calls"] == (calls if i == 0 else {})
                        and row["route"] == expected_route,
                        "dispatch",
                    )
                    require(row["output"] == token, "product")
                    require(
                        all(type(row[k]) is int and row[k] > 0 for k in ("wall", "cpu", "rss_kib")),
                        "clock",
                    )
                    require(row["rss_kib"] >= peak[arm], "peak")
                    peak[arm] = row["rss_kib"]
                    count += 1
    return count


def challenge(doc, tier, local):
    key = "reduction" if tier == "guide" else "calibrate"
    prefix = ("samples", 1, "arms", "current", key, 0)
    changes = [
        (("host", "revision"), ""),
        (("processes", "stock", "binary"), "0" * 64),
        (("processes", "baseline", "binary"), doc["processes"]["current"]["binary"]),
        (("samples", 0, "arms", "baseline", key, 0, "output"), ""),
        (("warmup", "baseline", key, 0, "calls"), {}),
        (("processes", "previous", "binary"), "0" * 64),
        (("gate", key, "arrays"), {}),
        (("warmup", "current", key, 0, "calls"), {}),
        (("samples", 0, "order"), []),
        (("samples", 0, "arms", "stock", key), []),
        ((*prefix, "route"), [1, 0, 0]),
        (("warmup", "previous", key, 0, "calls"), {}),
        (("samples", 0, "arms", "previous", key, 0, "route"), [0, 0, 0]),
        (("processes", "control", "source"), ""),
        (("gate", key, "warnings"), ["unexpected"]),
        ((*prefix, "output"), ""),
        *(((*prefix, k), 0) for k in ("wall", "cpu", "rss_kib")),
    ]
    for path, value in changes:
        copy = deepcopy(doc)
        dst = copy
        for k in path[:-1]:
            dst = dst[k]
        dst[path[-1]] = value
        try:
            verify(copy, tier, local)
        except ValueError:
            continue
        raise AssertionError(path)
    return len(changes)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    pins = json.loads((HERE / "pins.json").read_bytes())
    require(set(pins) == set(BLOCKS) | {"local", "stock", "scoped"}, "archive")
    stock, scoped = [
        json.loads((HERE / f"{mode}.json").read_bytes()) for mode in ("stock", "scoped")
    ]
    routes = scoped.pop("dispatch")
    require(
        routes["arithmetic"] == 54 and routes["copies"] == 96 and routes["propagated"] == 23,
        "upstream dispatch",
    )
    require(
        stock == scoped
        and stock["counts"] == dict(passed=1045, skipped=0, failed=0)
        and stock["exit_code"] == 0,
        "upstream results",
    )
    for name, pin in pins.items():
        require(sha(HERE / f"{name}.json") == pin, "digest")
    local = json.loads((HERE / "local.json").read_bytes())
    require(
        sha(HERE / "local.json")
        == "a9711aa91566083147b47896df8ce74a554f273e306cbbd6f7c403fd080e459f",
        "independent replay changed",
    )
    sources = None
    for tier in BLOCKS:
        data = (HERE / f"{tier}.json").read_bytes()
        doc = json.loads(data)
        require(data == canonical(doc) + b"\n", "encoding")
        if sources is None:
            sources = doc["sources"]
            require(set(sources) == set(SOURCES), "source paths")
            for path, expected in sources.items():
                require(re.fullmatch("[0-9a-f]{64}", expected), "source digest")
                if path.startswith(
                    (
                        "docs/benchmarks/development325/",
                        "docs/benchmarks/development327/",
                        "docs/benchmarks/development328/",
                    )
                ):
                    require(sha(ROOT / path) == expected, "driver drift")
                if args.git:
                    raw = subprocess.check_output(["git", "show", f"{REV}:{path}"], cwd=ROOT)
                    require(digest(raw) == expected, path)
        require(doc["sources"] == sources, "revision")
        print(
            tier,
            verify(doc, tier, local[tier]),
            "calls including warmup,",
            challenge(doc, tier, local[tier]),
            "mutations rejected",
        )


if __name__ == "__main__":
    main()
