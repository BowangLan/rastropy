"""Recheck matched-host timing, map copies and failure detection."""

import argparse
import hashlib
import json
import subprocess
from collections import Counter
from copy import deepcopy

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development341.verify import (
    BATCH,
    CIRCLE,
    COMPOUND,
    DIRECT,
    EVAL,
    FAST,
    FILES,
    FIT,
    FLUX,
    JOINT,
    KINDS,
    OTHER,
    PREFIX,
    REF,
    REUSE,
    SIG,
    SIZES,
    SLOW,
    WCS,
    hashes,
    positive,
)
from docs.benchmarks.development344.run import GRID, HERE, ROOT, matched, sources

REVISION = "0128059eef6c72d55285ac55a0422a512eae48a8"
JOB = "50356096525"
MAP = "gammapy.RegionNDMap._init_copy|rust|geometry"


def read(name):
    return json.loads((HERE / name).read_bytes())


def validate(doc, index, pinned):
    info = doc["info"]
    require(info["revision"] == REVISION and info["job"] == JOB and info["slot"] == index, "host")
    require(info["sources"] == pinned and len(info["affinity"]) == 1, "identity")
    require(info["python"].startswith("3.12.16") and info["cpu"], "runtime")
    hashes([info["native"], info["wheel"]], 2)
    versions = {k.lower(): v for k, v in info["packages"].items()}
    require("rastropy" not in versions and "ray" not in versions, "isolated import")
    for key, version in (
        ("gammapy", "2.2"),
        ("astropy", "7.2.4"),
        ("numpy", "2.5.5"),
        ("scipy", "1.18.1"),
    ):
        require(versions[key] == version, key)
    rows = doc["results"]
    require(len(rows) == 8, "four arms twice")
    stock = next(r["observed"] for r in rows if r["role"] == "stock")
    require(len(stock["fits"]) == 2 and all(0 < v < 100 for v in stock["fits"]), "fits")
    require(
        stock["snapshots"].keys()
        == json.loads((matched.PRIOR / "checkpoints.json").read_bytes()).keys(),
        "checkpoints",
    )
    hashes(stock["snapshots"].values(), 19)
    hashes(stock["plots"], 8)
    hashes([stock["stdout"], stock["stderr"]], 2)
    require(stock["products"].keys() == FILES, "files")
    hashes(stock["products"].values(), 5)
    require(all(len(w) == 5 for w in stock["warnings"]), "warnings")
    routes = {}
    for i, row in enumerate(rows):
        role = matched.ROLES[matched.ORDERS[index][i % 4]]
        require(row["role"] == role and row["phase"] == ("warm" if i < 4 else "timed"), "schedule")
        active = role in ("current", "previous")
        require(row["native"] == (info["native"] if active else None), "native")
        require(row["observed"] == stock, "same-host observations")
        require(row["raw_files"].keys() == FILES, "original products")
        hashes(row["raw_files"].values(), 5)
        calls = row["calls"]
        require(routes.setdefault(role, calls) == calls, "repeat routes")
        want = OTHER | FLUX | JOINT | {SIG, REF, GRID, BATCH} if active else set()
        if active:
            want.update((CIRCLE, COMPOUND))
            want.update((WCS, DIRECT))
            require(calls[DIRECT] >= calls[WCS] > 0, "copy coverage")
        if role == "current":
            want.add(MAP)
            require(0 < calls[MAP] <= calls[DIRECT], "map copies with WCS")
        copies = row["copies"]
        require(set(copies) == set(map(str, SIZES)), "counts")
        for n, rec in copies.items():
            require(len(rec["times"]) == 2, "batch clocks")
            positive(rec["times"])
            hashes([rec["digest"]], 1)
            require(rec["digest"] == rows[0]["copies"]["256"]["digest"], "copy state")
            require(rec["hits"] == (int(n) if role == "current" else 0), "batch dispatch")
        require(calls.keys() == want, "dispatch")
        positive(calls.values())
        t, scan, slices = row["times"], row["searches"], row["slices"]
        require(len(slices) == 41, "slice count")
        require(len(t) == 109 and len(scan) == 41, "statement and search counts")
        require(all(len(pair) == 2 for pair in t + scan + slices), "clock pairs")
        positive([row["peak_kib"], *(v for pair in t + scan + slices for v in pair)])
        for j in (0, 1):
            require(sum(a[j] for a in scan + slices) <= t[72][j] + t[105][j], "nested clocks")
            require(sum(a[j] for a in slices[:27]) <= t[72][j], "initial slices")
            require(sum(a[j] for a in slices[27:]) <= t[105][j], "regrouped slices")
    prior, cur = routes["previous"], routes["current"]
    require(cur[GRID] > 3000 and cur[REF] == 82, "native coverage")
    require(all(cur[k] == prior[k] for k in prior), "unchanged trial routes")
    require(cur[SLOW] == 4 and cur[FAST] % 4 == 0 and cur[REUSE] == 3 * cur[EVAL], "joint work")
    require(cur[COMPOUND] == 41 * 4 * 2 and cur[CIRCLE] >= 41 * 4 * 5, "region copies")
    require(4 * cur[BATCH] <= cur[FIT + "rust|profile"], "observations")
    require(all(cur[PREFIX + "gammapy|" + kind] == 2 for kind in KINDS), "first evaluation")
    return cur


def reject(doc, index, pins):
    i = next(i for i, r in enumerate(doc["results"]) if r["role"] == "current")
    changes = [
        (("phase",), "timed"),
        (("native",), None),
        (("peak_kib",), -1),
        (("times", 108, 0), 0),
        (("times", 0, 1), -3),
        (("slices",), []),
        (("slices", 0, 0), 10**20),
        (("slices", 40, 1), 0),
        (("calls", COMPOUND), 1),
        (("calls", CIRCLE), 1),
        (("calls", MAP), 1),
        (("calls", WCS), 0),
        (("calls", DIRECT), 1),
        (("copies", "256", "digest"), "f" * 64),
        (("copies", "2048", "times", 0), 0),
        (("copies", "16384", "hits"), 16383),
        (("searches",), []),
        (("searches", 0, 1), 10**20),
        (("searches", 1, 0), -2),
        (("raw_files",), {}),
        (("observed", "fits", 0), -25),
        (("observed", "plots", 3), "a" * 64),
        (("observed", "snapshots"), {}),
        (("observed", "warnings"), [["x"]]),
        (("observed", "products"), {}),
        (("observed", "stdout"), "0" * 64),
        *((("calls", key), 0) for key in sorted(OTHER | FLUX | JOINT | {REF, SIG, GRID, BATCH})),
    ]
    for keys, new in changes:
        bad = deepcopy(doc)
        node = bad["results"][i]
        for key in keys[:-1]:
            node = node[key]
        node[keys[-1]] = new
        try:
            validate(bad, index, pins)
        except ValueError:
            continue
        raise ValueError(f"undetected change {keys}")
    return len(changes)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    files = read("digests.json")
    require(
        files.keys()
        == {
            "audit.json",
            *(f"slot{i}.json" for i in range(8)),
        },
        "archive",
    )
    for path, digest in files.items():
        require(matched.sha(HERE / path) == digest, path)
    pinned = read("slot0.json")["info"]["sources"]
    require(sources().keys() == pinned.keys(), "source set")
    for path, digest in pinned.items():
        if path.startswith("docs/"):
            require(matched.sha(ROOT / path) == digest, path)
        if args.git:
            blob = subprocess.check_output(["git", "show", f"{REVISION}:{path}"], cwd=ROOT)
            require(hashlib.sha256(blob).hexdigest() == digest, path)
    for block in (matched.ORDERS[:4], matched.ORDERS[4:]):
        require(
            all(set(column) == set(matched.ROLES) for column in zip(*block, strict=True)),
            "position",
        )
        pairs = Counter(pair for order in block for pair in zip(order, order[1:]))
        require(len(pairs) == 12 and set(pairs.values()) == {1}, "pairs")
    audit = read("audit.json")
    require(audit["observer"] == matched.sha(HERE / "audit.py"), "observer")
    hashes([audit["native"], audit["records_sha256"], audit["warnings_sha256"]], 3)
    require(audit["copies"] == sum(audit["statements"].values()) == 3395, "copies")
    require(audit["arrays"] == 21033 and audit["memo_entries"] == 219672, "state checks")
    require(audit["graph_nodes"] == 645644 and audit["projections"] == 1, "graph observations")
    rejected = 0
    for i in range(8):
        doc = read(f"slot{i}.json")
        validate(doc, i, pinned)
        rejected += reject(doc, i, pinned)
    print(f"Verified 64 tutorials, 192 copy batches and rejected {rejected} altered records.")


if __name__ == "__main__":
    main()
