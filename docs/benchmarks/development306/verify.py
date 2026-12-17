"""Recompute the scientific gates, dispatch counts, trial order and summaries."""

import argparse
import json
import re
import subprocess
from copy import deepcopy
from pathlib import Path

from analysis import read, series
from reuse import check as check_reuse
from run import ARMS, BLOCKS, HERE, PRIOR, RESOLVED, SOURCES, batches, canonical, digest

from benchmarks import ccd_reduction as c
from docs.benchmarks.development275.schedule import ENV, ROOT, orders, require, sha

REVISION = "9c42cbefb6ba90a27dfed5aeaad09464321efd3b"
PREVIOUS = HERE.parent / "development284"
DEVIATION = "ccdproc.create_deviation|rust|detector noise"
RESIDUAL = "ccdproc.cosmicray_median|rust|residual and mask"
MEDIAN = "ccdproc.cosmicray_median|rust|reflected spatial median"


def events(tier, arm, case):
    if arm in ("stock", "control"):
        return {}
    result = {}
    if arm == "current":
        result[DEVIATION] = 1
        if case == "reduction":
            result[RESIDUAL] = 1
    if case == "reduction":
        result[MEDIAN] = 1
        result["StdDevUncertainty.multiply|rust|"] = 1
        if tier == "guide":
            for op in ("subtract", "divide", "multiply"):
                if op != "multiply":
                    result[f"StdDevUncertainty.{op}|rust|"] = 2
                result[f"StdDevUncertainty.{op}|astropy|reference"] = 1
    return result


def valid(v):
    return type(v) is str and re.fullmatch("[0-9a-f]{64}", v)


def records(tier, doc):
    require([r["order"] for r in doc["samples"]] == orders(ARMS, BLOCKS[tier]), "order")
    cases = batches(tier)
    require(doc["gate"].keys() == cases.keys(), "cases")
    if tier == "guide":
        # Compare whole stock observations, never a mixture of profiles.
        path = PREVIOUS / "reference.json"
        require(
            sha(path) == "c23585279b7e8dbf86901f6dad6b34db86468b5340c7d031e23b46f65922dfd4",
            "CPU experiment digest",
        )
        profiles = json.loads(path.read_bytes())["reference"]["records"]
        # A fresh host can match any one of the eight complete stock controls.
        require(
            any(doc["gate"]["reduction"]["arrays"] == p["arrays"] for p in profiles.values()),
            "unknown stock CPU profile, inspect stock-only differences before reporting",
        )
    else:
        reference = json.loads((PREVIOUS / f"{tier}.json").read_bytes())[tier]
        require(doc["gate"]["reduction"] == reference["gate"]["reduction"], "historical outputs")
        require(
            doc["gate"]["noise"]["arrays"].keys() == {"noise.data", "noise.sigma", "state"},
            "noise products",
        )
    tokens = {}
    for key, e in doc["gate"].items():
        require(not e["warnings"] and all(map(valid, e["arrays"].values())), "observations")
        tokens[key] = digest(canonical(e))
    count = 0
    peak = dict.fromkeys(ARMS, 0)
    for i, visit in enumerate([doc["warmup"], *(row["arms"] for row in doc["samples"])]):
        require(set(visit) == set(ARMS), "missing worker")
        for arm, measurements in visit.items():
            require(measurements.keys() == cases.keys(), "incomplete case")
            for key, n in cases.items():
                require(len(measurements[key]) == n, "batch")
                expected = None
                if arm in ("previous", "current"):
                    errors = [5, 3] if tier == "guide" else [int(key == "reduction"), 0]
                    reduce = key == "reduction"
                    palette = reduce and tier != "guide"
                    expected = dict(
                        medians=int(reduce),
                        errors=errors,
                        palette=int(palette),
                        resolved=RESOLVED[tier][0] if palette else 0,
                    )
                    if arm == "current":
                        expected["deviations"] = 1
                for sample in measurements[key]:
                    require(
                        sample["calls"] == (events(tier, arm, key) if i == 0 else {}), "dispatch"
                    )
                    require(sample["route"] == expected, "route")
                    require(sample["output"] == tokens[key], "observed output")
                    for field in ("wall", "cpu", "rss_kib"):
                        require(type(sample[field]) is int and sample[field] > 0, "clock or peak")
                    require(sample["rss_kib"] >= peak[arm], "decreasing peak")
                    peak[arm] = sample["rss_kib"]
                    count += 1
    return count


def reject_edits(tier, doc):
    prefix = ("samples", 0, "arms", "current", "reduction", 0)
    for path, bad in (
        (("samples", 1, "order"), list("abcd")),
        (("gate", "reduction", "warnings"), ["changed"]),
        ((*prefix, "route", "resolved"), -1),
        ((*prefix, "route", "deviations"), 0),
        (("warmup", "current", "reduction", 0, "calls", RESIDUAL), 0),
        ((*prefix, "calls"), {DEVIATION: 1}),
        ((*prefix, "route", "palette"), 2),
        ((*prefix, "wall"), 0),
        ((*prefix, "output"), "0" * 64),
        (("warmup", "control", "reduction"), []),
    ):
        clone = deepcopy(doc)
        dst = clone
        for key in path[:-1]:
            dst = dst[key]
        dst[path[-1]] = bad
        try:
            records(tier, clone)
        except ValueError:
            continue
        raise AssertionError(path)


def protocol(tier, doc, published):
    require(doc["tier"] == tier and doc["previous"] == PRIOR, "selection")
    host = doc["host"]
    require(
        re.fullmatch("[0-9a-f]{40}", host["revision"]) and host["python"] == "3.12.16", "revision"
    )
    require(host["environment"] == ENV and len(host["cpus"]) == 1, "isolation")
    require(host["schedule"] == sha(HERE.parent / "development275/schedule.py"), "schedule")
    require(doc["sources"].keys() == set(SOURCES), "source names")
    if published:
        require(host["revision"] == REVISION, "revision")
        require(doc["sources"] == read("guide")["sources"], "source agreement")
    for name in SOURCES:
        if not published or name.startswith(("docs/", "benchmarks/")):
            require(sha(ROOT / name) == doc["sources"][name], name)
    procs = doc["processes"]
    require(set(procs) == set(ARMS), "installation")
    previous = json.loads((PREVIOUS / f"{tier}.json").read_bytes())[tier]["processes"]["stock"]
    for arm, row in procs.items():
        require(
            row["versions"] == previous["versions"] and row["input"] == previous["input"], "profile"
        )
        require(row["source"] == (c.MANUAL if tier == "guide" else c.LFC), "file")
        if arm in ("stock", "control"):
            require(row["binary"] is None, "unexpected native module")
        else:
            require(valid(row["binary"]), "no binary")
    require(procs["current"]["binary"] != procs["previous"]["binary"], "identical builds")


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
    reject_edits(tier, doc)
    print(f"{tier}: {count} calls verified, 10 altered records rejected")
    return count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--records", type=Path, help="fresh unwrapped records from run.py")
    parser.add_argument(
        "--git", action="store_true", help="check all measured blobs in a full clone"
    )
    args = parser.parse_args()
    if args.records is not None:
        require(
            sum(audit(t, args.records) for t in BLOCKS if (args.records / f"{t}.json").exists())
            > 0,
            "empty",
        )
        return
    require(sum(audit(t, None) for t in BLOCKS) == 1120, "calls")
    reuse = HERE / "reuse.json"
    require(
        sha(reuse) == "e11341947afea905cca5b84356e7314a003f27f8c96ba7834dea6401182c37d1",
        "scope lifetime diagnostic",
    )
    check_reuse(json.loads(reuse.read_bytes()), True)
    if args.git:
        for path, h in read("guide")["sources"].items():
            blob = subprocess.check_output(["git", "show", f"{REVISION}:{path}"], cwd=ROOT)
            require(digest(blob) == h, path)
    rows = series()
    page = (HERE / "results.html").read_text()
    match = re.search(r'<script id="records" type="application/json">(.+?)</script>', page)
    require(match and json.loads(match[1]) == rows, "chart data")
    projects = json.loads((ROOT / "docs/workflow-notes/project-results.json").read_bytes())
    item = next(p for p in projects["projects"] if p["project"] == "ccdproc")
    guide = rows[0]
    require(guide["tier"] == "guide" and guide["case"] == "reduction", "selection")
    require(not item["qualified_100x_vote"] and guide["pairs"][0]["low"] < 100, "qualification")
    replay = item["noise_replay"]
    require(
        guide["pairs"] == replay["ratios"] and guide["seconds"] == replay["median_seconds"],
        "ledger",
    )


if __name__ == "__main__":
    main()
