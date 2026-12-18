"""Validate each four-arm job, the independent shadow run and the scaling study."""

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy

import numpy as np
from run import HERE, ORDERS, PRIOR, ROLES, ROOT, sha, sources
from scaling import ARMS, LOOKUPS, SIZES, digest, inputs, routes

from docs.benchmarks.development275.schedule import ENV, orders, require

REVISION = "acddab646fbb6cb7188076499d632bd7cb1201ae"
HOSTED_REVISION = "11ea2fd1b5bd96e6aeb0f57e8f8baafad4082104"
JOB = "50240304122"
SHARED = "gammapy.Datasets.models|rust|shared variance"
DELEGATED = "gammapy.Datasets.models|gammapy|reference"
NATIVE = "gammapy.WStatFitStatistic.stat_sum_dataset|rust|profile"
ORIGINAL = "gammapy.WStatFitStatistic.stat_sum_dataset|gammapy|reference"
READ = "gammapy.Covariance.get_subcovariance|rust|"
WRITE = "gammapy.Covariance.set_subcovariance|rust|"
SIG = "gammapy.ParameterSensitivityEstimator.ts_asimov|rust|normalization"
REF = "gammapy.ParameterSensitivityEstimator.ts_asimov|gammapy|reference"
PRODUCTS = {f"spectrum_analysis/pha_obs{n}.fits" for n in [23523, 23526, 23559, 23592]}
PRODUCTS.add("spectrum_analysis/spectrum_dataset.yaml")


def read(name):
    return json.loads((HERE / name).read_bytes())


def hashes(data, n):
    require(len(data) == n and all(re.fullmatch("[0-9a-f]{64}", x) for x in data), "hashes")


def positive(values):
    require(all(type(x) is int and x > 0 for x in values), "positive numbers")


def validate(doc, index):
    info = doc["info"]
    require(info["revision"] == REVISION and info["slot"] == index and info["job"] == JOB, "job")
    require(len(info["affinity"]) == 1 and info["python"].startswith("3.12.16"), "host")
    hashes([info["native"], info["wheel"]], 2)
    versions = {k.lower(): v for k, v in info["packages"].items()}
    require("rastropy" not in versions and "ray" not in versions, "packages")
    for name, v in {
        "gammapy": "2.2",
        "numpy": "2.5.5",
        "scipy": "1.18.1",
        "astropy": "7.2.4",
    }.items():
        require(versions[name] == v, name)
    require(info["sources"] == read("slot0.json")["info"]["sources"], "same sources")
    rows = doc["results"]
    require(len(rows) == 8, "visits")
    stock = next(row["observed"] for row in rows if row["role"] == "stock")
    require(len(stock["fits"]) == 2 and all(0 < x < 100 for x in stock["fits"]), "fits")
    require(
        stock["snapshots"].keys() == json.loads((PRIOR / "checkpoints.json").read_bytes()).keys(),
        "checkpoints",
    )
    hashes(stock["snapshots"].values(), 19)
    hashes(stock["plots"], 8)
    hashes([stock["stdout"], stock["stderr"]], 2)
    hashes(stock["products"].values(), 5)
    require(stock["products"].keys() == PRODUCTS, "file names")
    require(all(len(w) == 5 for w in stock["warnings"]), "warning details")
    calls = {r["role"]: r["calls"] for r in rows}
    prev, cur = calls["previous"], calls["current"]
    require(set(prev) == {READ, WRITE, SIG, REF, NATIVE, ORIGINAL}, "previous routes")
    require(set(cur) == set(prev) | {SHARED, DELEGATED}, "current routes")
    positive(prev.values())
    require(prev[REF] == 82 and prev[SIG] > 4000 and cur[SHARED] > 10000, "coverage")
    require(all(prev[k] == cur[k] for k in (SIG, REF, NATIVE, ORIGINAL)), "solver trials")
    require(all(prev[k] > cur[k] for k in (READ, WRITE)), "avoided covariance blocks")
    positive(cur.values())
    for i, row in enumerate(rows):
        role = ROLES[ORDERS[index][i % 4]]
        active = role in ("current", "previous")
        require(row["role"] == role and row["phase"] == ("warm" if i < 4 else "timed"), "schedule")
        require(row["native"] == (info["native"] if active else None), "wheel")
        require(row["calls"] == (calls[role] if active else {}), "repeat dispatch")
        require(row["observed"] == stock, "same-host agreement")
        require(row["raw_files"].keys() == PRODUCTS, "raw products")
        hashes(row["raw_files"].values(), 5)
        times = row["times"]
        require(len(times) == 109 and all(len(t) == 2 for t in times), "clock shape")
        positive([row["peak_kib"], *(x for t in times for x in t)])
    return cur


def reject(doc, index):
    pos = next(i for i, r in enumerate(doc["results"]) if r["role"] == "current")
    for path, value in (
        (("phase",), "timed"),
        (("native",), None),
        (("calls", WRITE), 0),
        (("calls", SHARED), 0),
        (("calls", DELEGATED), 0),
        (("calls", SIG), 1),
        (("calls", NATIVE), 0),
        (("calls", ORIGINAL), 0),
        (("times", 108, 0), -1),
        (("times", 0, 1), 0),
        (("peak_kib",), 0),
        (("raw_files",), {}),
        (("observed", "snapshots"), {}),
        (("observed", "plots", 2), "0" * 64),
        (("observed", "products"), {}),
        (("observed", "warnings"), [["changed"]]),
        (("observed", "fits", 0), 99),
        (("observed", "stdout"), "0" * 64),
    ):
        bad = deepcopy(doc)
        dest = bad["results"][pos]
        for key in path[:-1]:
            dest = dest[key]
        dest[path[-1]] = value
        try:
            validate(bad, index)
        except ValueError:
            continue
        raise AssertionError(path)


def scan_digests(tier, direct):
    count, n = SIZES[tier]
    on, off, template, mask, norms = inputs(n)
    columns = [
        on.copy(),
        off.copy(),
        np.ones_like(on),
        np.full_like(on, 12.0),
        mask.copy(),
        template.copy(),
    ]
    before = digest(*(columns * count), norms)
    if not direct:
        return before, None
    from gammapy.stats.fit_statistics import wstat

    # Reconstruct the joint likelihood without the fitter, evaluators or model objects.
    vals = []
    for norm in norms:
        pred = template * norm
        terms = wstat(on, off, np.full_like(on, 1 / 12), pred)
        one = np.sum(np.nan_to_num(terms)[mask])
        total = 0.0
        for _ in range(count):
            total += one
        vals.append(total + 0)
    var = np.array([[0.09]])
    after = digest(
        np.array(vals),
        *([pred] * count),
        *([np.array([0.3**2])] * LOOKUPS),
        var,
        var,
        var,
        np.array([0.3, 1.0, 1.0]),
    )
    return before, after


def scaling(direct):
    doc = read("hosted.json")
    require(doc["records"].keys() == SIZES.keys(), "tiers")
    binary = doc["records"]["four"][0]["arms"]["current"]["native"]
    hashes([binary], 1)
    require(
        doc["host"]["revision"] == HOSTED_REVISION and len(doc["host"]["cpus"]) == 1, "scale host"
    )
    require(doc["host"]["environment"] == ENV, "scale environment")
    require(
        doc["sources"]
        == {k: sha(HERE / k) for k in ("scaling.py", "SCALING.md", "../development317/audit.json")},
        "scale sources",
    )
    for tier in SIZES:
        before, after = scan_digests(tier, direct)
        rows = doc["records"][tier]
        target = rows[0]["arms"]["stock"]["output"]
        hashes([target], 1)
        if direct:
            require(after == target, tier + " direct reconstruction")
        for i, (entry, order) in enumerate(zip(rows, [list(ARMS), *orders(ARMS, 3)], strict=True)):
            require(entry["order"] == order and set(entry["arms"]) == set(order), "scan order")
            for arm, r in entry["arms"].items():
                active = arm in ("current", "previous")
                require(r["native"] == (binary if active else None), "scale native")
                require(r["inputs"] == before and r["output"] == target, "scale observations")
                routes(arm, i, tier, r["calls"])
                positive([r[k] for k in ("lookup", "lookup_cpu", "wall", "cpu", "peak")])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git", action="store_true", help="also check measured source blobs")
    parser.add_argument("--direct", action="store_true", help="recalculate with Gammapy arrays")
    args = parser.parse_args()
    pins = read("digests.json")
    require(
        set(pins)
        == {
            "audit.json",
            "hosted.json",
            "stock.json",
            "scoped.json",
            *(f"slot{i}.json" for i in range(8)),
        },
        "files",
    )
    for path, h in pins.items():
        require(sha(HERE / path) == h, path)
    original, scoped = read("stock.json"), read("scoped.json")
    routes_scoped = scoped.pop("calls")
    require(not original.pop("calls"), "stock imports")
    require(set(routes_scoped) == {READ, WRITE, NATIVE, ORIGINAL, SHARED, DELEGATED}, "routes")
    positive(routes_scoped.values())
    require(
        original == scoped
        and scoped["counts"] == {"passed": 165, "skipped": 51}
        and len(scoped["warnings"]) == 22
        and len(scoped["files"]) == 11,
        "upstream",
    )
    audit = read("audit.json")
    hashes([audit["trace"], audit["binary"]], 2)
    require(audit["cases"] == {"4": 15129}, "shadow size")
    require(sum(audit["cases"].values()) == audit["dispatch"][SHARED], "shadow coverage")
    require(len(audit["fits"]) == 2, "shadow results")
    scaling(args.direct)
    archived = read("slot0.json")["info"]["sources"]
    repo = sources()
    require(archived.keys() == repo.keys(), "source list")
    for path, checksum in archived.items():
        if path.startswith("docs/"):
            require(repo[path] == checksum, path)
        if args.git:
            blob = subprocess.check_output(["git", "show", f"{REVISION}:{path}"], cwd=ROOT)
            require(hashlib.sha256(blob).hexdigest() == checksum, path)
    for block in (ORDERS[:4], ORDERS[4:]):
        for order in zip(*block, strict=True):
            require(set(order) == set(ROLES), "position balance")
        pairs = Counter(pair for row in block for pair in zip(row, row[1:]))
        require(len(pairs) == 12 and set(pairs.values()) == {1}, "pair balance")
    for i in range(8):
        doc = read(f"slot{i}.json")
        validate(doc, i)
        reject(doc, i)
    print("Verified 64 complete Crab runs and 208 joint profile visits")
    print("Checked", sum(audit["cases"].values()), "model transitions and rejected 144 corruptions")


if __name__ == "__main__":
    main()
