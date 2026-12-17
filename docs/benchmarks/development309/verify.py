"""Cross-check timing records, local scientific results, schedules and intervals."""

import argparse
import json
import re
import subprocess
from copy import deepcopy
from pathlib import Path

from analysis import read, summarize
from run import (
    ARMS,
    BLOCKS,
    CASES,
    CATALOG,
    HERE,
    ROOT,
    SIZES,
    SOURCES,
    batch,
    canonical,
    digest,
    expected,
    orders,
    require,
    sha,
)

from docs.benchmarks.development275.schedule import ENV

REVISION = "95f48385673f1e18fbfb50c2d7c01c40b09bdbb0"
REFERENCE = "fdf9be606aeda33953e3b6c15d64184eeac640f0a12412b89ab0b8d1b1771f15"
VERSIONS = ["7.2.4", "2.5.5", "1.18.1"]


def valid(x):
    return isinstance(x, str) and re.fullmatch("[0-9a-f]{64}", x)


def positive(x):
    return type(x) is int and x > 0


def runtime(host, published):
    require(host["environment"] == ENV and host["python"] == "3.12.16", "environment")
    require(len(host["cpus"]) == 1 and host["cpus"][0] >= 0 and host["model"], "cpu")
    require(host["schedule"] == sha(HERE.parent / "development275" / "schedule.py"), "schedule")
    require("Linux" in host["platform"] and "x86_64" in host["platform"], "platform")
    if published:
        require(host["revision"] == REVISION, "revision")


def local_records():
    docs = json.loads((HERE / "local.json").read_bytes())
    require(set(docs) == set(BLOCKS), "local records")
    for tier, doc in docs.items():
        prof = doc["profile"]
        runtime(prof["host"], True)
        n, groups, _, volume = SIZES[tier]
        sizes = prof["sizes"]
        require(
            len(sizes) == groups and sum(sizes) == n and max(sizes) == 7441 and min(sizes) >= 2,
            "sizes",
        )
        require(sum(8 * x * (x - 1) for x in sizes) == volume, "matrix bytes")
        require(prof["inputs"] == CATALOG and prof["astropy"] == REFERENCE, "catalogue and oracle")
        require(
            prof["versions"] == VERSIONS
            and all(valid(prof[k]) for k in ("z", "short", "residual")),
            "input",
        )
        gate = doc["gate"]
        require(set(gate) == set(CASES), "local cases")
        require(gate["survey"]["rows"] == 3 * groups and valid(gate["survey"]["table"]), "export")
        require(len(gate["survey"]["fields"]) == 9, "columns")
        for k in CASES[1:]:
            require(
                gate[k]["strides"] == [8] and len(bytes.fromhex(gate[k]["raw"])) == 40, "prepared"
            )
        require(set(doc["workers"]) == {"stock", "current", "stream"}, "arms")
        for a, v in doc["workers"].items():
            require(v["result"] == digest(canonical(gate)), "worker output")
            require(valid(v["binary"]) if a == "current" else v["binary"] is None, "isolation")
    return docs


def check(tier, doc, replay, sources, published):
    require(doc["tier"] == tier, "tier")
    runtime(doc["host"], published)
    require(doc["sources"] == sources, "measured files")
    require(doc["gate"] == replay["gate"], "independent outcomes")
    processes = doc["processes"]
    require(set(processes) == set(ARMS), "arms")
    ids = [p["pid"] for p in processes.values()]
    require(len(set(ids)) == 4 and all(map(positive, ids)), "worker ids")
    for arm, p in processes.items():
        require(p["host"] == doc["host"], "host")
        require(valid(p["binary"]) if arm == "current" else p["binary"] is None, "wheel")
        for k, v in replay["profile"].items():
            if k != "host":
                require(p[k] == v, "profile")
    schedule = orders(ARMS, BLOCKS[tier])
    require(len(schedule) == len(doc["samples"]), "rounds")
    peak = {a: 0 for a in ARMS}
    calls = 0
    for i, order in enumerate([list(ARMS)] + schedule):
        trace = i == 0
        if trace:
            arms = doc["warmup"]
        else:
            row = doc["samples"][i - 1]
            require(row["order"] == order, "run order")
            arms = row["arms"]
        require(set(arms) == set(ARMS), "complete arm set")
        for arm in order:
            require(set(arms[arm]) == set(CASES), "case set")
            for k in CASES:
                x = arms[arm][k]
                require(set(x) == {"count", "output", "calls", "wall", "cpu", "rss_kib"}, "fields")
                require(x["calls"] == (expected(arm, tier, k) if trace else {}), "trace")
                require(
                    positive(x["count"]) and x["count"] == (1 if trace else batch(arm, tier, k)),
                    "batch",
                )
                require(x["output"] == digest(canonical(doc["gate"][k])), "result")
                require(positive(x["wall"]) and positive(x["cpu"]), "time")
                require(x["cpu"] <= x["wall"] + 1_000_000, "single CPU clock relationship")
                require(positive(x["rss_kib"]) and x["rss_kib"] >= peak[arm], "high water mark")
                peak[arm] = x["rss_kib"]
                calls += x["count"]
    return calls


def alterations():
    def sample(x):
        return x["samples"][0]["arms"]["current"]["mean"]

    return [
        lambda x: x["samples"].pop(),
        lambda x: x["samples"][0]["order"].reverse(),
        lambda x: x["warmup"]["current"]["survey"]["calls"].clear(),
        lambda x: x["warmup"].pop("stream"),
        lambda x: x["sources"].pop(SOURCES[0]),
        lambda x: x["host"].update(cpus=[0, 1]),
        lambda x: x["processes"]["control"].update(binary="0" * 64),
        lambda x: x["processes"]["stream"].update(pid=x["processes"]["stock"]["pid"]),
        lambda x: x["processes"]["current"].update(short="1" * 64),
        lambda x: x["gate"]["survey"].update(table="0" * 64),
        lambda x: x["gate"]["median"].update(raw="0" * 80),
        lambda x: sample(x).update(wall=-1),
        lambda x: sample(x).update(count=1),
        lambda x: sample(x).update(output="0" * 64),
        lambda x: sample(x).update(cpu=sample(x)["wall"] + 2_000_000),
        lambda x: sample(x).update(calls={"trace": 1}),
        lambda x: sample(x).update(rss_kib=1),
    ]


def audit(tier, doc, local, sources, published):
    n = check(tier, doc, local, sources, published)
    bad = alterations()
    for change in bad:
        copy = deepcopy(doc)
        change(copy)
        try:
            check(tier, copy, local, sources, published)
        except ValueError:
            continue
        raise AssertionError("alteration passed")
    print(tier, n, "calls verified,", len(bad), "altered records rejected")
    return n


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--records", type=Path)
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    pins = json.loads((HERE / "pins.json").read_bytes()) if args.records is None else {}
    local = local_records()
    published = args.records is None
    sources = read("medium")["sources"]
    require(set(sources) == set(SOURCES) and all(map(valid, sources.values())), "source set")
    if args.git:
        for path, expected_hash in sources.items():
            raw = subprocess.check_output(["git", "show", f"{REVISION}:{path}"], cwd=ROOT)
            require(digest(raw) == expected_hash, path)
    docs = {}
    for tier in BLOCKS:
        if published:
            path = HERE / f"{tier}.json"
            require(sha(path) == pins[tier]["file"], "pinned archive")
            require(digest(path.read_bytes().rstrip(b"\n")) == pins[tier]["job_output"], "job hash")
            docs[tier] = read(tier)
        else:
            path = args.records / f"{tier}.json"
            if path.exists():
                docs[tier] = json.loads(path.read_bytes())

    def measured_sources(doc):
        if published or doc["sources"] == sources:
            return sources
        # The public recovery workflow changes only the input download.
        # Permit the local transport scripts for a fresh replay. All timing
        # and library files must still match the original measured sources.
        current = dict(sources)
        for path in (
            ".github/workflows/sdss-jackknife.yml",
            "docs/benchmarks/development309/measure.sh",
        ):
            current[path] = sha(ROOT / path)
        return current

    total = sum(audit(t, v, local[t], measured_sources(v), published) for t, v in docs.items())
    require(total > 0, "no records")
    if published:
        for tier in BLOCKS:
            path = HERE / "validation" / f"{tier}.json"
            require(sha(path) == pins[tier]["local"], "local timing file")
            record = json.loads(path.read_bytes())
            require(
                record["processes"]["current"]["binary"]
                == local[tier]["workers"]["current"]["binary"],
                "local build",
            )
            total += audit(tier, record, local[tier], sources, True)
        for path, h in pins["support"].items():
            require(sha(HERE / path) == h, path)
        page = (HERE / "results.html").read_text()
        match = re.search(r'<script id="records" type="application/json">(.+?)</script>', page)
        require(match and json.loads(match[1]) == summarize(docs), "chart values")
        print(total, "calls including warmups")


if __name__ == "__main__":
    main()
