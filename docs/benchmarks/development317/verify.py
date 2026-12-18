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
from scaling import ARMS, SIZES, digest, expected_calls, inputs

from docs.benchmarks.development275.schedule import ENV, orders, require

REVISION = "b3e47bdc2253138b7575db085da42dc54d417de7"
HOSTED_REVISION = "19ccba8d4b0eab17cd7aef80639252d1b16869a4"
JOB = "50228888655"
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
    prev = calls["previous"]
    require(
        prev.keys() == {READ, WRITE, SIG, REF} and prev[REF] == 82 and prev[SIG] > 4000,
        "sensitivity trials",
    )
    cur = calls["current"]
    require(
        cur.keys() == prev.keys() | {NATIVE, ORIGINAL} and prev.items() <= cur.items(),
        "shared trials",
    )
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


def scaling():
    doc = read("hosted.json")
    require(doc["records"].keys() == SIZES.keys(), "tiers")
    binary = doc["records"]["reference"][0]["arms"]["current"]["native"]
    hashes([binary], 1)
    require(
        doc["host"]["revision"] == HOSTED_REVISION and len(doc["host"]["cpus"]) == 1, "scale host"
    )
    require(doc["host"]["environment"] == ENV, "scale environment")
    require(
        doc["sources"] == {k: sha(HERE / k) for k in ("audit.json", "SCALING.md", "scaling.py")},
        "scale source",
    )
    for tier, n in SIZES.items():
        on, off, template, mask, norms = inputs(n)
        before = digest(on, off, template, mask, np.full_like(on, 1 / 12), norms)
        visits = doc["records"][tier]
        expected = visits[0]["arms"]["stock"]["output"]
        hashes([before, expected], 2)
        require([v["order"] for v in visits] == [list(ARMS), *orders(ARMS, 3)], "scaling schedule")
        for i, row in enumerate(visits):
            require(row["arms"].keys() == set(ARMS), "scale configurations")
            for arm, v in row["arms"].items():
                active = arm == "current"
                require(v["native"] == (binary if active else None), "scale native")
                require(v["calls"] == expected_calls(arm, i), "scale dispatch")
                require(v["inputs"] == before and v["output"] == expected, "scale observations")
                positive([v["cpu"], v["wall"], v["peak"]])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    pins = read("digests.json")
    require(
        pins.keys()
        == {
            "stock.json",
            "scoped.json",
            "audit.json",
            "numeric.json",
            "hosted.json",
            *(f"slot{i}.json" for i in range(8)),
        },
        "inventory",
    )
    for path, h in pins.items():
        require(sha(HERE / path) == h, path)
    original = read("stock.json")
    scoped = read("scoped.json")
    require(
        scoped.pop("calls") == {NATIVE: 270, ORIGINAL: 60} and not original.pop("calls"),
        "upstream dispatch",
    )
    require(original == scoped and scoped["counts"] == {"passed": 114, "skipped": 41}, "upstream")
    audit = read("audit.json")
    require(len(scoped["warnings"]) == 22, "upstream warnings")
    hashes([audit["trace"], audit["native"]], 2)
    require(sum(audit["cases"].values()) == audit["dispatch"][NATIVE] == 22976, "shadow count")
    require(audit["dispatch"][ORIGINAL] == 932 and len(audit["fits"]) == 2, "shadow fits")
    require(sum(v for k, v in audit["cases"].items() if "negative" in k) == 3280, "negative trials")
    require(set(audit["examples"]) == {"1", "6"}, "captured spectra")
    require(
        read("numeric.json")
        == dict(
            accepted_trials=840,
            bins=1100484,
            selected=804151,
            declined_trials=228,
            negative_trials=419,
            late_rejections=20,
        ),
        "numerical differential",
    )
    scaling()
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
    print("Verified 64 full tutorial runs, 128 corrupted records rejected, 22,976 shadow calls")
    print("Verified 208 scaling visits, including 16 warmups")


if __name__ == "__main__":
    main()
