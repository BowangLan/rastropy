"""Verify spectroscopy archives, source identities and paired visit records."""

import argparse
import hashlib
import json
import re
import subprocess
from copy import deepcopy

from analysis import REVISION, read
from run import ARMS, FILES, HERE, ROOT, SIZES, counts, orders, repeats, require, s, sha
from schedule import ENV

VERSIONS = dict(
    astropy="7.2.4",
    numpy="2.5.5",
    scipy="1.18.1",
    specutils="2.5.0",
    matplotlib="3.11.2",
    pillow="13.0.0",
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def valid(value):
    return isinstance(value, str) and bool(re.fullmatch("[0-9a-f]{64}", value))


def science(tier, inputs, refs):
    for o in refs.values():
        require(o["warnings"] == [], "warnings")
    if tier == "guide":
        require(
            inputs
            == dict(
                code="8b255a64bb552825c38a93d8a744020ef09aadd1215f9bcefd473420827fba6f",
                spectrum=s.SDSS,
                steps=24,
            ),
            "guide",
        )
        v = refs["guide"]["output"]
        require(
            set(v)
            == set(
                (
                    "raw.png normalized.png state stdout stderr lamb flux spec.flux "
                    "spec.spectral_axis cont_norm_spec.flux cont_norm_spec.spectral_axis "
                    "equivalent_width"
                ).split()
            )
            and all(map(valid, v.values())),
            "products",
        )
        require(
            v["stdout"] == v["stderr"] == digest(b"")
            and v["lamb"] == v["spec.spectral_axis"]
            and v["flux"] == v["spec.flux"]
            and v["raw.png"] != v["normalized.png"],
            "spectrum",
        )
        require(
            v["equivalent_width"]
            == "eb86293148207dd8ed2535058ce1fa968dc622bdf40f1ca43d6a15cb2a6abeae",
            "width",
        )
        return

    def array(value, shape, strides, flags):
        require(value[:-1] == ["<f8", shape, strides, flags] and valid(value[-1]), "array")

    n = SIZES[tier]
    for key in ("x", "y"):
        array(inputs[key], [n], [8], 259)
    fit = refs["fit"]["output"]
    for value in (inputs["prepared"], inputs["p"], fit["params"]):
        array(value, [4], [8], 1283)
    require(inputs["prepared"] == inputs["p"] == fit["params"], "fitted model")
    require(fit["window"] == [-1, 1] and len(fit["domain"]) == 2, "scaling")
    array(fit["residual"], [n], [8], 1287)
    solver = fit["solver"]
    require(solver["rank"] == ["<i4", digest((4).to_bytes(4, "little"))], "rank")
    for key, length in (("params", 4), ("residuals", 1), ("singular_values", 4)):
        array(solver[key], [length], [8], 1287)
    require(solver["params"][-1] == fit["params"][-1], "solver")
    result, owner = refs["basis"]["output"]
    array(result, [n, 4], [8, n * 8], 1282)
    array(owner, [4, n], [n * 8, 8], 1285)
    result, owner = refs["values"]["output"]
    array(result, [n], [8], 1283)
    array(owner, [n], [8], 1287)
    require(result[-1] == owner[-1], "series")


def check(tier, data, sources):
    require(data["complete"] is True and data["tier"] == tier, "completion")
    h = data["host"]
    require(
        h["revision"] == REVISION
        and h["environment"] == ENV
        and len(h["cpus"]) == 1
        and h["python"] == "3.12.16"
        and h["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"),
        "runtime",
    )
    expected = (
        {"spec.fits": s.SDSS, "index.rst": s.MANUAL} if tier == "guide" else {"solar": s.ATLAS}
    )
    require(
        data["data"] == expected and data["source"] == sources and valid(data["wheel"]), "payload"
    )
    p = data["processes"]
    require(set(p) == set(ARMS) and len({v["pid"] for v in p.values()}) == 4, "workers")
    require(
        valid(p["current"]["binary"])
        and p["current"]["binary"] == p["previous"]["binary"]
        and p["stock"]["binary"] is p["control"]["binary"] is None,
        "extension",
    )
    inputs = p["stock"]["inputs"]
    for role, v in p.items():
        require(
            v["arm"] == role
            and v["versions"] == VERSIONS
            and v["cpu"] == h["cpus"]
            and v["inputs"] == inputs,
            "identity",
        )
    visits(tier, data, inputs, 8 if tier == "guide" else 3)


def visits(tier, data, inputs, blocks):
    tasks = {"guide"} if tier == "guide" else {"fit", "values", "basis"}
    refs = data["reference"]
    require(set(refs) == tasks, "tasks")
    science(tier, inputs, refs)
    expected = {k: digest(json.dumps(v, sort_keys=True).encode()) for k, v in refs.items()}
    plan = [list(ARMS), *orders(ARMS, blocks)]
    require(len(plan) == len(data["rounds"]), "rounds")
    for i, (order, row) in enumerate(zip(plan, data["rounds"])):
        require(
            row["index"] == i and row["order"] == order and set(row["samples"]) == set(order),
            "design",
        )
        for role, group in row["samples"].items():
            require(set(group) == tasks, "all tasks")
            for k, m in group.items():
                require(m["n"] == repeats(tier, k) and m["digest"] == expected[k], "observation")
                require(
                    all(type(m[key]) is int and m[key] > 0 for key in ("peak", "wall", "cpu")),
                    "clock",
                )
                require(m["calls"] == ({} if i else counts(tier, k, role)), "trace")


def corrupt(tier, data, sources):
    k = "guide" if tier == "guide" else "fit"
    path = ("rounds", 1, "samples", "current", k)
    for route, value in [
        (("complete",), False),
        (("data",), {}),
        (("host", "cpus"), [0, 1]),
        (("processes", "previous", "binary"), None),
        (("processes", "stock", "inputs"), {}),
        (("processes", "control", "pid"), data["processes"]["stock"]["pid"]),
        (("reference", k, "warnings"), ["unexpected"]),
        (("rounds", 2, "order"), []),
        (("rounds", 0, "samples", "current", k, "calls"), {}),
        (path + ("wall",), 0),
        (path + ("n",), -1),
        (path + ("digest",), "0" * 64),
    ]:
        clone = deepcopy(data)
        obj = clone
        for step in route[:-1]:
            obj = obj[step]
        obj[route[-1]] = value
        try:
            check(tier, clone, sources)
        except ValueError:
            continue
        raise AssertionError(route)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--git", action="store_true")
    opts = p.parse_args()
    pins = read("pins")
    require(
        set(pins) == set(SIZES) | {"upstream", "limits"}
        and all(sha(HERE / (k + ".json")) == v for k, v in pins.items()),
        "archive",
    )
    sources = read("guide")["source"]
    require(set(sources) == set(FILES) and all(map(valid, sources.values())), "sources")
    for path, h in sources.items():
        if path.startswith(("benchmarks/", "docs/")):
            require(sha(ROOT / path) == h, path)
        if opts.git:
            raw = subprocess.check_output(["git", "show", f"{REVISION}:{path}"], cwd=ROOT)
            require(digest(raw) == h, path)
    visits = 0
    for tier in SIZES:
        data = read(tier)
        check(tier, data, sources)
        corrupt(tier, data, sources)
        visits += 4 * len(data["reference"]) * len(data["rounds"])
    require(read("upstream")["counts"] == dict(passed=310, skipped=3, failed=0), "upstream")
    require(read("limits")["outputs"] == 179424, "oracle")
    print(f"Verified {visits} batches including warmups and rejected 48 altered records")


if __name__ == "__main__":
    main()
