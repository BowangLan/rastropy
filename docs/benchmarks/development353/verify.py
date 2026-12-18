"""Recheck identities, ordered outcomes, outputs and benchmark controls from a clone."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from copy import deepcopy

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development353 import driver
from docs.benchmarks.development353.analysis import read
from docs.benchmarks.development353.driver import HERE
from docs.benchmarks.development353.sky import collect

sys.path.insert(0, str(HERE.parent / "development278"))
import report as transit  # noqa: E402

KEPLER = dict(revision="5de84dd602294f40c19f33278c3dc3c340026ea1", job="50396106925")
SKY = dict(revision="0acf13490e6123a9d97e545b55cb5df3d1035db3", job="50396782616")
SIZES = collect.SIZES
AUX = (
    "stock.json",
    "current.json",
    "sky/local.json",
    "sky/field.png",
    "limits.json",
    "upstream.py",
    "boundaries.py",
)


def hex64(x):
    return type(x) is str and re.fullmatch("[a-f0-9]{64}", x) is not None


def common(plan, facts, sources):
    h = plan["host"]
    require(plan["job"] == facts["job"] and h["revision"] == facts["revision"], "job")
    require(
        h["platform"]
        and h["model"]
        and len(h["cpus"]) == 1
        and h["cpus"][0] >= 0
        and h["environment"] == ENV
        and h["python"] == "3.12.16",
        "host",
    )
    require(h["schedule"] == sha(HERE.parent / "development275/schedule.py"), "schedule source")
    require(hex64(plan["wheel"]) and plan["sources"] == sources, "wheel and sources")


def sky(data, tier, sources):
    p = data["plan"]
    common(p, SKY, sources)
    require(
        p["tier"] == tier
        and p["input"] == collect.INPUT
        and p["seed"] == collect.SEED
        and hex64(p["binary"]),
        "tile",
    )
    expected = collect.schedule()
    groups = data["rounds"]
    require(len(groups) == len(expected) == 13, "size of trial")
    x = data["state"]
    require(
        x["warnings"] == [] and x["shape"] == [SIZES[tier], 2] and x["stale"] == [False, False],
        "figure and warnings",
    )
    require(
        len(x["counts"]) == 10
        and all(type(v) is int and 0 <= v <= SIZES[tier] for v in x["counts"]),
        "point counts",
    )
    local = read("sky/local.json")[tier]
    require(
        local["stock"]["binary"] is None
        and local["current"]["binary"] == read("limits.json")["binary"],
        "local binary",
    )
    for role, v in local.items():
        local_state = v["state"]
        require(
            local_state["warnings"]
            == 6 * [["RuntimeWarning", "invalid value encountered in do_format (vectorized)"]],
            "local warnings",
        )
        require(
            v["versions"] == collect.VERSIONS and dict(local_state, warnings=[]) == x,
            "cross-host outputs",
        )
        require(v["calls"] == groups[0]["samples"][role]["calls"], "local dispatch")
    if tier == "super":
        require(x["png"] == sha(HERE / "sky/field.png"), "published image")
    for i, (g, order) in enumerate(zip(groups, expected, strict=True)):
        require(
            g["order"] == order and g["index"] == i and set(g["samples"]) == set(order), "order"
        )
        for arm in order:
            sample = g["samples"][arm]
            collect.validate(sample, arm, i == 0, p)
            require(sample["digest"] == collect.digest(x), "figure products")


def kepler(data, sources):
    common(data, KEPLER, sources)
    require(
        data["task"] == "kepler"
        and data["complete"] is True
        and data["baseline"] == driver.PREVIOUS,
        "notebook identity",
    )
    require(
        set(data["native"]) == set(transit.ENGINES)
        and len(set(data["native"].values())) == 1
        and hex64(data["native"]["current"]),
        "matched binary",
    )
    # Reuse the complete schedule, frontend, per-cell, dispatch and observer
    # checks. The original 272 run has a known different portable digest.
    transit.check_notebook(data, transit.read(transit.PRIOR))
    prior = read("../development339/kepler.json")["rounds"][0]
    for i, group in enumerate(data["rounds"]):
        require(
            group["samples"]["stock"]["observation"] == prior["samples"]["stock"]["observation"],
            "prior scientific digest",
        )
        require(set(group["dispatch"]) == set(transit.ENGINES), "roles")
        for arm in transit.ENGINES:
            expected = dict(prior["dispatch"]["current"]["counts"]) if i == 0 else {}
            if i == 0 and arm == "current":
                expected.update({collect.PACKED: 35, collect.OPEN: 1743})
            require(group["dispatch"][arm] == dict(counts=expected, restored=True), "plot routing")


def local_checks():
    a, b = read("stock.json"), read("current.json")
    require(
        a.pop("hits") == {} and b.pop("hits") == {collect.OPEN: 8, collect.PACKED: 4}, "dispatch"
    )
    require(
        a == b
        and a["counts"] == {"passed": 201, "skipped": 7}
        and len(a["png"]) == 25
        and a["returned"] == a["deselected"] == a["notices"] == 0,
        "installed suite",
    )
    require(
        hashlib.sha256(json.dumps(a["outcomes"]).encode()).hexdigest() == a["cases"]
        and Counter(v[2] for v in a["outcomes"]) == a["counts"],
        "ordered outcomes",
    )
    require(all(hex64(v) for v in (*a["png"].values(), *a["files"].values())), "files")
    sizes = (255, 256, 257, 8193, 1048577, 16777216, 16777217)
    limits = read("limits.json")
    require(hex64(limits["binary"]), "local binary")
    for n, row in zip(sizes, limits["rows"], strict=True):
        require(
            row["points"] == n
            and 0 < row["inside"] < n
            and hex64(row["sha256"])
            and row["rust"] == int(256 <= n <= 2**24),
            "boundary",
        )


def negatives(check, data):
    prefix = "rounds.2.samples.current."
    if "plan" in data:
        mutations = {
            "plan.seed": 0,
            "plan.tier": "bad",
            "plan.job": "bad",
            "plan.input": "bad",
            "plan.host.cpus": [],
            "plan.sources": {},
            "plan.binary": "bad",
            "state.png": "bad",
            "state.view": [],
            "state.counts.0": -1,
            "state.warnings": [1],
            prefix + "restored": False,
            prefix + "digest": "bad",
            prefix + "binary": None,
            prefix + "versions": {},
            prefix + "rss_kib": 0,
            prefix + "clocks.legend.wall": 0,
            prefix + "clocks.count.batch": -1,
            "rounds.0.samples.current.calls": [{}, {}, {}],
        }
    else:
        mutations = {
            "job": "bad",
            "baseline": "bad",
            "host.cpus": [],
            "sources": {},
            "complete": False,
            "native.previous": "bad",
            prefix + "observation": "bad",
            prefix + "terminal_sha256": "bad",
            prefix + "clip.accepted": -1,
            prefix + "index": -1,
            prefix + "cell_wall_ns.cell-25": 0,
            prefix + "workers": 4,
            prefix + "elapsed_ns": -1,
            "rounds.1.checks": {},
            "rounds.0.dispatch.current.counts": {},
            "rounds.1.dispatch.previous.restored": False,
        }
    mutations.update({"rounds.2.order": [], "rounds.1.index": 0, "rounds.4.samples": {}})
    for path, new in mutations.items():
        copy = deepcopy(data)
        obj = copy
        *parts, key = path.split(".")
        for name in parts:
            obj = obj[int(name) if name.isdecimal() else name]
        k = int(key) if key.isdecimal() else key
        require(obj[k] != new, "empty mutation")
        obj[k] = new
        try:
            check(copy)
        except ValueError:
            continue
        raise ValueError("missed corruption " + path)
    return len(mutations)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    pins = read("pins.json")
    local_checks()
    require(set(pins["checks"]) == set(AUX), "check inventory")
    for name, value in pins["checks"].items():
        require(sha(HERE / name) == value, name)
    for key, facts, manifest in (
        ("kepler", KEPLER, driver.manifest),
        ("sky", SKY, collect.sources),
    ):
        pin = pins[key]
        require({k: pin[k] for k in facts} == facts, "study")
        sources = pin["sources"]
        require(set(manifest()) == set(sources), "inputs")
        for name, checksum in sources.items():
            if name.startswith(("benchmarks/", "docs/")):
                require(sha(ROOT / name) == checksum, "observer " + name)
            if args.git:
                blob = subprocess.check_output(
                    ["git", "show", facts["revision"] + ":" + name], cwd=ROOT
                )
                require(hashlib.sha256(blob).hexdigest() == checksum, "source " + name)
        cases = SIZES if key == "sky" else ("kepler",)
        require(set(pin["records"]) == set(cases), "sizes")
        for t in cases:
            path = HERE / ("sky" if t != "kepler" else "") / (t + ".json")
            require(sha(path) == pin["records"][t], "record hash")
            doc = read(path)

            def validate(d):
                if t == "kepler":
                    kepler(d, sources)
                else:
                    sky(d, t, sources)

            validate(doc)
            print(
                t,
                "verified",
                len(doc["rounds"]) * (4 if t == "kepler" else 3),
                "visits and rejected",
                negatives(validate, doc),
                "mutations",
            )


if __name__ == "__main__":
    main()
