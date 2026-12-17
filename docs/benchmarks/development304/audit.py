"""Validate evidence and pairing, including the earlier pre-boundary campaign."""

import argparse
import hashlib
import json
import re
import subprocess
from copy import deepcopy

from study import (
    CASES,
    HERE,
    SOURCE,
    STATIC,
    TASKS,
    VERSIONS,
    calls,
    check_map,
    digest,
    inputs,
    orders,
)

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha

RUN = 50105093210
REVISION = "18075365bc480605573279a42371a60e17b8c100"
FIRST = "8cf6ad2199904c65f9acc9a6c583cdb1c6b03353"
FIRST_RUN = 50104035278
MOSAIC = "da37724b8800895a599e0324ccb302de1576158b"
MOSAIC_RUN = 50106184733
WORKFLOW = ".github/workflows/wcs-header.yml"
PREPARE = "docs/benchmarks/development304/replay.sh"
PREPARE_HASH = "a09320c2ef231dde95efb6289b789091523d49b85fe381e508ccefcb00051e09"
GUIDE = dict(
    astropy="7.2.4",
    matplotlib="3.11.2",
    numpy="2.5.5",
    pyerfa="2.0.1.5",
    pyvo="1.10.0",
    reproject="0.21.0",
    scipy="1.18.1",
    shapely="2.2.0",
)


def read(p):
    return json.loads(p.read_bytes())


def hashed(h):
    return type(h) is str and re.fullmatch("[a-f0-9]{64}", h) is not None


def load(first=False):
    folder = HERE / "first" if first else HERE
    pins = read(folder / "pins.json")
    require(set(pins) == set(TASKS), "tasks")
    data = {}
    for task in TASKS:
        f = folder / (task + ".json")
        require(sha(f) == pins[task], "digest " + task)
        data[task] = read(f)
    return data


def science(t, d):
    ref = d["reference"]
    if t == "mosaic":
        prior = read(HERE.parent / "development290/super.json")["reference"]["mosaic"]
        require(ref == prior and not d["prepared"], "historical guide")
        return
    n = CASES[t][1]
    tess = t in ("tess", "raw", "export")
    warnings = ref["warnings"]
    require(len(warnings) == (20 if tess else 0), "warning count")
    for name, msg in warnings:
        require(name == "astropy.wcs.wcs.FITSFixedWarning" and "datfix" in msg, "notice")
    state = ref["state"]
    if t == "export":
        require(not d["prepared"] and hashed(state["ecsv"]), "export")
        columns = state["columns"]
        require(set(columns) == {"file", "hdu", "observed", "corner", "ra", "dec"}, "columns")
        for dtype, shape, h in columns.values():
            require(dtype and shape == [80] and hashed(h), "footprint column")
        return
    require(len(d["prepared"]) == len(state) == n and all(map(hashed, d["prepared"])), "prepared")
    for obj in state:
        require(obj["shape"] == obj["state"]["_naxis"] and hashed(obj["serialized"]), "dimensions")
        for name, m in (("world", 3), ("inverse", 3), ("footprint", 4)):
            a = obj[name]
            require(a[:2] == ["<f8", [m, 2]] and hashed(a[2]), name)
        if tess:
            require(obj["shape"] == [2136, 2078] and len(obj["sip"]) == 5, "TESS dimensions")
            for i, a in enumerate(obj["sip"]):
                require(a[:2] == ["<f8", [5, 5] if i else [2]] and hashed(a[2]), "SIP")
        else:
            require(obj["sip"] == [None] * 5, "distortion")


def verify_item(t, d, revision):
    require(
        d["task"] == t and d["complete"] is True and d["versions"] == VERSIONS, "task or software"
    )
    host = d["host"]
    cpus = host["cpus"]
    require(
        len(set(cpus)) == len(cpus) and all(type(x) is int and x >= 0 for x in cpus), "affinity"
    )
    require(2 <= len(cpus) <= 4 if t == "mosaic" else len(cpus) == 1, "processor count")
    require(
        host["environment"] == ENV
        and host["revision"] == revision
        and host["platform"]
        and host["model"]
        and host["schedule"] == sha(HERE.parent / "development275/schedule.py")
        and host["python"] == VERSIONS[0]
        and hashed(d["native"]),
        "runtime",
    )
    require(d["inputs"] == inputs(t), "inputs")
    science(t, d)
    answer = digest(d["reference"])
    groups = d["rounds"]
    require(len(groups) == 13, "rounds")
    for i, (row, order) in enumerate(zip(groups, orders(t), strict=True)):
        require(
            row["index"] == i and row["order"] == order and set(row["samples"]) == set(order),
            "schedule",
        )
        for arm, v in row["samples"].items():
            require(v["restored"] is True and v["observed"] == answer, "parity")
            require(v["calls"] == (calls(t) if i == 0 and arm == "current" else {}), "routing")
            for k in ("cpu", "wall", "rss_kib"):
                require(type(v[k]) is int and v[k] > 0, k)
            if t == "mosaic":
                require(v["cpus"] == cpus and v["packages"] == GUIDE, "guide environment")
                require(
                    len(v["stages"]) == 3
                    and all(x > 0 for x in v["stages"])
                    and sum(v["stages"]) <= v["wall"],
                    "stages",
                )
                if arm in ("current", "previous"):
                    require(v["native"] == d["native"], "wheel")
                    check_map(v["route"], cpus)
                else:
                    require(v["native"] is v["route"] is None, "stock guide")


def verify(data, first=False, git=False):
    src = data["tess"]["sources"]
    rev = FIRST if first else REVISION
    expected = set(SOURCE)
    if first:
        expected.remove("docs/benchmarks/development304/keywords.py")
    require(set(src) == expected and all(map(hashed, src.values())), "source set")
    if not first:
        for f in STATIC:
            if f != WORKFLOW:
                require(sha(ROOT / f) == src[f], "protocol " + f)
        require(sha(ROOT / PREPARE) == PREPARE_HASH, "offline inputs")
    if git:
        for f, h in src.items():
            b = subprocess.check_output(["git", "show", rev + ":" + f], cwd=ROOT)
            require(hashlib.sha256(b).hexdigest() == h, "source at revision " + f)
    for t in TASKS:
        d = data[t]
        if not first and t == "mosaic":
            require(d["sources"] == {**src, WORKFLOW: sha(ROOT / WORKFLOW)}, "guide source")
            if git:
                files = subprocess.check_output(
                    ["git", "diff", "--name-only", rev, MOSAIC], cwd=ROOT, text=True
                ).splitlines()
                require(set(files) == {WORKFLOW, PREPARE}, "additional source changes")
                for p in files:
                    blob = subprocess.check_output(["git", "show", MOSAIC + ":" + p], cwd=ROOT)
                    require(hashlib.sha256(blob).hexdigest() == sha(ROOT / p), "guide launcher")
            verify_item(t, d, MOSAIC)
        else:
            require(d["sources"] == src, "mixed revision")
            verify_item(t, d, rev)
    for k in ("prepared", "reference"):
        require(data["tess"][k] == data["raw"][k], "TESS inputs and results")
    require(
        data["tess"]["reference"]["warnings"] == data["export"]["reference"]["warnings"], "warnings"
    )
    return sum(len(r["samples"]) for d in data.values() for r in d["rounds"])


def negative(data):
    visit = ("rounds", 1, "samples", "current")
    edits = [
        ("tess", ("rounds", 2, "order"), []),
        ("tess", ("complete",), False),
        ("tess", ("inputs",), {}),
        ("tess", (*visit, "cpu"), 0),
        ("tess", (*visit, "wall"), False),
        ("tess", ("native",), "missing"),
        ("tess", ("reference", "warnings"), []),
        ("tess", ("reference", "state", 0, "sip", 2, 2), "0" * 64),
        ("tess", ("rounds", 0, "samples", "current", "calls"), {}),
        ("mosaic", (*visit, "observed"), "bad"),
        ("mosaic", (*visit, "restored"), False),
        ("mosaic", (*visit, "route", "sampled"), 0),
        ("mosaic", (*visit, "native"), "c" * 64),
        ("mosaic", ("reference", "rng"), None),
        ("mosaic", ("host", "revision"), FIRST),
        ("mosaic", ("rounds", 0, "samples", "stock", "route"), {}),
    ]
    for t, path, bad in edits:
        d = deepcopy(data[t])
        v = d
        for key in path[:-1]:
            v = v[key]
        v[path[-1]] = bad
        try:
            verify_item(t, d, MOSAIC if t == "mosaic" else REVISION)
        except ValueError:
            continue
        raise AssertionError(path)
    return len(edits)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--git", action="store_true")
    args = p.parse_args()
    final, first = load(), load(True)
    total = verify(final, git=args.git) + verify(first, first=True, git=args.git)
    print(total, "visits verified,", negative(final), "invalid variants rejected")
    print(
        "Cross-run output differences",
        [k for k in TASKS if final[k]["reference"] != first[k]["reference"]],
    )
