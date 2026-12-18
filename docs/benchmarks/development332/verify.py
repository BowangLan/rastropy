"""Recheck matched-host timing, the separate state audit and failure detection."""

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy

from run import GRID, HERE, ROOT, matched, sources

from docs.benchmarks.development275.schedule import require

REVISION = "75f922386575ca3e62ef58d6c55b017632c772a9"
JOB = "50293673700"
PREFIX = "gammapy.FluxPointsDataset.stat_array|"
KINDS = ("chi2", "profile", "distrib")
FLUX = {PREFIX + backend + "|" + k for k in KINDS for backend in ("rust", "gammapy")}
SENS = "gammapy.ParameterSensitivityEstimator.ts_asimov|"
SIG = SENS + "rust|normalization"
REF = SENS + "gammapy|reference"
FIT = "gammapy.WStatFitStatistic.stat_sum_dataset|"
MODELS = "gammapy.Datasets.models|"
COV = "gammapy.Covariance."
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
        want = OTHER | {SIG, REF, GRID} if active else set()
        if role == "current":
            want.update(FLUX)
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
    require(all(cur[k] == v for k, v in prior.items()), "unchanged trial routes")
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
        *((("calls", key), 0) for key in sorted(OTHER | FLUX | {REF, SIG, GRID})),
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
    require(
        a["revision"] == REVISION and a["audit_sha256"] == matched.sha(HERE / "audit.py"),
        "audit identity",
    )
    hashes([a["native"], a["observed"]], 2)
    fits = a["fits"]
    require(
        len(fits) == 6
        and {(f["bins"], f["statistic"]) for f in fits}
        == {(n, k) for n in (14, 27) for k in KINDS},
        "all six fits",
    )
    for f in fits:
        require(set(f["hashes"]) == {"mask", "array", "parameters", "total"}, "fields")
        hashes(f["hashes"].values(), 4)
        positive([f["trials"]])
    for k in KINDS:
        n = sum(f["trials"] for f in fits if f["statistic"] == k)
        require(
            a["calls"][PREFIX + "rust|" + k] == n - 2 > 0
            and a["calls"][PREFIX + "gammapy|" + k] == 2,
            "trial coverage",
        )
    return sum(f["trials"] for f in fits), sum(f["trials"] * f["bins"] for f in fits)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    files = read("digests.json")
    require(files.keys() == {"audit.json", *(f"slot{i}.json" for i in range(8))}, "archive")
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
    trials, bins = audit()
    print(f"Verified 64 tutorial visits and rejected {rejected} altered records.")
    print(f"Local audit covered {trials} flux trials and {bins} per-bin values.")


if __name__ == "__main__":
    main()
