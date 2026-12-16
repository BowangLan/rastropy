"""Recompute the scientific gates, dispatch counts, trial order and summaries."""

import json
import re
from copy import deepcopy

from analysis import read, series
from run import ARMS, BLOCKS, HERE, PRIOR, RESOLVED, SOURCES, batches, canonical, digest

from benchmarks import ccd_reduction as c
from benchmarks.lfc_fits import PINS
from docs.benchmarks.development236.inputs import DIGEST, NAMES
from docs.benchmarks.development267.frame import ARCHIVE
from docs.benchmarks.development275.schedule import ENV, ROOT, orders, require, sha

INITIAL = "fdaba74aeccf3e7a1849c90824b923335546b5c7"
CORRECTED = "921217ec3d5f6f1552f937dec787c952e6bc4912"
FIRST = {
    "guide": "cfc32a58a4072b5454ce9e65eb6a6eb93397cff886d3f6820a1d29984fd9f984",
    "medium": "f491d0089f974c078e792c7ee621f2bd9a52e5af7ba8997bb104fa46abe730d5",
    "large": "eadd21e6437bce314f6efb8896d55db30ced59e84a8fe1350d688a5d47281cbe",
    "super": "3388f5eb173a5abb20d07ce80077038667ad0bbddb32aa5cbd54114135697a6f",
}
SECOND = {
    "guide": "58950a80b5cbdd5b4ccf817dcf3654a8776a19318bf6572af9718d166b4611a5",
    "medium": "3d24c9949167f3d60d6698f2ad98cf24549d8bc4a1ec2b893b23d23ada9bf076",
    "large": "7f9f14f47f6cf2551c2ab2c7b95a4a6f80c2338d49f91d3c0c9f5a5dafee19bd",
    "super": "9017819313dd64e9a0da93cbf9ab91af24d96435cb30703b2ee28c69610331df",
}
LOCAL = {
    "up-stock": "592a9a39e873be071d79ae67d1e52276ba72909ffcfd2e551b38185d8adc2861",
    "up-scoped": "7cfb0cf9e66376034b81c2c873545b8e85ca162b2295ca426e128d4820e3266f",
    "detectors-stock": "06cce495928099be18db4e6c8d15cdc111ed7e47bcabf48952413178196ba347",
    "detectors-scoped": "ed5afdb9917738de9414bcf345a8df9f20ad09fb5b9ee523eeb9aa1047594303",
    "boundaries": "25b794225f5c0420e8a1bc0119a933c2d79f09d52ce75471c5da7eeca98d2246",
}
PREVIOUS = HERE.parent / "development284"


def valid(v):
    return type(v) is str and re.fullmatch("[0-9a-f]{64}", v)


def records(tier, doc, *, fresh=False):
    require([r["order"] for r in doc["samples"]] == orders(ARMS, BLOCKS[tier]), "order")
    cases = batches(tier)
    require(doc["gate"].keys() == cases.keys(), "cases")
    if tier == "guide":
        # The two hosts match different, complete stock-only observations.
        # Do not accept per-array mixtures of the two references.
        path = PREVIOUS / "reference.json"
        require(
            sha(path) == "c23585279b7e8dbf86901f6dad6b34db86468b5340c7d031e23b46f65922dfd4",
            "CPU experiment digest",
        )
        profiles = json.loads(path.read_bytes())["reference"]["records"]
        # A fresh host can match any one of the eight complete stock controls.
        expected = (
            profiles if fresh else [{INITIAL: "000", CORRECTED: "111"}[doc["host"]["revision"]]]
        )
        require(
            any(doc["gate"]["reduction"]["arrays"] == profiles[tag]["arrays"] for tag in expected),
            "unknown stock CPU profile, inspect stock-only differences before reporting",
        )
    else:
        reference = json.loads((PREVIOUS / f"{tier}.json").read_bytes())[tier]
        require(doc["gate"]["reduction"] == reference["gate"]["reduction"], "historical outputs")
        a, b = (doc["gate"][key]["arrays"] for key in ("median11", "median15"))
        require(
            a.keys() == b.keys() == {"state", "median.data"}
            and a["state"] == b["state"]
            and a["median.data"] != b["median.data"],
            "isolated median results",
        )
    tokens = {}
    for key, e in doc["gate"].items():
        require(not e["warnings"] and all(map(valid, e["arrays"].values())), "observations")
        tokens[key] = digest(canonical(e))
    count = 0
    peak = dict.fromkeys(ARMS, 0)
    for visit in [doc["warmup"], *(row["arms"] for row in doc["samples"])]:
        require(set(visit) == set(ARMS), "missing worker")
        for arm, measurements in visit.items():
            require(measurements.keys() == cases.keys(), "incomplete case")
            for key, n in cases.items():
                require(len(measurements[key]) == n, "batch")
                expected = None
                if arm in ("previous", "current"):
                    errors = [5, 3] if tier == "guide" else [int(key == "reduction"), 0]
                    expected = dict(medians=1, errors=errors)
                    if arm == "current":
                        resolved = 0 if tier == "guide" else RESOLVED[tier][key == "median15"]
                        expected.update(palette=int(tier != "guide"), resolved=resolved)
                for sample in measurements[key]:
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


def audit(tier, prefix=""):
    expected, revision = (FIRST, INITIAL) if prefix else (SECOND, CORRECTED)
    file = HERE / f"{prefix}{tier}.json"
    doc = read(tier, prefix)
    require(sha(file) == expected[tier] and file.read_bytes() == canonical({tier: doc}), "archive")
    require(doc["host"]["revision"] == revision, "revision")
    protocol(tier, doc, prefix)
    count = records(tier, doc)
    reject_edits(tier, doc)
    return count


def protocol(tier, doc, prefix):
    require(doc["tier"] == tier and doc["previous"] == PRIOR, "selection")
    host = doc["host"]
    require(
        re.fullmatch("[0-9a-f]{40}", host["revision"]) and host["python"] == "3.12.16", "revision"
    )
    require(host["environment"] == ENV and len(host["cpus"]) == 1, "isolation")
    require(host["schedule"] == sha(HERE.parent / "development275/schedule.py"), "schedule")
    require(
        doc["sources"].keys() == set(SOURCES)
        and doc["sources"] == read("guide", prefix)["sources"],
        "sources",
    )
    for name in SOURCES:
        if name.startswith(("docs/", "benchmarks/")):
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


def independent():
    for name, expected in LOCAL.items():
        require(sha(HERE / f"{name}.json") == expected, name)

    def local(name):
        return json.loads((HERE / f"{name}.json").read_bytes())

    a, b = local("up-stock"), local("up-scoped")
    require(
        b.pop("dispatch") == dict(errors=23, fallback=485, median=4, palette=0, resolved=0),
        "upstream route",
    )
    require(a == b == json.loads((PREVIOUS / "stock.json").read_bytes()), "upstream replay")
    require(
        a["counts"] == dict(passed=1045, skipped=0, failed=0) and len(a["warnings"]) == 3,
        "upstream observation",
    )
    boundary = local("boundaries")
    require([v["positions"] for v in boundary] == [2**24 - 1, 2**24, 2**24 + 1], "pixel counts")
    require([v["palette"] for v in boundary] == [True, True, False], "boundary dispatch")
    for row in boundary:
        h, w = row["shape"]
        require(
            h * w == row["positions"]
            and row["strides"] == [2 * w, 2]
            and valid(row["output"])
            and valid(row["source"]),
            "boundary layout",
        )
    a, b = local("detectors-stock"), local("detectors-scoped")
    require(DIGEST == ARCHIVE and NAMES == sorted(PINS), "detector extraction manifest")
    require(len(PINS) == 14 and b["records"].keys() == PINS.keys(), "detector set")
    for name, row in b["records"].items():
        route = row.pop("route")
        require(row["file"] == PINS[name] and not row["warnings"], "real input")
        frame = row["source"]
        output = row["result"]
        kind = frame["metadata"][0][1]
        require(frame["shape"] == output["shape"] == [4128, 2080], "geometry")
        require(
            frame["unit"] == output["unit"] == "adu" and frame["dtype"] == output["dtype"] == "<u2",
            "frame type",
        )
        require(
            valid(frame["pixels"])
            and valid(output["pixels"])
            and frame["metadata"] == output["metadata"]
            and frame["pixels"] != output["pixels"],
            "frame changed",
        )
        resolved = {"ccd.037.0.fits": 297450, "ccd.043.0.fits": 30529}.get(name, 0)
        require(
            route == dict(medians=1, palette=int(kind != "FLATFIELD"), resolved=resolved),
            "frame route",
        )
    require(a == b, "full detector comparison")


def main():
    for prefix in ("", "initial-"):
        require(sum(audit(tier, prefix) for tier in BLOCKS) == 864, "visits")
    for tier in BLOCKS:
        past = read(tier, "initial-")
        latest = read(tier)
        changed = {k for k in SOURCES if past["sources"][k] != latest["sources"][k]}
        require(changed == {"src/rastropy/_ccd_median.py"}, "scientific sources")
        if tier == "guide":
            old = past["gate"]["reduction"]["arrays"]
            new = latest["gate"]["reduction"]["arrays"]
            changed = [k for k in old if old[k] != new[k]]
            require(len(old) == len(new) == 62 and len(changed) == 10, "CPU differences")
            require(sum(k.endswith(".data") for k in changed) == 7, "data differences")
            require(sum(k.endswith(".sigma") for k in changed) == 3, "error differences")
        else:
            require(past["gate"] == latest["gate"], "agreement across measurements")
    independent()
    data = dict(corrected=series(), initial=series("initial-"))
    html = (HERE / "results.html").read_text()
    match = re.search(r'<script id="records" type="application/json">(.+?)</script>', html)
    require(match and json.loads(match[1]) == data, "chart data")
    projects = json.loads((ROOT / "docs/workflow-notes/project-results.json").read_bytes())
    item = next(p for p in projects["projects"] if p["project"] == "ccdproc")
    guide = data["corrected"][0]
    require(guide["tier"] == "guide", "selection")
    require(not item["qualified_100x_vote"] and guide["pairs"][0]["low"] < 100, "qualification")
    replay = item["palette_replay"]
    require(
        guide["pairs"] == replay["ratios"] and guide["seconds"] == replay["median_seconds"],
        "ledger",
    )
    print(
        "Verified 1728 observed calls, 56 rejected edits, 14 full detectors and 3 upper-limit cases"
    )


if __name__ == "__main__":
    main()
