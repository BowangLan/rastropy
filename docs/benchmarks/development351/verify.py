"""Recheck matched-host timing, Minuit batching and failure detection."""

import argparse
import gzip
import hashlib
import json
import math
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
    SLOW,
    WCS,
    hashes,
    positive,
)
from docs.benchmarks.development351.run import GRID, HERE, ROOT, matched, sources

REVISION = "94d2fb8f83d00f3e57d859bc378b71c3f2b6dc6d"
JOB = "50386205479"
SCANS = "87d66be5d4115a5cb6977f5cc4c468f407c40682"
SCAN_JOB = "50386468678"
SIZES = (4, 32, 256)
MINUIT = "gammapy.Datasets.stat_sum|rust|minuit norm"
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
        ("iminuit", "2.33.0"),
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
            want.add(MAP)
            require(0 < calls[MAP] <= calls[DIRECT], "map copy coverage")
        optimizations = row["optimizations"]
        require(len(optimizations) == 132, "optimizer count")
        require({v[0] for v in optimizations} == {71, 104}, "optimizer cells")
        require(all(len(v) == 4 for v in optimizations), "optimizer fields")
        positive([x for v in optimizations for x in v[1:]])
        require(
            [(v[0], v[3]) for v in optimizations]
            == [(v[0], v[3]) for v in rows[0]["optimizations"]],
            "optimizer evaluations",
        )
        if role == "current":
            want.add(MINUIT)
            require(
                0 < calls[MINUIT] <= sum(v[3] for v in optimizations) - len(optimizations),
                "trial count",
            )
        require(calls.keys() == want, "dispatch")
        positive(calls.values())
        t, scan, slices = row["times"], row["searches"], row["slices"]
        require(len(slices) == 41, "slice count")
        require(len(t) == 109 and len(scan) == 41, "statement and search counts")
        require(all(len(pair) == 2 for pair in t + scan + slices), "clock pairs")
        positive([row["peak_kib"], *(v for pair in t + scan + slices for v in pair)])
        for j in (0, 1):
            for cell in (71, 104):
                require(
                    sum(v[1 + j] for v in optimizations if v[0] == cell) < t[cell + 1][j],
                    "nested fits",
                )
            require(sum(a[j] for a in scan + slices) <= t[72][j] + t[105][j], "nested clocks")
            require(sum(a[j] for a in slices[:27]) <= t[72][j], "initial slices")
            require(sum(a[j] for a in slices[27:]) <= t[105][j], "regrouped slices")
    prior, cur = routes["previous"], routes["current"]
    require(cur[GRID] > 3000 and cur[REF] == 82, "native coverage")
    unchanged = (
        JOINT
        | FLUX
        | {
            GRID,
            SIG,
            REF,
            BATCH,
            CIRCLE,
            COMPOUND,
            MAP,
            WCS,
            DIRECT,
            FIT + "rust|profile",
            FIT + "gammapy|reference",
        }
    )
    require(all(cur[k] == prior[k] for k in unchanged), "unchanged trials and copies")
    for name in ("gammapy|reference", "rust|shared variance"):
        key = "gammapy.Datasets.models|" + name
        require(cur[key] < prior[key], "model access count")
    require(cur[SLOW] == 4 and cur[FAST] % 4 == 0 and cur[REUSE] == 3 * cur[EVAL], "joint work")
    require(cur[COMPOUND] == 41 * 4 * 2 and cur[CIRCLE] >= 41 * 4 * 5, "region copies")
    require(4 * (cur[BATCH] + cur[MINUIT]) <= cur[FIT + "rust|profile"], "observations")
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
        (("calls", MAP), 0),
        (("calls", WCS), 0),
        (("calls", DIRECT), 1),
        (("calls", MINUIT), 10**10),
        (("optimizations",), []),
        (("optimizations", 0, 0), 27),
        (("optimizations", 1, 2), -1),
        (("optimizations", 2, 3), 1),
        (("optimizations", 5, 1), 10**20),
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


def scale(doc, n, pinned):
    info = doc["info"]
    require(info["n"] == n and info["revision"] == SCANS and info["job"] == SCAN_JOB, "scan job")
    require(info["sources"] == pinned and info["python"] == "3.12.16" and info["cpu"], "scan host")
    hashes([info["native"]], 1)
    positive([info["peak_kib"]])
    ref = doc["rounds"][0][0]["observed"]
    hashes([ref["digest"]], 1)
    require(
        info["versions"] == ["2.2", "7.2.4", "2.5.5", "1.18.1", "2.33.0"]
        and len(info["affinity"]) == 1,
        "software and affinity",
    )
    require(
        ref["message"] == "Optimization terminated successfully." and not ref["warnings"],
        "fit status",
    )
    require(all(math.isfinite(float.fromhex(ref[k])) for k in ("stat", "value")), "finite results")
    positive([ref["nfev"]])
    routes = {}
    orders = ["ABCD", *matched.ORDERS]
    require(len(doc["rounds"]) == len(orders), "scan count")
    for group, order in zip(doc["rounds"], orders, strict=True):
        require([row["arm"] for row in group] == list(order), "scan schedule")
        for row in group:
            require(row["observed"] == ref and len(row["ns"]) == 2, "scan observations")
            positive(row["ns"])
            c = row["calls"]
            arm = row["arm"]
            require(routes.setdefault(arm, c) == c, "same routes")
            if arm in ("C", "D"):
                want = {
                    FIT + "gammapy|reference",
                    FIT + "rust|profile",
                    "gammapy.Datasets.models|gammapy|reference",
                    "gammapy.Datasets.models|rust|shared variance",
                    "gammapy.Covariance.get_subcovariance|rust|",
                    "gammapy.Covariance.set_subcovariance|rust|",
                }
                if arm == "D":
                    want.add(MINUIT)
                    require(0 < c.get(MINUIT, 0) < ref["nfev"], "batch trials")
                require(c.keys() == want, "fit dispatch")
                positive(c.values())
                require(
                    c[FIT + "gammapy|reference"] + c[FIT + "rust|profile"] == n * (ref["nfev"] + 1),
                    "individual trials",
                )
            else:
                require(not c, "stock dispatch")
    for key in (FIT + "gammapy|reference", FIT + "rust|profile"):
        require(routes["C"][key] == routes["D"][key], "per-spectrum routes")


def scans(pinned, history):
    records = read("scale-4.json")["info"]["sources"]
    extra = [
        HERE / "scaling.py",
        HERE / "scaling.sh",
        HERE / "SCALING.md",
        ROOT / ".github/workflows/crab-minuit-size.yml",
    ]
    require(
        records.keys() == pinned.keys() | {str(f.relative_to(ROOT)) for f in extra}, "scan sources"
    )
    for path, h in records.items():
        if path.startswith("docs/"):
            require(matched.sha(ROOT / path) == h, path)
        if history:
            blob = subprocess.check_output(["git", "show", f"{SCANS}:{path}"], cwd=ROOT)
            require(hashlib.sha256(blob).hexdigest() == h, path)
    for n in SIZES:
        doc = read(f"scale-{n}.json")
        scale(doc, n, records)
        for key in ("arm", "calls", "observed", "ns"):
            bad = deepcopy(doc)
            bad["rounds"][1][-1][key] = [] if key == "ns" else {}
            try:
                scale(bad, n, records)
            except ValueError:
                continue
            raise ValueError("undetected scan change " + key)


def check_trials(audit):
    def digest(value):
        raw = json.dumps(value, sort_keys=True, allow_nan=False).encode()
        return hashlib.sha256(raw).hexdigest()

    stock, current = (
        json.loads(gzip.decompress((HERE / f"{arm}.json.gz").read_bytes()))
        for arm in ("stock", "current")
    )
    require(stock.pop("calls") == {} and current.pop("calls") == audit["calls"], "audit routes")
    require(stock == current, "trial observations")
    require(stock["searches"] == audit["searches"], "trace boundaries")
    require(digest(stock["warnings"]) == audit["warnings"], "trace warnings")
    rows = stock["rows"]
    fields = {"aliases", "trial", "covariance", "maps", "total"}
    require(len(rows) == audit["trials"], "trace length")
    require(all(r.keys() == fields and len(r["maps"]) == 4 for r in rows), "trace fields")
    require({k: digest([r[k] for r in rows]) for k in fields} == audit["columns"], "columns")
    pilot = read("pilot.json")
    require(pilot["role"] == "current" and pilot["calls"] == audit["calls"], "local pilot")
    require(
        [(v[0], v[3]) for v in pilot["optimizations"]]
        == [(i, stop - start) for i, _, start, stop in audit["searches"]],
        "local independent evaluation counts",
    )
    tests = read("suite.json")
    require(len({t for t, _, _ in tests}) == 29, "upstream tests")
    require(
        Counter((phase, result) for _, phase, result in tests)
        == {
            ("setup", "passed"): 24,
            ("call", "passed"): 24,
            ("teardown", "passed"): 29,
            ("setup", "skipped"): 5,
        },
        "upstream outcomes",
    )
    hashes(read("fixtures.json").values(), 11)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    files = read("digests.json")
    require(
        files.keys()
        == {
            "audit.json",
            "stock.json.gz",
            "current.json.gz",
            "suite.json",
            "pilot.json",
            "fixtures.json",
            *(f"scale-{n}.json" for n in SIZES),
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
    require(audit["audit_sha256"] == matched.sha(HERE / "audit.py"), "observer")
    hashes([audit["warnings"], *audit["columns"].values()], 6)
    end = 0
    for cell, method, start, stop in audit["searches"]:
        require(
            cell in (71, 104) and method == "optimize" and start == end < stop, "trial boundaries"
        )
        end = stop
    require(end == audit["trials"] == 2690 and audit["observations"] == 4 * end, "audit totals")
    require(len(audit["searches"]) == 132 and audit["calls"][MINUIT] == 2556, "audit coverage")
    check_trials(audit)
    scans(pinned, args.git)
    rejected = 0
    for i in range(8):
        doc = read(f"slot{i}.json")
        validate(doc, i, pinned)
        rejected += reject(doc, i, pinned)
    print(
        f"Verified 64 tutorials, 108 optimization visits and rejected {rejected} altered records."
    )


if __name__ == "__main__":
    main()
