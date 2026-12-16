"""Verify the archived GitHub measurements offline and test the rejection paths."""

import json
import re
from copy import deepcopy

from analysis import TIERS, read, series
from run import ARMS, HERE, PREVIOUS, ROOT, SOURCES, canonical, m

from docs.benchmarks.development275.schedule import ENV, orders, require, sha

REVISION = "5354ac75309c1d21511db78a8594744e29e40255"
PUBLIC = {
    "medium": "7ca1429542da52de36b01f5acd318621c9af295cb98e0b4555540713209e4605",
    "large": "dcc549baa3b074af027c3d2b27ea67fb32dc63f50a726bc5ad2d4a4ccf200b3f",
    "super": "d9dd057428d0ad9ef8f4f028c05e49a09636013fd33c73ae4ba7a6f597bfb18f",
}
VERSIONS = dict(
    astropy="7.2.4",
    numpy="2.5.5",
    reproject="0.21.0",
    scipy="1.18.1",
    matplotlib="3.11.2",
    pyvo="1.10.0",
    shapely="2.2.0",
)
GRIDS = {"medium": [1995, 514], "large": [2201, 943], "super": [2201, 1800]}


def valid(s):
    return type(s) is str and re.fullmatch("[0-9a-f]{64}", s)


def positive(v):
    return type(v) is int and v > 0


def mapping(obs, shape):
    require(obs["shape"] == shape and obs["warnings"] == [], "mapping output")
    require(valid(obs["base"]) and len(obs["input"]) == len(set(obs["input"])) == 2, "base")
    require(all(map(valid, obs["input"])) and len(obs["views"]) == 2, "coordinates")
    for view in obs["views"]:
        require(view[:-1] == [shape, [16 * shape[1], 16], "<f8", 256], "strides or flags")
        require(valid(view[-1]), "coordinate bits")


def routes(arm, n, passes, xy, mosaic, grid):
    if arm in ARMS[:2]:
        require(mosaic is None and grid is None, "unexpected accelerator")
        return
    old = arm == "previous"
    limit = (640 if old else 256) * 2**20
    stores = n * (4 if old else 1)
    require(mosaic["stores"] == mosaic["misses"] == stores, "stores")
    require(mosaic["hits"] == stores * (passes - 1), "reuses")
    require(mosaic["evictions"] == mosaic["retained_bytes"] == 0, "exit")
    require(mosaic["fallbacks"] == ({2: 13, 4: 25, 8: 168}[n] if old else 0), "fallbacks")
    require(0 < mosaic["peak_bytes"] <= limit, "mosaic capacity")
    require(grid["hits"] == grid["stores"] == (2 if old else 1), "direct calls")
    require(32 * xy[0] * xy[1] * grid["stores"] < grid["peak_bytes"] <= limit, "grid size")
    require(grid["restored"] is True and mosaic["restored"] is True, "restore")


def observations(tier, d, guide):
    require(d["reference"]["mosaic"] == guide, "historical stock observations")
    mapping(d["reference"]["mapping"], GRIDS[tier])
    expected = m.digest(canonical(d["reference"]))
    passes = 3 if tier == "super" else 2
    require([r["order"] for r in d["samples"]] == orders(ARMS, 2), "rounds")
    for batch in [d["warmup"], *(row["arms"] for row in d["samples"])]:
        require(set(batch) == set(ARMS), "arms")
        for arm, data in batch.items():
            require(data["observed"] == expected, "evidence")
            mosaic, grid = data["mosaic"], data["mapping"]
            stages = mosaic["stages"]
            require(len(stages) == passes and all(map(positive, stages)), "coadds")
            require(sum(stages) <= mosaic["wall"] and positive(mosaic["rss_kib"]), "resource")
            for clock in (mosaic, grid["cold"], grid["hot"]):
                require(positive(clock["wall"]) and positive(clock["cpu"]), "timing")
            routes(arm, m.TIERS[tier], passes, GRIDS[tier], mosaic["route"], grid["route"])


def reject_edits(doc, guide):
    for path, value in (
        (("order", 0), "unknown"),
        (("arms", "current", "observed"), "0" * 64),
        (("arms", "previous", "mosaic", "route", "hits"), 0),
        (("arms", "current", "mosaic", "route", "retained_bytes"), 1),
        (("arms", "control", "mapping", "cold", "wall"), -3),
        (("arms", "current", "mapping", "route", "restored"), False),
    ):
        altered = deepcopy(doc)
        node = altered["samples"][4]
        for part in path[:-1]:
            node = node[part]
        node[path[-1]] = value
        try:
            observations("super", altered, guide)
        except ValueError:
            continue
        raise AssertionError(path)


def audit():
    history = json.loads((HERE.parent / "development269/measurements.json").read_bytes())
    sources = read("medium")["sources"]
    require(set(sources) == set(SOURCES), "sources")
    for path in SOURCES:
        if path.startswith(("docs/", "benchmarks/")):
            require(sha(ROOT / path) == sources[path], path)
    for tier in TIERS:
        d = read(tier)
        file = HERE / f"{tier}.json"
        require(file.read_bytes() == canonical({tier: d}) and sha(file) == PUBLIC[tier], "job")
        require(d["tier"] == tier and d["versions"] == VERSIONS, "packages")
        require(d["previous"] == PREVIOUS and d["sources"] == sources, "build")
        require(d["inputs"] == {k: v["sha256"] for k, v in m.manifest().items()}, "inputs")
        host = d["host"]
        require(host["revision"] == REVISION and host["python"] == "3.12.16", "revision")
        require(len(host["cpus"]) == 1 and host["environment"] == ENV, "isolation")
        require(host["schedule"] == sha(HERE.parent / "development275/schedule.py"), "design")
        packages = d["packages"]
        require(packages["stock"] is packages["control"] is None, "controls")
        binaries = {packages[a] for a in ARMS[2:]}
        require(len(binaries) == 2 and all(map(valid, binaries)), "binaries")
        observations(tier, d, history["observations"][tier])
    reject_edits(read("super"), history["observations"]["super"])


def main():
    audit()
    records = series()
    html = (HERE / "results.html").read_text()
    match = re.search(r'<script id="records" type="application/json">(.+?)</script>', html)
    require(match and json.loads(match[1]) == records, "chart")
    require(all(r["stable"] for r in records), "unstable control")
    full = next(r for r in records if r["mode"] == "mosaic" and r["tier"] == "super")
    require(full["pairs"][0]["low"] < 100, "recheck vote")
    print("Verified 108 interpreters, 216 direct mappings, 6 rejection cases and chart data")


if __name__ == "__main__":
    main()
