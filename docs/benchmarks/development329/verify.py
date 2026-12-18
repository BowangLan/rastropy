"""Validate the archived ZTF extrema clocks, observations, dispatch and source identities."""

import argparse
import copy
import hashlib
import json
import re
import subprocess

from docs.benchmarks.development275.schedule import ENV, ROOT, orders, require, sha
from docs.benchmarks.development329.measure import (
    ARMS,
    FILES,
    HERE,
    INPUT,
    TIERS,
    validate,
)

COMMIT = "cbe299bcc30e920b47a2501d16acfe75b62f0939"
RUN = "50278667693"


def read(name):
    return json.loads((HERE / f"{name}.json").read_bytes())


def digest(word):
    require(re.fullmatch(r"[a-f0-9]{64}", word), "bad digest")


def check(doc, tier, expected, sources):
    host = doc["host"]
    require(host["revision"] == COMMIT and doc["run"] == RUN, "wrong experiment")
    require(host["environment"] == ENV and host["python"] == "3.12.16", "runtime")
    require(len(host["cpus"]) == 1 and host["model"], "CPU pin")
    require(host["schedule"] == sha(HERE.parent / "development275/schedule.py"), "scheduler")
    require(doc["sources"] == sources, "source identities")
    require(doc["tier"] == tier and doc["input"] == INPUT, "input")
    digest(doc["native"])
    rows = doc["records"]
    require(len(rows) == 13, "rounds")
    stock = rows[0]["arms"]["stock"]
    require(stock["data"] == expected["data"], "width audit")
    obs = stock["observed"]
    require(set(obs) == {"file", "min", "max", "range", "selected", "grouped"}, "observations")
    digest(obs["file"])
    for name in ("min", "max", "range", "selected"):
        require([c["data"] for c in obs[name]["columns"]] == expected[name], name)
        require(obs[name]["columns"][1]["unit"] == "mag", "unit")
    require(obs["grouped"]["edges"] == expected["edges"], "partition")
    require(obs["grouped"]["keys"] == expected["min"][0], "ordered sources")
    for i, (row, order) in enumerate(zip(rows, [list(ARMS), *orders(ARMS, 3)], strict=True)):
        require(row["order"] == order == list(row["arms"]), "order")
        for arm in order:
            validate(row["arms"][arm], stock, arm, doc["native"], i == 0)


def challenge(doc, tier, expected, sources):
    cases = [
        (("host", "revision"), "other"),
        (("records", 1, "order"), []),
        (("records", 0, "arms", "current", "calls"), {}),
        (("records", 1, "arms", "stock", "binary"), doc["native"]),
        (("records", 2, "arms", "current", "ns", "total", 0), 1),
        (("records", 3, "arms", "current", "ns", "maximum", 1), 0),
        (("records", 4, "arms", "packed", "observed", "min", "columns", 1, "unit"), "s"),
        (("records", 5, "arms", "control", "observed", "grouped", "edges"), []),
        (("records", 6, "arms", "current", "observed", "selected", "columns", 1, "data"), []),
        (("records", 7, "arms", "stock", "observed", "file"), "0" * 64),
        (("records", 8, "arms", "current", "data", "missing"), 0),
        (("records", 9, "arms", "packed", "peak_kib"), 0),
        (("records", 10, "arms", "current", "observed", "max", "columns", 0, "flags"), 0),
    ]
    for route, replacement in cases:
        sample = copy.deepcopy(doc)
        node = sample
        for part in route[:-1]:
            node = node[part]
        node[route[-1]] = replacement
        try:
            check(sample, tier, expected, sources)
        except ValueError:
            continue
        raise AssertionError(route)
    return len(cases)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    pins = read("digests")
    require(set(pins) == {*TIERS, "audit"}, "archive manifest")
    for name, pin in pins.items():
        require(sha(HERE / (name + ".json")) == pin, "archive " + name)
    sources = read("medium")["sources"]
    require(set(sources) == set(FILES), "source coverage")
    for file, pin in sources.items():
        digest(pin)
        if file.startswith(("docs/", ".github/")):
            require(sha(ROOT / file) == pin, file)
        if args.git:
            blob = subprocess.check_output(["git", "show", f"{COMMIT}:{file}"], cwd=ROOT)
            require(hashlib.sha256(blob).hexdigest() == pin, "measured " + file)
    audit = read("audit")
    earlier = json.loads((HERE.parent / "development321/audit.json").read_bytes())["results"]
    for tier in TIERS:
        expected = audit[tier]
        previous = earlier[tier]["data"]
        require({**expected["data"], "retained": previous["retained"]} == previous, "shared input")
        doc = read(tier)
        check(doc, tier, expected, sources)
        print(
            tier,
            len(doc["records"]),
            "rounds including warmup,",
            challenge(doc, tier, expected, sources),
            "altered reports rejected",
        )


if __name__ == "__main__":
    main()
