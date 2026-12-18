"""Recheck matched-host timing, the separate state audit and failure detection."""

import argparse
import hashlib
import itertools
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy

from run import GRID, HERE, ROOT, matched, sources

from docs.benchmarks.development275.schedule import require

REVISION = "ac9a58a940c556db3e96fbe32cff12f6eca15f32"
JOB = "50322926086"
SCANS = REVISION
SCAN_JOB = "50322925955"
REGION = "gammapy.RegionGeom._init_copy|rust|"
CIRCLE = REGION + "CircleSkyRegion"
COMPOUND = REGION + "CompoundSkyRegion"
BATCH = "gammapy.Datasets.stat_sum|rust|shared norm"
SIZES = (4, 16, 64)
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
        want = OTHER | FLUX | JOINT | {SIG, REF, GRID, BATCH} if active else set()
        if role == "current":
            want.update((CIRCLE, COMPOUND))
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
    require(matched.sha(HERE / "audit.py") == a["observer"], "observer")
    hashes([a["records_sha256"], a["warning_sha256"]], 2)
    require(a["copies"] == sum(a["sizes"].values()) == sum(a["statements"].values()), "copy counts")
    require(a["circles"] == sum(int(n) * count for n, count in a["sizes"].items()), "circle count")
    require(set(a["sizes"]) == {"1", "12", "36", "41"}, "observed regions")
    require(
        a["dispatch"] == {CIRCLE: a["sizes"]["1"], COMPOUND: a["copies"] - a["sizes"]["1"]},
        "routes",
    )
    require(a["supplied"] == a["preserved"] == 39818, "explicit overrides")
    require(a["same_individual_streams"] == a["copies"] == 1281, "serialization")
    require(a["statements"]["71"] >= 27 * 28 and a["statements"]["104"] >= 14 * 28, "energy slices")
    return a["copies"], a["supplied"]


def scale(doc, n, pinned):
    info = doc["info"]
    require(info["n"] == n and info["revision"] == SCANS and info["job"] == SCAN_JOB, "scan job")
    require(info["sources"] == pinned and info["python"] == "3.12.16" and info["cpu"], "scan host")
    hashes([info["native"]], 1)
    positive([info["peak_kib"]])
    ref = doc["rounds"][0][0]["observed"]
    hashes([ref["data"], ref["regions"]], 2)
    require(ref["warnings"] == [], "scan warnings")
    orders = ["ABC", *map("".join, itertools.permutations("ABC"))]
    require(len(doc["rounds"]) == len(orders), "sweep count")
    for group, order in zip(doc["rounds"], orders, strict=True):
        require([r["arm"] for r in group] == list(order), "sweep schedule")
        for row in group:
            require(row["observed"] == ref, "sweep state")
            clocks = row["clocks"]
            require(len(clocks) == 29 and all(len(pair) == 2 for pair in clocks), "timed sweep")
            positive([v for pair in clocks for v in pair])
            want = {CIRCLE: 27 * n * 5, COMPOUND: 27 * n * 2} if row["arm"] == "C" else {}
            require(row["calls"] == want, "sweep dispatch")


def scans(pinned, history):
    records = read("scale-4.json")["info"]["sources"]
    extra = [
        HERE / "scaling.py",
        HERE / "scaling.sh",
        HERE / "SCALING.md",
        ROOT / ".github/workflows/crab-slices.yml",
    ]
    require(
        records.keys() == pinned.keys() | {str(f.relative_to(ROOT)) for f in extra}, "scan sources"
    )
    require(all(records[k] == v for k, v in pinned.items()), "shared revision")
    for path, h in records.items():
        if path.startswith("docs/"):
            require(matched.sha(ROOT / path) == h, path)
        if history:
            blob = subprocess.check_output(["git", "show", f"{SCANS}:{path}"], cwd=ROOT)
            require(hashlib.sha256(blob).hexdigest() == h, path)
    for n in SIZES:
        doc = read(f"scale-{n}.json")
        scale(doc, n, records)
        for key in ("arm", "calls", "observed", "clocks"):
            bad = deepcopy(doc)
            bad["rounds"][1][-1][key] = [] if key == "clocks" else {}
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
    clones, supplied = audit()
    print(f"Verified 64 tutorial visits and rejected {rejected} altered records.")
    print(f"Verified {clones} region copies, {supplied} explicit regions and 63 sweeps.")


if __name__ == "__main__":
    main()
