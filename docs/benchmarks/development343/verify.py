"""Check the hosted ZTF measurements and reject altered clocks or outputs."""

import argparse
import hashlib
import json
import subprocess
from collections import Counter
from copy import deepcopy

from docs.benchmarks.development275.schedule import ENV, require, sha
from docs.benchmarks.development342.measure import ORDERS
from docs.benchmarks.development342.verify import check_state, valid_hash
from docs.benchmarks.development343.measure import (
    BASE,
    HERE,
    INPUT,
    ROOT,
    ROW,
    SIZES,
    order,
    sources,
)

REV = "e5ba3157a457c819c910f675aaaaf035a70cecdd"
JOB = "50351114340"
STACK = "Quantity.stack|rust|common unit"
EXPLICIT = "Quantity.__new__|rust|collection options"


def read(name):
    return json.loads((HERE / name).read_bytes())


def expected(arm, n):
    if arm == "current":
        return {STACK: 1, EXPLICIT: 1, ROW: n}
    if arm == "prior":
        return {STACK: 1, EXPLICIT: 1}
    return {}


def validate(doc, slot, pins, prior, reference):
    host = doc["host"]
    require(host["revision"] == REV and doc["base"] == BASE and doc["job"] == JOB, "build")
    require(doc["slot"] == slot and doc["sources"] == pins and doc["input"] == INPUT, "identity")
    require(host["environment"] == ENV and len(host["cpus"]) == 1 and host["model"], "host")
    require(
        host["python"] == "3.12.16" and doc["versions"] == ["7.2.4", "2.5.5", "23.0.0"], "stack"
    )
    for key, wrapper in (("prior", prior), ("current", pins["src/rastropy/_quantity_scope.py"])):
        build = doc["builds"][key]
        require(build["wrapper"] == wrapper, "wrapper")
        valid_hash(build["native"])
    require(doc["builds"]["prior"]["native"] != doc["builds"]["current"]["native"], "native")
    data = doc["records"]
    require(len(data) == 6, "three sizes twice")
    peak = 0
    for tier, n in SIZES.items():
        anchor = data[tier + "-warm"][0]["state"]
        check_state(anchor, n)
        for key in ("ids", "degree", "values"):
            require(anchor[key][2] == reference[tier][key], "independent array")
        for phase in ("warm", "timed"):
            group = data[tier + "-" + phase]
            require([v["arm"] for v in group] == order(slot), "visit order")
            for r in group:
                require(r["state"] == anchor, "different positions or state")
                routes = expected(r["arm"], n) if phase == "warm" else {}
                require(r["calls"] == routes, "dispatch")
                require(r["process_peak_kib"] >= peak and r["process_peak_kib"] > 0, "peak")
                peak = r["process_peak_kib"]
                times = r["clocks"]
                rows = r["arm"] != "array"
                require(r["verified_rows"] == (n if rows else 0), "row verification")
                tasks = {"ready", "collect", "total"}
                if rows:
                    tasks.add("iteration")
                require(set(times) == tasks, "clocks")
                for t in times.values():
                    require(
                        len(t) == 2 and all(type(x) is int and x > 0 for x in t), "positive clocks"
                    )
                for j in (0, 1):
                    if rows:
                        require(times["iteration"][j] < times["ready"][j], "iteration timing")
                    require(times["ready"][j] + times["collect"][j] < times["total"][j], "nested")


def reject(doc, *args):
    k = "super-timed"
    primary = doc["records"][k]
    idx = next(i for i, v in enumerate(primary) if v["arm"] == "current")
    root = ("records", k, idx)
    changes = [
        (("host", "revision"), BASE),
        (("input",), "a" * 64),
        (("builds", "prior", "native"), doc["builds"]["current"]["native"]),
        (("builds", "current", "wrapper"), "0" * 64),
        (("records", "super-warm", idx, "calls"), {STACK: 1}),
        (root + ("process_peak_kib",), 0),
        (root + ("verified_rows",), SIZES["super"] - 1),
        (("records", "super-warm", idx, "calls", ROW), SIZES["super"] + 1),
        (root + ("clocks", "iteration", 1), 10**16),
        (root + ("arm",), "prior"),
        (root + ("calls",), {EXPLICIT: 1}),
        (root + ("state", "strides"), [4, 8]),
        (root + ("state", "warnings"), ["test"]),
        *(
            (root + ("state", key, 2), "b" * 64)
            for key in ("ids", "degree", "values", "longitude", "latitude")
        ),
        *(
            (root + ("clocks", key, j), 0)
            for key in ("ready", "collect", "total", "iteration")
            for j in (0, 1)
        ),
        (root + ("clocks", "collect", 0), 10**20),
    ]
    for path, new in changes:
        bad = deepcopy(doc)
        p = bad
        for part in path[:-1]:
            p = p[part]
        p[path[-1]] = new
        try:
            validate(bad, *args)
        except ValueError:
            continue
        raise AssertionError(path)
    return len(changes)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    manifest = read("digests.json")
    require(
        set(manifest) == {"upstream.json", *(f"slot{i}.json" for i in range(8))},
        "files",
    )
    for path, digest in manifest.items():
        require(sha(HERE / path) == digest, "archive " + path)
    for group in (ORDERS[:4], ORDERS[4:]):
        require(all(set(col) == set("ABCD") for col in zip(*group, strict=True)), "balance")
        adj = Counter(pair for row in group for pair in zip(row, row[1:]))
        require(len(adj) == 12 and set(adj.values()) == {1}, "adjacent pairs")
    info = read("slot0.json")
    pins = info["sources"]
    prior = info["builds"]["prior"]["wrapper"]
    require(sources().keys() == pins.keys(), "file list")
    for path, digest in pins.items():
        if path.startswith("docs/"):
            require(sha(ROOT / path) == digest, path)
    if args.git:
        for rev, path, digest in [(REV, k, v) for k, v in pins.items()] + [
            (BASE, "src/rastropy/_quantity_scope.py", prior)
        ]:
            raw = subprocess.check_output(["git", "show", f"{rev}:{path}"], cwd=ROOT)
            require(hashlib.sha256(raw).hexdigest() == digest, path)
    upstream = read("upstream.json")
    require(
        upstream["phases"]
        == {
            "call|passed": 3823,
            "call|skipped": 3,
            "setup|passed": 3826,
            "setup|skipped": 23,
            "teardown|passed": 3849,
        },
        "upstream outcomes",
    )
    valid_hash(upstream["outcomes_sha256"])
    require(upstream["routes"][EXPLICIT] == 1, "upstream constructor dispatch")
    for digest in upstream["sources"].values():
        valid_hash(digest)
    require(upstream["routes"][ROW] == 61, "upstream iteration")
    previous = HERE.parent / "development342"
    for key in ("sources", "phases", "outcomes_sha256"):
        require(
            upstream[key] == json.loads((previous / "upstream.json").read_bytes())[key],
            "previous upstream",
        )
    reference = json.loads((previous / "reference.json").read_bytes())
    total = 0
    for slot in range(8):
        doc = read(f"slot{slot}.json")
        validate(doc, slot, pins, prior, reference)
        total += reject(doc, slot, pins, prior, reference)
    print(f"Checked 240 visits, {sum(SIZES.values()) * 8 * 4 * 2:,} row views, {total} edits.")


if __name__ == "__main__":
    main()
