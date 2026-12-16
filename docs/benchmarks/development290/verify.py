"""Offline validation of the three public M17 jobs, including negative controls."""

import json
import re
from copy import deepcopy

from analysis import TIERS, read, series
from run import ARMS, HERE, ROOT, SOURCES, STATIC, canonical, check_routes, m, serial

from docs.benchmarks.development275.schedule import ENV, orders, require, sha

BUILD = "1c4dc12bb008d9109d51f62816d4e4f163ed1407"
JOBS = {
    "medium": "1b9d12598acf79b658708ad71a378368a46b0c32a2be3c37fcbf0774b9eb69e5",
    "large": "80810a79aaf05001c74b7752f75f463ee1f5491be6841f8357e081dad5a21d3b",
    "super": "b4c334bbfb5e1b8022c4e7e00e0b57daa6334fae24b60826a68b7e72abd29020",
}


def valid(s):
    return type(s) is str and re.fullmatch("[0-9a-f]{64}", s)


def positive(t):
    return type(t) is int and t > 0


def observations(tier, doc):
    n = m.TIERS[tier]
    cpus = doc["host"]["cpus"]
    expected = m.digest(canonical(doc["reference"]))
    rounds = doc["rounds"]
    require([r["order"] for r in rounds] == [list(ARMS), *orders(ARMS, 2)], "schedule")
    for visit in rounds:
        entries = visit["entries"]
        require(set(entries) == set(ARMS), "arms")
        for arm, row in entries.items():
            require(row["arm"] == arm and row["cpus"] == cpus, "worker identity")
            require(row["versions"] == doc["versions"], "version drift")
            require(row["binary"] == (None if arm in ARMS[:2] else doc["binary"]), "wheel")
            require(row["observed"] == expected, "reference mismatch")
            check_routes(arm, tier, row, cpus)
            mosaic, grid, changing = row["mosaic"], row["mapping"], row["changing"]
            require(len(changing["calls"]) == n, "detectors")
            for clock in [mosaic, grid["cold"], grid["hot"], *changing["calls"]]:
                require(positive(clock["wall"]) and positive(clock["cpu"]), "clocks")
            require(positive(mosaic["rss_kib"]) and positive(changing["rss_kib"]), "memory")
            require(mosaic["rss_kib"] <= changing["rss_kib"], "peak decrease")
            stages = mosaic["stages"]
            require(len(stages) == (3 if n == 8 else 2) and all(map(positive, stages)), "stages")
            require(sum(stages) <= mosaic["wall"], "coadd time exceeds total")
            if arm in ARMS[2:]:
                require(mosaic["route"]["misses"] == n, "mosaic misses")
                for phase in ("mosaic", "mapping", "changing"):
                    route = row[phase]["route"]
                    require(route == rounds[0]["entries"][arm][phase]["route"], "route drift")
        for phase in ("mosaic", "mapping"):
            require(
                len({entries[a][phase]["route"]["peak_bytes"] for a in ARMS[2:]}) == 1,
                "unequal retained payload",
            )


def validate(tier, doc):
    historical = json.loads((serial.HERE / f"{tier}.json").read_bytes())[tier]
    require(doc["tier"] == tier and doc["reference"] == historical["reference"], "science")
    require(doc["versions"] == historical["versions"], "dependencies")
    require(doc["inputs"] == {f: s["sha256"] for f, s in m.manifest().items()}, "FITS inputs")
    require(valid(doc["wheel"]) and valid(doc["binary"]), "build digests")
    host = doc["host"]
    cpus = host["cpus"]
    require(host["environment"] == ENV and host["python"] == "3.12.16", "environment")
    require(sorted(set(cpus)) == cpus and 2 <= len(cpus) <= 4, "affinity")
    require(
        set(doc["sources"]) == set(SOURCES) and all(map(valid, doc["sources"].values())), "files"
    )
    for name in STATIC:
        require(doc["sources"][name] == sha(ROOT / name), name)
    observations(tier, doc)


def edits(tier, doc):
    for path, bad in (
        (("order", 0), "other"),
        (("entries", "control", "binary"), doc["binary"]),
        (("entries", "stock", "observed"), "0" * 64),
        (("entries", "serial", "mapping", "route", "max_partitions"), 2),
        (("entries", "parallel", "mosaic", "route", "parallel"), 0),
        (("entries", "parallel", "mapping", "route", "restored"), False),
        (("entries", "parallel", "mapping", "hot", "cpu"), 0),
        (("entries", "parallel", "changing", "route", "hits"), 2),
        (("entries", "parallel", "changing", "route", "fallbacks"), 1),
        (("entries", "parallel", "changing", "route", "retained_bytes"), 1),
        (("entries", "stock", "mosaic", "stages", 0), -1),
    ):
        changed = deepcopy(doc)
        p = changed["rounds"][-1]
        for key in path[:-1]:
            p = p[key]
        p[path[-1]] = bad
        try:
            observations(tier, changed)
        except ValueError:
            continue
        raise AssertionError(path)


def independent():
    archive = HERE / "domain.json"
    require(
        sha(archive) == "98381e69c55bbe5b27cce9399351fb5c8ada4e7f6ed92d3ad0636532ff381977",
        "seeded run",
    )
    domain = json.loads(archive.read_bytes())
    require(domain["positions"] == 18712350 and domain["cases"] == 36, "cases")
    require(domain["partitions"]["default"] == {"1": 3, "2": 9, "3": 24}, "partitions")
    require(valid(domain["digest"]) and domain["seed"] == 2902026, "outputs")
    require(
        (HERE / "upstream.json").read_bytes() == (serial.HERE / "upstream.json").read_bytes(),
        "upstream results",
    )


def main():
    for tier in TIERS:
        doc = read(tier)
        path = HERE / f"{tier}.json"
        require(sha(path) == JOBS[tier] and path.read_bytes() == canonical(doc), "archive digest")
        require(doc["host"]["revision"] == BUILD, "revision")
        require(doc["sources"] == read("medium")["sources"], "source drift")
        validate(tier, doc)
        edits(tier, doc)
    independent()
    data = series()
    html = (HERE / "results.html").read_text()
    match = re.search(r'<script id="records" type="application/json">(.+?)</script>', html)
    require(match and json.loads(match[1]) == data, "plotted values")
    guide = next(r for r in data if r["tier"] == "super" and r["mode"] == "mosaic")
    ledger = json.loads((ROOT / "docs/workflow-notes/project-results.json").read_bytes())
    project = next(p for p in ledger["projects"] if p["id"] == "reproject_m17_mosaic")
    record = project["parallel_replay"]
    require(record["intervals"] == guide["pairs"], "ledger estimates")
    require(record["median_seconds"] == guide["seconds"], "ledger elapsed time")
    require(record["median_cpu_seconds"] == guide["cpu"], "ledger CPU time")
    qualified = guide["stable"] and guide["pairs"][0]["low"] >= 100
    require(project["qualified_100x_vote"] is qualified, "guide qualification")
    print("Verified 108 visits, 33 negative controls, seeded cases, upstream outcomes and chart")


if __name__ == "__main__":
    main()
