"""Recheck the witnessed observations, schedule, protocol, chart and archive."""

import argparse
import json
import re
import subprocess
from copy import deepcopy
from pathlib import Path

from analysis import read, series
from run import ARMS, BLOCKS, COUNTS, EVENT, HERE, PRIOR, SOURCES, batches, canonical, digest, ztf

from docs.benchmarks.development275.schedule import ENV, ROOT, orders, require, sha

REVISION = "4158895e2af4661f8f6993e2ea8e0de62c25ded5"
VERSIONS = dict(astropy="7.2.4", erfa="2.0.1.5", numpy="2.5.5", scipy="1.18.1")
WRAP = "coordinates.Angle._wrap_at|rust|single turn"
SPHERE = "coordinates.UnitSphericalRepresentation.to_cartesian|rust|spherical"


def valid(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value)


def events(arm, key, visit):
    if arm in ("stock", "control"):
        return {}
    wraps = {"match": 8, "pairs": 1 if visit else 4, "field": 1}[key]
    if arm == "current":
        return {WRAP: wraps, EVENT: 1, **({SPHERE: 2} if key == "match" else {})}
    conversion = {"coordinates.UnitSphericalRepresentation.to_cartesian|astropy|reference": 1}
    if key != "field":
        conversion = {SPHERE: 3 if key == "match" else 1}
    return {
        WRAP: wraps + 7,
        "coordinates.CartesianRepresentation.transform|astropy|reference": 1,
        "coordinates.UnitSphericalRepresentation.from_cartesian|rust|polar": 1,
        **conversion,
    }


def check_gate(tier, gate):
    queries, red, pairs = COUNTS[tier]

    def angle(n):
        return ["Angle", "<f8", [n], [8], "deg"]

    def array(n, dtype="<f8"):
        return ["ndarray", dtype, [n], [1 if dtype == "|b1" else 8], "None"]

    signatures = dict(
        match=[
            angle(pairs),
            angle(pairs),
            array(queries, "<i8"),
            angle(queries),
            ["Quantity", "<f8", [queries], [8], ""],
            array(queries, "|b1"),
            array(pairs, "<i8"),
            array(pairs, "<i8"),
            array(pairs),
            array(pairs),
            array(2),
        ],
        pairs=[angle(pairs)] * 2,
        field=[angle(queries + red)] * 2,
    )
    require(
        gate.keys() == signatures.keys() and gate["match"][:2] == gate["pairs"], "matched offsets"
    )
    for key, items in gate.items():
        require([x[:-1] for x in items] == signatures[key], "observation layout")
        require(all(valid(x[-1]) for x in items), "digest")
    return {k: digest(canonical(v)) for k, v in gate.items()}


def records(tier, doc):
    require([r["order"] for r in doc["samples"]] == orders(ARMS, BLOCKS[tier]), "order")
    tokens = check_gate(tier, doc["gate"])
    count = 0
    peak = dict.fromkeys(ARMS, 0)
    cases = batches(tier)
    for i, visit in enumerate([doc["warmup"], *(r["arms"] for r in doc["samples"])]):
        require(set(visit) == set(ARMS), "missing worker")
        for arm, groups in visit.items():
            require(groups.keys() == cases.keys(), "cases")
            for key, n in cases.items():
                require(len(groups[key]) == n, "batch length")
                for j, sample in enumerate(groups[key]):
                    require(sample["calls"] == (events(arm, key, j) if i == 0 else {}), "dispatch")
                    require(sample["output"] == tokens[key], "output")
                    for field in ("wall", "cpu", "rss_kib"):
                        require(type(sample[field]) is int and sample[field] > 0, "clock or peak")
                    require(sample["rss_kib"] >= peak[arm], "decreasing peak")
                    peak[arm] = sample["rss_kib"]
                    count += 1
    return count


def reject_edits(tier, doc):
    prefix = ("samples", 0, "arms", "current", "match", 0)
    edits = [
        (("samples", 1, "order"), list("abcd")),
        (("samples", 0, "arms"), {}),
        (("gate", "match", 0, -1), "f" * 64),
        (("gate", "field", 0, 2), [1]),
        (("gate", "match", 3, -1), "0" * 64),
        (("warmup", "current", "pairs", 0, "calls", EVENT), 0),
        (("warmup", "control", "field"), []),
        ((*prefix, "calls"), {EVENT: 1}),
        ((*prefix, "wall"), 0),
        ((*prefix, "cpu"), -1),
        ((*prefix, "rss_kib"), 1),
        ((*prefix, "output"), "f" * 64),
    ]
    for path, bad in edits:
        clone = deepcopy(doc)
        dst = clone
        for k in path[:-1]:
            dst = dst[k]
        dst[path[-1]] = bad
        try:
            records(tier, clone)
        except ValueError:
            continue
        raise AssertionError(path)
    return len(edits)


def protocol(tier, doc, published):
    h = doc["host"]
    require(doc["tier"] == tier and doc["previous"] == PRIOR, "selection")
    require(re.fullmatch("[0-9a-f]{40}", h["revision"]) and h["python"] == "3.12.16", "revision")
    require(h["environment"] == ENV and len(h["cpus"]) == 1, "isolation")
    require(h["schedule"] == sha(HERE.parent / "development275/schedule.py"), "schedule")
    require(set(doc["sources"]) == set(SOURCES), "source names")
    if published:
        require(h["revision"] == REVISION and doc["sources"] == read("medium")["sources"], "source")
    for name in SOURCES:
        if not published or name.startswith(("docs/", "benchmarks/")):
            require(sha(ROOT / name) == doc["sources"][name], name)
    require(doc["files"] == {str(i): ztf.FILES[i][1] for i in ztf.parts("catalog", tier)}, "files")
    procs = doc["processes"]
    require(set(procs) == set(ARMS), "processes")
    inputs = read(tier)["processes"]["stock"]["inputs"]
    require(len(inputs) == 14 and all(map(valid, inputs)), "columns")
    for arm, meta in procs.items():
        require(meta["inputs"] == inputs and meta["versions"] == VERSIONS, "runtime")
        so = meta["binary"]
        require(so is None if arm in ("stock", "control") else valid(so), "native module")
    require(procs["current"]["binary"] != procs["previous"]["binary"], "identical binaries")


def audit(tier, folder):
    if folder is None:
        file = HERE / f"{tier}.json"
        doc = read(tier)
        pins = json.loads((HERE / "pins.json").read_bytes())
        require(sha(file) == pins[tier] and file.read_bytes() == canonical({tier: doc}), "archive")
    else:
        file = folder / f"{tier}.json"
        doc = json.loads(file.read_bytes())
        require(file.read_bytes() == canonical(doc) + b"\n", "encoding")
    protocol(tier, doc, folder is None)
    count = records(tier, doc)
    edits = reject_edits(tier, doc)
    print(f"{tier} verifies {count} calls and rejects {edits} altered records")
    return count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--records", type=Path, help="fresh unwrapped JSON directory")
    parser.add_argument("--git", action="store_true", help="check measured sources in a full clone")
    args = parser.parse_args()
    if args.records is not None:
        require(
            sum(audit(t, args.records) for t in BLOCKS if (args.records / f"{t}.json").exists())
            > 0,
            "empty",
        )
        return
    require(sum(audit(t, None) for t in BLOCKS) == 1116, "invocations")
    if args.git:
        for path, h in read("medium")["sources"].items():
            blob = subprocess.check_output(["git", "show", f"{REVISION}:{path}"], cwd=ROOT)
            require(digest(blob) == h, path)
    page = (HERE / "results.html").read_text()
    match = re.search(r'<script id="records" type="application/json">(.+?)</script>', page)
    require(match and json.loads(match[1]) == series(), "chart data")


if __name__ == "__main__":
    main()
