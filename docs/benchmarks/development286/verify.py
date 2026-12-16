"""Offline evidence and reporting checks for all first-pass M17 jobs."""

import json
import re
from copy import deepcopy

from analysis import TIERS, read, series
from run import ARMS, HERE, PREVIOUS, ROOT, SOURCES, canonical, m, prior

from docs.benchmarks.development275.schedule import ENV, orders, require, sha

BUILD = "8ffeda33305c4fa6e8311678453a49d4748518bc"
JOBS = {
    "medium": "42bbd01fad9d7f9dcc4ab5eee7fff4432e1ed7e6080bef7fca43f283d8853a24",
    "large": "27a65141e51cc28c228ab920eb737354dc930cc23dcfa22d2bfda17ce875658b",
    "super": "f0cc107208e8fff4c9f9070f9d05574ad748a27a24e3a13b7cb54e433fd0a8df",
}


def valid(s):
    return type(s) is str and re.fullmatch("[0-9a-f]{64}", s)


def positive(t):
    return type(t) is int and t > 0


def check_routes(arm, n, mosaic, mapping, changing):
    if arm in ARMS[:2]:
        require(mosaic is mapping is changing is None, "stock dispatch")
        return
    projected = arm == "current"
    for route in (mosaic, mapping, changing):
        require(route["restored"] is True, "unrestored scope")
    require(mosaic["stores"] == mosaic["misses"] == n, "saved grids")
    require(mosaic["hits"] == n * (2 if n == 8 else 1), "mosaic hits")
    require(mosaic["projected"] == n * projected and mosaic["fallbacks"] == 0, "mosaic route")
    require(mosaic["retained_bytes"] == mosaic["evictions"] == 0, "memory")
    require(
        mapping["stores"] == mapping["hits"] == 1 and mapping["projected"] == int(projected), "pair"
    )
    require(all(0 < r["peak_bytes"] <= 256 * 2**20 for r in (mosaic, mapping)), "cache")
    require(changing["stores"] == changing["hits"] == changing["peak_bytes"] == 0, "uncached")
    require(
        changing["projected"] == n * projected and changing["fallbacks"] == n * (not projected),
        "detectors",
    )


def observations(tier, d, history):
    n = m.TIERS[tier]
    reference = d["reference"]
    require(set(reference) == {"mosaic", "mapping", "detectors"}, "observations")
    for name in ("mosaic", "mapping"):
        require(reference[name] == history["reference"][name], "reference drift")
    hashes = reference["detectors"]
    require(len(set(hashes)) == len(hashes) == n and all(map(valid, hashes)), "detectors")
    require(hashes[0] == reference["mapping"]["base"], "first detector")
    expected = m.digest(canonical(reference))
    require([s["order"] for s in d["samples"]] == orders(ARMS, 2), "orders")
    for visit in [d["warmup"], *(s["arms"] for s in d["samples"])]:
        require(set(visit) == set(ARMS), "missing roles")
        for arm, data in visit.items():
            require(data["observed"] == expected, "observed output")
            main, grid, other = data["mosaic"], data["mapping"], data["changing"]
            check_routes(arm, n, main["route"], grid["route"], other["route"])
            require(positive(main["rss_kib"]) and main["rss_kib"] <= other["rss_kib"], "peak RSS")
            require(len(other["calls"]) == n, "missing detector")
            for clock in [main, grid["cold"], grid["hot"], *other["calls"]]:
                require(positive(clock["wall"]) and positive(clock["cpu"]), "clocks")
            stages = main["stages"]
            require(len(stages) == (3 if n == 8 else 2) and all(map(positive, stages)), "stage")
            require(sum(stages) <= main["wall"], "stage sum")
        for name in ("mosaic", "mapping"):
            peaks = {visit[arm][name]["route"]["peak_bytes"] for arm in ARMS[2:]}
            require(len(peaks) == 1, "cache payloads differ")


def edits(tier, d, history):
    for path, bad in (
        (("order", 0), "other"),
        (("arms", "current", "observed"), "0" * 64),
        (("arms", "current", "mosaic", "route", "projected"), 0),
        (("arms", "current", "mapping", "route", "restored"), False),
        (("arms", "previous", "changing", "route", "hits"), 1),
        (("arms", "current", "changing", "route", "peak_bytes"), 1),
        (("arms", "current", "changing", "route", "projected"), 0),
        (("arms", "control", "changing", "calls", 0, "wall"), 0),
        (("arms", "stock", "changing", "calls"), []),
    ):
        copy = deepcopy(d)
        item = copy["samples"][1]
        for key in path[:-1]:
            item = item[key]
        item[path[-1]] = bad
        try:
            observations(tier, copy, history)
        except ValueError:
            continue
        raise AssertionError(path)


def audit(tier):
    d = read(tier)
    path = HERE / f"{tier}.json"
    require(sha(path) == JOBS[tier] and path.read_bytes() == canonical({tier: d}), "archive digest")
    history = json.loads((prior.HERE / f"guard-{tier}.json").read_bytes())[tier]
    require(d["tier"] == tier and d["previous"] == PREVIOUS, "selection")
    require(d["versions"] == dict(history["versions"], pyerfa="2.0.1.5"), "libraries")
    require(d["inputs"] == {k: v["sha256"] for k, v in m.manifest().items()}, "input bytes")
    require(
        set(d["sources"]) == set(SOURCES) and d["sources"] == read("medium")["sources"], "sources"
    )
    for file in SOURCES:
        if file.startswith(("docs/", "benchmarks/")):
            require(sha(ROOT / file) == d["sources"][file], file)
    host = d["host"]
    require(host["python"] == "3.12.16" and host["revision"] == BUILD, "build")
    require(len(host["cpus"]) == 1 and host["environment"] == ENV, "isolation")
    require(host["schedule"] == sha(HERE.parent / "development275/schedule.py"), "schedule")
    modules = d["packages"]
    require(modules["stock"] is modules["control"] is None, "unmodified controls")
    require(
        modules["previous"] != modules["current"] and all(valid(modules[k]) for k in ARMS[2:]),
        "binaries",
    )
    observations(tier, d, history)
    edits(tier, d, history)


def independent():
    archive = HERE / "domain.json"
    require(
        sha(archive) == "7213e408774d060a5e1bd136bfd967f20d6ea1bc2e2b1432000cd377b2e7c1d0",
        "seeded run archive",
    )
    domain = json.loads(archive.read_bytes())
    require(
        domain["seed"] == 2862026
        and domain["counts"] == dict(direct=128, scoped=128, positions=11252736),
        "differential set",
    )
    require(valid(domain["digest"]), "domain output")
    stock = json.loads((prior.HERE / "tests-stock.json").read_bytes())
    current = json.loads((HERE / "upstream.json").read_bytes())
    route = current.pop("scope")
    require(current == stock and stock["exit_code"] == 0, "upstream")
    require(
        route
        == dict(
            fallbacks=3514, hits=0, misses=0, projected=0, retained_bytes=0, restored=True, stores=0
        ),
        "fallbacks",
    )


def main():
    for tier in TIERS:
        audit(tier)
    independent()
    data = series()
    html = (HERE / "results.html").read_text()
    match = re.search(r'<script id="records" type="application/json">(.+?)</script>', html)
    require(match and json.loads(match[1]) == data, "interactive estimates")
    guide = next(r for r in data if r["tier"] == "super" and r["mode"] == "mosaic")
    projects = json.loads((ROOT / "docs/workflow-notes/project-results.json").read_bytes())
    result = next(p for p in projects["projects"] if p["project"] == "reproject")
    require(result["projection_replay"]["intervals"] == guide["pairs"], "ledger estimate")
    require(result["projection_replay"]["median_seconds"] == guide["seconds"], "ledger time")
    require(guide["pairs"][0]["low"] < 100 and result["qualified_100x_vote"] is False, "vote")
    print("Verified 108 workers, 504 uncached detector maps, 27 negative checks and all reports")


if __name__ == "__main__":
    main()
