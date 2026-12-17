"""Recheck the witnessed observations, schedule, protocol, chart and archive."""

import argparse
import json
import re
import subprocess
from copy import deepcopy
from pathlib import Path

from analysis import read, series, summarize
from run import (
    ARMS,
    BLOCKS,
    COUNTS,
    EVENT,
    HERE,
    PRIOR,
    RESCUES,
    SOURCES,
    batches,
    canonical,
    digest,
    ztf,
)

from docs.benchmarks.development275.schedule import ENV, ROOT, orders, require, sha

REVISION = "f415772875c013cda715fa683ffda30f2cdf3a80"
VERSIONS = dict(astropy="7.2.4", erfa="2.0.1.5", numpy="2.5.5", scipy="1.18.1")
WRAP = "coordinates.Angle._wrap_at|rust|single turn"
SPHERE = "coordinates.UnitSphericalRepresentation.to_cartesian|rust|spherical"


def valid(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value)


PREVIOUS = HERE.parent / "development307"
OFFSETS = "coordinates.SkyCoord.spherical_offsets_to|rust|sky offset frame"
AMBIGUOUS = "coordinates.match_coordinates_sky|scipy|ambiguous nearest rows"


def events(arm, key):
    if arm in ("stock", "control"):
        return {}
    hits = {SPHERE: 2}
    if key == "match":
        hits.update({WRAP: 8, OFFSETS: 1})
    if arm == "current" and key != "cached":
        hits.update({EVENT: 1, AMBIGUOUS: 1})
    return hits


def traced(tier, arm, key):
    return [RESCUES[tier] if arm == "current" and key != "cached" else COUNTS[tier][0]]


def previous(tier):
    return json.loads((PREVIOUS / f"{tier}.json").read_bytes())[tier]


def check_gate(tier, gate):
    _, red, _ = COUNTS[tier]
    require(gate.keys() == batches(tier).keys(), "cases")
    match = gate["match"]
    require(
        gate["cached"] == gate["fresh"] == dict(match, values=match["values"][2:5]),
        "matched output",
    )
    require(
        [x[:-1] for x in match["tree"]]
        == [
            ["ndarray", "<f8", [red, 3], [24, 8], "None"],
            ["ndarray", "<i8", [red], [8], "None"],
            *(2 * [["ndarray", "<f8", [3], [8], "None"]]),
        ]
        and all(valid(x[-1]) for x in match["tree"]),
        "tree",
    )
    require(type(match["nodes"]) is int and 1 <= match["nodes"] < 2 * red, "tree size")

    # The earlier study isolated one cross-machine variation in stock
    # angular separation. Only accept whole, previously observed profiles.
    prev = previous(tier)["gate"]["match"]
    profiles = json.loads((PREVIOUS / "replay.json").read_bytes())
    observed = match["values"]
    allowed = {
        profiles[host]["records"][tier][mode]["arrays"][1]
        for host in ("public", "local")
        for mode in ("default", "limited")
    }
    require(observed[3][-1] in allowed, "unknown stock separation profile")
    prev[3][-1] = observed[3][-1]
    require(observed == prev, "historical stock products")
    return {k: digest(canonical(v)) for k, v in gate.items()}


def collect(folder):
    replay = {}
    for tier in BLOCKS:
        row = replay[tier] = dict(workers={})
        for arm in ("stock", "current", "previous"):
            worker, records = map(
                json.loads, (folder / tier / f"{arm}.log").read_bytes().splitlines()
            )
            gate = row.setdefault("gate", {k: g["evidence"] for k, g in records.items()})
            require(gate == {k: g["evidence"] for k, g in records.items()}, "local observations")
            worker["samples"] = {
                k: [{f: s[f] for f in ("output", "calls", "scipy_rows")} for s in g["samples"]]
                for k, g in records.items()
            }
            row["workers"][arm] = worker
    return replay


def check_local(replay):
    total = 0
    require(replay.keys() == BLOCKS.keys(), "local sizes")
    for tier, doc in replay.items():
        tokens = check_gate(tier, doc["gate"])
        inputs = doc["workers"]["stock"]["inputs"]
        require(
            len(inputs) == 10
            and all(map(valid, inputs))
            and inputs[:6] == previous(tier)["processes"]["stock"]["inputs"][:6],
            "local inputs",
        )
        require(set(doc["workers"]) == {"stock", "current", "previous"}, "local builds")
        for arm, worker in doc["workers"].items():
            require(worker["inputs"] == inputs and worker["versions"] == VERSIONS, "local runtime")
            require(
                worker["binary"] is None if arm == "stock" else valid(worker["binary"]),
                "local binary",
            )
            require(worker["samples"].keys() == tokens.keys(), "local cases")
            for key, n in batches(tier).items():
                require(
                    worker["samples"][key]
                    == [
                        dict(
                            output=tokens[key],
                            calls=events(arm, key),
                            scipy_rows=traced(tier, arm, key),
                        )
                    ]
                    * n,
                    "local samples",
                )
                total += n
    require(total == 39, "local calls")


def local(tier):
    return json.loads((HERE / "local.json").read_bytes())[tier]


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
                for sample in groups[key]:
                    require(
                        sample["scipy_rows"] == (traced(tier, arm, key) if i == 0 else []),
                        "traced query lengths",
                    )
                    require(sample["calls"] == (events(arm, key) if i == 0 else {}), "dispatch")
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
        (("gate", "match", "values", 0, -1), "f" * 64),
        (("gate", "cached", "tree", 0, 2), [1]),
        (("gate", "match", "values", 3, -1), "0" * 64),
        (("warmup", "current", "fresh", 0, "calls", EVENT), 0),
        (("warmup", "control", "cached"), []),
        ((*prefix, "calls"), {EVENT: 1}),
        (("warmup", "current", "match", 0, "scipy_rows"), [0]),
        ((*prefix, "scipy_rows"), [1]),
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
    inputs = local(tier)["workers"]["stock"]["inputs"]
    for field in ("tree", "nodes"):
        require(
            doc["gate"]["match"][field] == local(tier)["gate"]["match"][field], "independent tree"
        )
    require(len(inputs) == 10 and all(map(valid, inputs)), "columns")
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


def side_checks():
    pins = {
        "qualification.json": "0bd97ba19d79e9124f016c22e2081617e41288034e2db649b5324401d8988446",
        "local.json": "6ef95561ace33f2fdc390dfda20202821e12b009579ed5eac5cb7a3d953ae646",
        "rehearsal/medium.json": "ab27f3a9b3ae3073f4fbca6a9a5839eb5f86d83009b8ebdadd920c8a601cab95",
    }
    for name, h in pins.items():
        require(sha(HERE / name) == h, name)
    limits = json.loads((HERE / "qualification.json").read_bytes())
    require(limits["lattice"] == dict(rows=2193750, ties=458028), "lattice")
    require(
        [c["size"] for c in limits["calls"]] == [8191, 8192, 8193, 5000000, 5000001],
        "public limits",
    )
    trial = json.loads((HERE / "rehearsal/medium.json").read_bytes())
    require(
        trial["sources"] == read("medium")["sources"] and trial["host"]["revision"] == PRIOR,
        "staged sources",
    )
    require(records("medium", trial) == 476, "rehearsal")
    require(all(not x["stable"] for x in summarize({"medium": trial})), "rehearsal stability")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--records", type=Path, help="fresh unwrapped JSON directory")
    parser.add_argument("--git", action="store_true", help="check measured sources in a full clone")
    parser.add_argument("--collect", type=Path, help="three-worker logs from each local tier")
    args = parser.parse_args()
    if args.collect:
        replay = collect(args.collect)
        check_local(replay)
        print(canonical(replay).decode())
        return
    check_local(json.loads((HERE / "local.json").read_bytes()))
    if args.records is not None:
        require(
            sum(audit(t, args.records) for t in BLOCKS if (args.records / f"{t}.json").exists())
            > 0,
            "empty",
        )
        return
    require(sum(audit(t, None) for t in BLOCKS) == 740, "invocations")
    side_checks()
    if args.git:
        for path, h in read("medium")["sources"].items():
            blob = subprocess.check_output(["git", "show", f"{REVISION}:{path}"], cwd=ROOT)
            require(digest(blob) == h, path)
    page = (HERE / "results.html").read_text()
    match = re.search(r'<script id="records" type="application/json">(.+?)</script>', page)
    require(match and json.loads(match[1]) == series(), "chart data")


if __name__ == "__main__":
    main()
