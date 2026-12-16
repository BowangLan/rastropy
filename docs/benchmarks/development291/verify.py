"""Offline validation of the three public M17 jobs, including negative controls."""

import json
import re
from copy import deepcopy

from analysis import TIERS, read, series
from run import ARMS, HERE, ROOT, SOURCES, STATIC, canonical, check_routes, grid, m

from docs.benchmarks.development275.schedule import ENV, orders, require, sha

BUILD = "7faf7cb9a29d23cf2c01cbfe23d8e2a51476edba"
JOBS = {
    "medium": "4a7b3abb5823a4158bd7e80de579a615c45f92b4c826fb1e14e9c7dcb0d93370",
    "large": "a8c958eda7410e13d55e211f7df9a5f84ad6d5dd8e61156e331da27de17a0c95",
    "super": "6d88b078862cc61798aeee6cdd07217f88cb9de9c81dad546fdbdc6536158682",
}
SIZES = {"medium": 1995 * 514, "large": 2201 * 943, "super": 2201 * 1800}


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
            mosaic, sampling = row["mosaic"], row["samples"]
            require(len(sampling["nearest"]) == len(sampling["bilinear"]) == n, "detectors")
            for clock in [mosaic, *sampling["nearest"], *sampling["bilinear"]]:
                require(positive(clock["wall"]) and positive(clock["cpu"]), "clocks")
            require(positive(mosaic["rss_kib"]) and positive(sampling["rss_kib"]), "memory")
            require(mosaic["rss_kib"] <= sampling["rss_kib"], "peak decrease")
            stages = mosaic["stages"]
            require(len(stages) == (3 if n == 8 else 2) and all(map(positive, stages)), "stages")
            require(sum(stages) <= mosaic["wall"], "coadd time exceeds total")
            if arm in ARMS[2:]:
                require(mosaic["route"]["misses"] == n, "mosaic misses")
                for phase in ("mosaic", "samples"):
                    route = row[phase]["route"]
                    require(route == rounds[0]["entries"][arm][phase]["route"], "route drift")
        require(
            len({entries[a]["mosaic"]["route"]["peak_bytes"] for a in ARMS[2:]}) == 1,
            "unequal retained payload",
        )


def validate(tier, doc):
    historical = json.loads((grid.HERE / f"{tier}.json").read_bytes())
    observation = doc["reference"]
    require(
        doc["tier"] == tier and observation["mosaic"] == historical["reference"]["mosaic"],
        "science",
    )
    planes = observation["planes"]
    require(len(planes) == m.TIERS[tier], "exposures")
    require(all(p["count"] == SIZES[tier] for p in planes), "sampled positions")
    for name in ("image", "coords", "nearest", "bilinear"):
        values = {p[name] for p in planes}
        require(len(values) == len(planes) and all(map(valid, values)), name)
    require(all(p["nearest"] != p["bilinear"] for p in planes), "interpolation order")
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
        (("entries", "mapping", "samples", "route", "sampled"), 1),
        (("entries", "sample", "mosaic", "route", "sampled"), 0),
        (("entries", "sample", "mosaic", "route", "retained_bytes"), 1),
        (("entries", "sample", "samples", "route", "restored"), False),
        (("entries", "sample", "samples", "nearest", 0, "cpu"), 0),
        (("entries", "sample", "samples", "bilinear", 0, "wall"), 0),
        (("entries", "sample", "samples", "route", "sample_fallbacks"), 1),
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
        sha(archive) == "b3537a5d5b16e435cf1ebcedaae786986425ce4ec6417fc631cf41a0e0cce8c0",
        "seeded run",
    )
    domain = json.loads(archive.read_bytes())
    require(domain["counts"] == dict(positions=3670048, nearest=48, bilinear=48), "cases")
    require(valid(domain["digest"]) and domain["seed"] == 2912026, "outputs")
    record = json.loads((HERE / "upstream.json").read_bytes())
    routes = record["scope"]
    counts = routes.pop("sampled"), routes.pop("sample_fallbacks")
    require(counts == (408, 6498), "upstream dispatch")
    require(record == json.loads((grid.HERE / "upstream.json").read_bytes()), "upstream outcomes")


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
    record = project["sampling_replay"]
    require(record["intervals"] == guide["pairs"], "ledger estimates")
    require(record["median_seconds"] == guide["seconds"], "ledger elapsed time")
    require(record["median_cpu_seconds"] == guide["cpu"], "ledger CPU time")
    qualified = guide["stable"] and guide["pairs"][0]["low"] >= 100
    require(project["qualified_100x_vote"] is qualified, "guide qualification")
    print("Verified 108 visits, 33 negative controls, seeded cases, upstream outcomes and chart")


if __name__ == "__main__":
    main()
