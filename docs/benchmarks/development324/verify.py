"""Verify inputs, both Rust builds, all clocks and the outputs of the archived visits."""

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy
from itertools import pairwise

import campaign as ztf
import sdss
from campaign import HERE, ROOT, require, sha

from docs.benchmarks.development275.schedule import ENV, orders
from scripts.position_charts import CURRENT, SIZES, read

REVISION = "58280dd0050be7cad731ab2bcc28e956aff62628"
NAMES = "e202017f79177603cfbd8f272e73bbc4b128a86b"


def source_check(files, rev, git):
    for path, digest in files.items():
        require(re.fullmatch("[0-9a-f]{64}", digest), "digest")
        if path.startswith("docs/benchmarks/development32"):
            require(sha(ROOT / path) == digest, path)
        if git:
            data = subprocess.check_output(["git", "show", f"{rev}:{path}"], cwd=ROOT)
            require(hashlib.sha256(data).hexdigest() == digest, path)


def verify(doc, tier):
    names = tier == "sdss"
    info = doc["host"]
    require(info["environment"] == ENV and info["python"] == "3.12.16", "versions")
    require(
        len(info["cpus"]) == 1
        and info["schedule"] == sha(HERE.parent / "development275/schedule.py"),
        "CPU or schedule",
    )
    require(info["revision"] == (NAMES if names else REVISION), "revision")
    require(doc["run"] == ("50259038024" if names else "50258026522"), "run")
    arms = sdss.ARMS if names else ztf.ARMS
    series = [list(arms), *orders(arms, 3)] if names else ztf.schedule(tier)
    records = doc["records"]
    require(len(records) == len(series), "rounds")
    stock = records[0]["arms"]["stock"]
    if names:
        require(
            doc["input"] == sdss.SDSS_SHA and re.fullmatch("[0-9a-f]{64}", doc["binary"]), "source"
        )
        require(
            stock["source"] == read("sdss-parity", CURRENT)["source"],
            "names",
        )
        require(
            stock["observed"] == read("sdss-parity", CURRENT)["observed"], "independent SDSS replay"
        )
    else:
        require(doc["tier"] == tier and doc["prior"] == ztf.PRIOR, "tier")
        require(doc["inputs"] == dict(text=ztf.TEXT[tier], parquet=ztf.INPUT), "data")
        require(SIZES[tier] == ztf.TIERS[tier][0], "positions")
        require(
            stock["observed"] == read(tier)["records"][0]["arms"]["stock"]["observed"],
            "historical output",
        )
        bins = doc["binaries"]
        require(set(bins) == {"previous", "current"} and len(set(bins.values())) == 2, "binaries")
        require(all(re.fullmatch("[0-9a-f]{64}", b) for b in bins.values()), "binary digest")
    for i, (record, order) in enumerate(zip(records, series, strict=True)):
        require(record["order"] == order == list(record["arms"]), "order")
        for arm in arms:
            row = record["arms"][arm]
            if names:
                sdss.validate(row, arm, stock, doc["binary"], i == 0)
            else:
                ztf.check(row, stock, arm, bins, i == 0)
    for slot in zip(*series[1:], strict=True):
        require(set(slot) == set(arms) and len(set(Counter(slot).values())) == 1, "positions")
    pairs = Counter(pair for order in series[1:] for pair in pairwise(order))
    require(
        len(pairs) == len(arms) * (len(arms) - 1) and len(set(pairs.values())) == 1, "adjacency"
    )


def challenge(doc, tier):
    changes = [
        (("host", "revision"), ""),
        (("records",), doc["records"][:-1]),
        (("records", 0, "order"), []),
        (("records", 0, "arms", "current", "calls"), {}),
        (("records", 1, "arms", "stock", "observed"), {}),
        (("records", 2, "arms", "control", "binary"), "0" * 64),
    ]
    if tier == "sdss":
        changes.extend(
            [
                (("records", 3, "arms", "fixed", "selected"), 0),
                (("records", 4, "arms", "current", "clocks", 0), 0),
                (("records", 5, "arms", "current", "observed", 4, 3), ""),
            ]
        )
    else:
        changes.extend(
            [
                (("records", 3, "arms", "previous", "binary"), doc["binaries"]["current"]),
                (("records", 4, "arms", "current", "ns", "total", 0), 1),
                (("records", 5, "arms", "current", "observed", "dec", "digest"), ""),
                (("records", 6, "arms", "numeric", "observed", "file"), ""),
            ]
        )
    for path, value in changes:
        bad = deepcopy(doc)
        dest = bad
        for key in path[:-1]:
            dest = dest[key]
        dest[path[-1]] = value
        try:
            verify(bad, tier)
        except ValueError:
            continue
        raise AssertionError(path)
    return len(changes)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    parser.add_argument("--with-sdss", action="store_true")
    args = parser.parse_args()
    files = json.loads((HERE / "digests.json").read_bytes())
    require(set(files) == {f"{k}.json" for k in (*SIZES, "sdss", "sdss-parity", "full")}, "archive")
    for path, digest in files.items():
        require(sha(HERE / path) == digest, path)
    require(read("full", CURRENT) == read("full"), "complete shard")
    src = read("medium", CURRENT)["sources"]
    require(set(src["inputs"]) == {str(p.relative_to(ROOT)) for p in ztf.FILES}, "drivers")
    require(set(src["previous"]) == set(src["current"]) == set(ztf.KERNEL), "sources")
    source_check(src["inputs"] | src["current"], REVISION, args.git)
    source_check(src["previous"], ztf.PRIOR, args.git)
    sd = read("sdss", CURRENT)
    require(set(sd["sources"]) == {str(p.relative_to(ROOT)) for p in sdss.FILES}, "SDSS files")
    local = read("sdss-parity", CURRENT)
    require(
        local["dispatch"] == {"stock": {}, "fixed": {}, "current": {sdss.EVENT: 1}}
        and local["selected"] == 73277
        and local["versions"] == ["7.2.4", "2.5.5"],
        "local SDSS",
    )
    if args.with_sdss:
        require(sha(sdss.SOURCE) == sdss.SDSS_SHA, "SDSS")
        require(
            hashlib.sha256("".join(sdss.names()).encode("ascii")).hexdigest() == local["source"],
            "SDSS names",
        )
    source_check(sd["sources"], NAMES, args.git)
    n = errors = 0
    for tier in (*SIZES, "sdss"):
        doc = read(tier, CURRENT)
        if tier != "sdss":
            require(doc["sources"] == src, "source identity")
        verify(doc, tier)
        errors += challenge(doc, tier)
        n += sum(len(r["arms"]) for r in doc["records"])
    print(n, "matched visits including warmup.", errors, "rejected mutations.")


if __name__ == "__main__":
    main()
