"""Recheck matched-host timing, the separate state audit and failure detection."""

import argparse
import hashlib
import json
import math
import re
import subprocess
from collections import Counter
from copy import deepcopy

from run import GRID, HERE, ROOT, matched, sources

from docs.benchmarks.development275.schedule import require

REVISION = "8bea81ecf467d1cc47721f5df290b5383cbda3c4"
JOB = "50317137177"
SCANS = "f930c9ec06c413c7e9187e07c3f5339602b70849"
SCAN_JOB = "50318240133"
BATCH = "gammapy.Datasets.stat_sum|rust|shared norm"
SIZES = (4, 32, 256)
PREFIX = "gammapy.FluxPointsDataset.stat_array|"
KINDS = ("chi2", "profile", "distrib")
FLUX = {PREFIX + backend + "|" + k for k in KINDS for backend in ("rust", "gammapy")}
SENS = "gammapy.ParameterSensitivityEstimator.ts_asimov|"
SIG = SENS + "rust|normalization"
REF = SENS + "gammapy|reference"
FIT = "gammapy.WStatFitStatistic.stat_sum_dataset|"
MODELS = "gammapy.Datasets.models|"
COV = "gammapy.Covariance."
FAST = FIT + "rust|joint spectrum"
SLOW = FIT + "gammapy|joint spectrum"
REUSE = "gammapy.MapEvaluator.compute_flux_spectral|reuse|joint spectrum"
EVAL = "gammapy.MapEvaluator.compute_flux_spectral|gammapy|joint spectrum"
BLOCK = MODELS + "rust|joint spectrum"
JOINT = {FAST, SLOW, BLOCK, REUSE, EVAL}
OTHER = {
    FIT + "rust|profile",
    FIT + "gammapy|reference",
    MODELS + "rust|shared variance",
    MODELS + "gammapy|reference",
    COV + "get_subcovariance|rust|",
    COV + "set_subcovariance|rust|",
}
FILES = {f"spectrum_analysis/pha_obs{n}.fits" for n in [23523, 23526, 23559, 23592]}
FILES.add("spectrum_analysis/spectrum_dataset.yaml")


def read(name):
    return json.loads((HERE / name).read_bytes())


def hashes(values, count):
    require(len(values) == count and all(re.fullmatch("[0-9a-f]{64}", h) for h in values), "hashes")


def positive(values):
    require(all(type(v) is int and v > 0 for v in values), "positive counts")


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
        want = OTHER | FLUX | JOINT | {SIG, REF, GRID} if active else set()
        if role == "current":
            want.add(BATCH)
        require(calls.keys() == want, "dispatch")
        positive(calls.values())
        t, scan = row["times"], row["searches"]
        require(len(t) == 109 and len(scan) == 41, "statement and search counts")
        require(all(len(pair) == 2 for pair in t + scan), "clock pairs")
        positive([row["peak_kib"], *(v for pair in t + scan for v in pair)])
        for j in (0, 1):
            require(sum(a[j] for a in scan) <= t[72][j] + t[105][j], "nested clocks")
    prior, cur = routes["previous"], routes["current"]
    require(cur[GRID] > 3000 and cur[REF] == 82, "native coverage")
    variance = MODELS + "rust|shared variance"
    require(all(cur[k] == prior[k] for k in prior if k != variance), "unchanged trial routes")
    require(cur[SLOW] == 4 and cur[FAST] % 4 == 0 and cur[REUSE] == 3 * cur[EVAL], "joint work")
    require(prior[variance] == cur[variance] + 2 * cur[BATCH], "shared lookups")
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


def audit():
    a = read("audit.json")
    require(matched.sha(HERE / "audit.py") == a["audit_sha256"], "observer")
    require(a["trials"] == 3155 and a["observations"] == 4 * a["trials"], "all trials")
    require(set(a["columns"]) == {"trial", "total", "maps", "covariance", "aliases"}, "fields")
    hashes([*a["columns"].values(), a["warnings"]], 6)
    end = 0
    sizes = Counter()
    for statement, method, start, stop in a["searches"]:
        require(method in ("confidence", "stat_profile") and start == end < stop, "coverage")
        sizes[statement] += stop - start
        end = stop
    require(sizes == {71: 1745, 104: 1410} and end == a["trials"], "estimator counts")
    require(0 < a["calls"][BATCH] <= end, "audit routes")
    b = read("audit-scans.json")
    before, after = a.pop("calls"), b.pop("calls")
    require(a == b and before[BATCH] == after[BATCH], "both measured versions")
    require(
        after[MODELS + "rust|shared variance"] > before[MODELS + "rust|shared variance"],
        "initial variance",
    )
    return a["trials"], a["observations"]


def scale(doc, n, pinned):
    info = doc["info"]
    require(info["n"] == n and info["revision"] == SCANS and info["job"] == SCAN_JOB, "scan job")
    require(info["sources"] == pinned and info["python"] == "3.12.16" and info["cpu"], "scan host")
    hashes([info["native"]], 1)
    positive([info["peak_kib"]])
    ref = doc["rounds"][0][0]["observed"]
    hashes([ref["digest"]], 1)
    require(
        len(ref["stat"]) == 25
        and all(math.isfinite(v) for v in ref["stat"])
        and not ref["warnings"],
        "normalization values",
    )
    orders = ["ABCD", *matched.ORDERS]
    require(len(doc["rounds"]) == len(orders), "scan count")
    for group, order in zip(doc["rounds"], orders, strict=True):
        require([row["arm"] for row in group] == list(order), "scan schedule")
        for row in group:
            require(row["observed"] == ref and len(row["ns"]) == 2, "scan observations")
            positive(row["ns"])
            c = row["calls"]
            want = {}
            if row["arm"] in ("C", "D"):
                batched = row["arm"] == "D"
                want = {
                    MODELS + "gammapy|reference": 1,
                    COV + "get_subcovariance|rust|": 2,
                    MODELS + "rust|shared variance": 29 if batched else 77,
                    FIT + "gammapy|reference": n,
                    FIT + "rust|profile": 24 * n,
                }
                if batched:
                    want[BATCH] = 24
            require(c == want, "scan dispatch")


def scans(pinned, history):
    records = read("scale-4.json")["info"]["sources"]
    extra = [
        HERE / "scaling.py",
        HERE / "scaling.sh",
        HERE / "SCALING.md",
        ROOT / ".github/workflows/crab-norm.yml",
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    files = read("digests.json")
    require(
        files.keys()
        == {
            "audit.json",
            "audit-scans.json",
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
    rejected = 0
    for i in range(8):
        doc = read(f"slot{i}.json")
        validate(doc, i, pinned)
        rejected += reject(doc, i, pinned)
    scans(pinned, args.git)
    trials, bins = audit()
    print(f"Verified 64 tutorial visits and rejected {rejected} altered records.")
    print(f"Verified {trials} trials, {bins} predictions and 108 normalization scans.")


if __name__ == "__main__":
    main()
