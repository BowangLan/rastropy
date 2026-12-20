"""Reconstruct notebook and release counts independently from the pinned observations."""

import hashlib
import json
import re
from collections import Counter

from checks.public_api.survey import ranking
from docs.benchmarks.development368.collect import (
    FILE,
    GROUPS,
    REVISIONS,
    collection,
    encoded,
    pins,
    require,
)

SOURCES_ID = "be16e8f47841e2a10b470a187e92b526710eb5409b9cb0f2c40b3c7758975408"
FILE_ID = "3dcd16d467b6be6933692e8648456bf07ae81ef29d3500c369d92cf6a79afa93"


def verify_files():
    for path, digest in ((REVISIONS, SOURCES_ID), (FILE, FILE_ID)):
        require(hashlib.sha256(path.read_bytes()).hexdigest() == digest, path.name)


def accepted(rows):
    paths, seen = set(), set()
    for r in rows:
        location = (r["repo"], r["path"])
        require(location not in paths, "duplicate path")
        paths.add(location)
        require(re.fullmatch("[0-9a-f]{40}", r["blob"]) and r["bytes"] > 0, "source")
        collection(r["repo"])
        if "exclude" in r:
            require("calls" not in r and "code" not in r, "excluded code")
            continue
        require(re.fullmatch("[0-9a-f]{64}", r["code"]), "code digest")
        require(type(r["cells"]) is int and r["cells"] > 0, "code cells")
        for num, status in r["review"].items():
            require(1 <= int(num) <= r["cells"], "cell index")
            require(status in ("magic", "unparsed", "filtered"), "review mode")
        for key, count in r["calls"].items():
            require(key.startswith("astropy.") and r["imports"] and not r["wildcard"], "binding")
            require(type(count) is int and count > 0, "site count")
        if r["code"] not in seen:
            yield r
            seen.add(r["code"])


def notebooks():
    verify_files()
    lines = FILE.read_bytes().splitlines()
    rows = [json.loads(line) for line in lines]
    require(all(encoded(r) == s for r, s in zip(rows, lines, strict=True)), "encoding")
    require(
        Counter(r["repo"] for r in rows) == {k: v[1] for k, v in pins().items()},
        "repository totals",
    )
    require(
        Counter(r.get("exclude") for r in rows)
        == {None: 313, "no source": 3, "archived": 6, "template": 1},
        "exclusions",
    )
    result = list(accepted(rows))
    require(len(result) == 313, "distinct code")
    return result


def plain(row):
    return not row["review"] and not row["wildcard"]


def summary():
    items = notebooks()
    packages = {r["target"]: r["count"] for r in ranking()}
    incidence = Counter(t for r in items for t in r["calls"])
    hits = Counter()
    for r in items:
        hits.update(r["calls"])
    require(len(hits) == 99 and sum(hits.values()) == 2031, "direct calls")
    results = {}
    for name in incidence.keys() | packages.keys():
        by_group = [
            sum(name in r["calls"] and collection(r["repo"]) == g for r in items) for g in GROUPS
        ]
        require(sum(by_group) == incidence[name], "notebook count")
        results[name] = dict(
            notebooks=incidence[name],
            sites=hits[name],
            by_group=by_group,
            groups=sum(n > 0 for n in by_group),
            libraries=packages.get(name, 0),
            plain=sum(name in r["calls"] and plain(r) for r in items),
        )
    return dict(
        sorted(
            results.items(),
            key=lambda t: (-t[1]["notebooks"], -t[1]["groups"], -t[1]["sites"], t[0]),
        )
    )


def new_names():
    extra = [k for k, v in summary().items() if not v["libraries"]]
    require(len(extra) == 30, "additional targets")
    return sorted(extra)
