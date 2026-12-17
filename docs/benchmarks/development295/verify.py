"""Check the recorded process identities, measurements and scientific observations."""

import hashlib
import json
import re
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

import numpy as np
from study import ARMS, CASES, HERE, ROOT, SOURCES, STATIC, check, manifest, require, schedule, sha

from docs.benchmarks.development275.schedule import ENV
from docs.benchmarks.development280.design import canonical

REVISION = "b3aadca303b638c17ba8c1d6ed16c0055cea5c19"
PINS = json.loads((HERE / "pins.json").read_bytes())
VERSIONS = {
    "astropy": "7.2.4",
    "corner": "2.2.3",
    "emcee": "3.1.6",
    "hierarc": "1.1.2",
    "lenstronomy": "1.14.0",
    "matplotlib": "3.10.9",
    "numba": "0.68.1",
    "numpy": "2.4.6",
    "pandas": "3.1.2",
    "scipy": "1.17.1",
}


def pinned(name):
    path = HERE / (name + ".json")
    require(sha(path) == PINS[name], name + " digest")
    raw = path.read_bytes()
    doc = json.loads(raw)
    if name in CASES:
        require(raw == canonical(doc), "noncanonical archive")
    return doc


def digest(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value)


def array(a, shape, dtype="<f8"):
    require(a["shape"] == shape and a["dtype"] == dtype and digest(a["sha256_c"]), "array")


def scientific(task, row):
    result = row["result"]
    require(result["warnings"] == [], "unexpected warnings")
    for field in ("likelihood", "predictions"):
        require(digest(row["trace"][field]["sha256"]), field + " hash")
    if task == "notebook":
        require(
            result["failure"] is None
            and result["figures"] == [1]
            and len(result["labels"]) == 2
            and result["outputs_present"] == ["log_prob_cosmo", "mcmc_samples"]
            and len(result["mock"]) == 3
            and digest(row["trace"]["digest"])
            and digest(row["trace"]["likelihood"]["sha256"]),
            "notebook",
        )
        for item in result["mock"]:
            for k in ("dd_samples", "ddt_samples"):
                array(item[k], [10000])
        array(result["chain"], [10000, 2])
        array(result["logp"], [10000])
        array(result["pixels"], [550, 550, 4], "|u1")
        require(np.shape(result["percentiles"]) == (3, 2), "posterior percentiles")
        return
    data = pinned("science")[task]
    name, _, _, n = CASES[task]
    require(result["lens"] == name, "system")
    for k in ("dd", "ddt"):
        array(result[k], [n])
        require(result[k]["sha256_c"] == data[k], "posterior samples")
    array(result["grid"], [32, 2])
    values = np.asarray(result["values"], dtype="<f8")
    require(
        values.shape == (32, 2)
        and hashlib.sha256(values.tobytes()).hexdigest() == result["grid"]["sha256_c"],
        "serialized grid",
    )
    reference = np.asarray(data["grid"])
    require(reference.shape == (32, 5), "independent reference")
    diff = np.abs(values - reference[:, [0, 3]])
    require(np.all(diff <= [0, 1e-9]), "independent likelihood")
    return diff.max(axis=0).tolist()


def profile(task, record, job):
    # Diagnostic replay with the same redshifts and interpolation grid.
    a = np.asarray(record["interpolated"], dtype="<f8")
    b = np.asarray(record["direct"], dtype="<f8")
    log = np.asarray(record["logs"])
    args = np.asarray(record["arguments"])
    require(
        a.shape == b.shape == (32, 3)
        and args.shape == log.shape == (32, 2)
        and np.all(np.isfinite(b))
        and np.all(args > 0)
        and np.allclose(np.log10(args), log, atol=2e-15, rtol=0)
        and np.array_equal(5 * log[:, 0] - 5 * log[:, 1], a[:, 2])
        and digest(record["grids"]),
        "prediction diagnostics",
    )
    fingerprint = hashlib.sha256(a.tobytes()).hexdigest()
    trace = job["rounds"][0]["entries"]["stock"]["trace"]["predictions"]
    require(
        record["sha256"] == fingerprint
        and record["matches_job"] is (fingerprint == trace["sha256"]),
        "trace link",
    )
    diff = abs(a - np.array(pinned("science")[task]["grid"])[:, [2, 1, 4]])
    require(np.all(diff <= [1e-8, 1e-8, 1e-12]), "independent distances")
    return diff.max(axis=0)


def observations(task, doc):
    first = doc["rounds"][0]["entries"]["stock"]
    require(first["cpus"] == doc["host"]["cpus"] and first["versions"] == VERSIONS, "dependencies")
    result = scientific(task, first)
    for i, (order, group) in enumerate(zip(schedule(), doc["rounds"], strict=True)):
        require(group["order"] == order and set(group["entries"]) == set(order), "order")
        for arm, row in group["entries"].items():
            check(task, arm, row, first, i == 0, doc["binary"])
    return result


def read(task, folder=None):
    if folder is None:
        doc = pinned(task)
        require(doc["host"]["revision"] == REVISION, "revision")
        selected = {k: sha(ROOT / k) for k in STATIC}
    else:
        raw = (folder / "measurements.json").read_bytes()
        doc = json.loads(raw)
        require(raw == canonical(doc), "noncanonical record")
        # A fresh run of the original release can be inspected from this checkout.
        if doc["host"]["revision"] == REVISION:
            selected = pinned(task)["sources"]
        else:
            selected = manifest()
    host = doc["host"]
    require(
        host["python"] == "3.12.16"
        and len(host["cpus"]) == 1
        and type(host["cpus"][0]) is int
        and host["cpus"][0] >= 0
        and host["environment"] == ENV
        and host["platform"].startswith("Linux")
        and host["model"]
        and re.fullmatch("[0-9a-f]{40}", host["revision"])
        and host["schedule"] == sha(HERE.parent / "development275/schedule.py"),
        "host",
    )
    require(doc["task"] == task and digest(doc["wheel"]) and digest(doc["binary"]), "build")
    require(
        set(doc["sources"]) == set(SOURCES)
        and all(map(digest, doc["sources"].values()))
        and selected.items() <= doc["sources"].items(),
        "sources",
    )
    observations(task, doc)
    return doc


def corrupt(task, doc):
    a = ("rounds", 0, "entries", "current")
    b = ("rounds", 2, "entries", "previous")
    value = "chain" if task == "notebook" else "grid"
    for keys, bad in [
        ((*a, "calls"), {}),
        ((*a, "restored"), False),
        ((*a, "native"), "0" * 64),
        ((*b, "wall"), 1),
        ((*b, "cpu"), 0),
        ((*b, "rss"), 0),
        ((*b, "result", value, "sha256_c"), "0" * 64),
        ((*b, "result", "warnings"), ["new"]),
        ((*b, "gate"), True),
        (("rounds", 5, "order"), []),
        ((*b, "phases"), []),
        ((*a, "trace", "predictions", "sha256"), "0" * 64),
        ((*a, "trace", "predictions", "count"), 0),
        ((*a, "trace", "likelihood", "sha256"), "0" * 64),
        ((*b, "cpus"), []),
        ((*a, "input"), "0" * 64),
    ]:
        edited = deepcopy(doc)
        current = edited
        for key in keys[:-1]:
            current = current[key]
        current[keys[-1]] = bad
        try:
            observations(task, edited)
        except ValueError:
            continue
        raise AssertionError(keys)


def diagnostics():
    # a and c produced identical records, including revision and run ID.
    initial, baseline, variant = (pinned("cpu-" + k) for k in ("initial", "ac", "b"))
    require(
        initial["run"] == "49960249323" and baseline["run"] == variant["run"] == "49960657431",
        "diagnostic jobs",
    )
    require(
        baseline["revision"] == variant["revision"] == "04ed7b2d26d0adb9e789ac1ad432f93d2e9e8ea3",
        "profile revision",
    )
    require(all(r["numpy"] == VERSIONS["numpy"] for r in (initial, baseline, variant)), "NumPy")
    base = "baseline(X86_V2)"
    require(
        baseline["logarithm"] == {"default": base, "repeat": base}
        and variant["logarithm"] == {"default": "X86_V4", "repeat": "X86_V4", "limited": base}
        and variant["disable"] == ["X86_V4", "AVX512_ICL"],
        "log implementation",
    )
    local = pinned("local")
    require(
        initial["records"]["default"]
        == baseline["records"]["default"]
        == variant["records"]["limited"]
        == local,
        "baseline reproduction",
    )
    other_path = HERE.parent / "development289/science.json"
    require(
        sha(other_path) == "20a9c604f16b8bea8a7bf0792809a54be69d3884d7fcffacaf3da6fbac689be8",
        "direct study",
    )
    direct = json.loads(other_path.read_bytes())
    details = {}
    for task in CASES:
        if task == "notebook":
            continue
        job = read(task)
        a, b = local[task], variant["records"]["default"][task]
        profile(task, a, job)
        errors = profile(task, b, job)
        require(
            a["grids"] == b["grids"]
            and a["arguments"] == b["arguments"]
            and b["matches_job"]
            and not a["matches_job"],
            "dispatch comparison",
        )
        diff = abs(np.asarray(a["interpolated"]) - b["interpolated"])
        require(not diff[:, :2].any() and 0 < diff.max() <= 4e-15, "distance changes")
        logs = abs(np.asarray(a["logs"]) - b["logs"])
        require(
            logs.max() <= 1e-15 and np.array_equal(logs.any(axis=1), diff[:, 2] != 0),
            "changed log outputs",
        )
        science = pinned("science")[task]
        require(all(science[k] == direct[task][k] for k in ("dd", "ddt")), "direct files")
        old, new = (np.asarray(x["grid"]) for x in (direct[task], science))
        require(np.array_equal(old[:, 0], new[:, 0]), "H0 grid")
        details[task] = dict(
            hash=b["sha256"],
            errors=errors,
            logs=np.count_nonzero(logs),
            moduli=np.count_nonzero(diff),
            change=diff.max(),
            density=abs(old[:, 3] - new[:, 3]).max(),
        )
    return details


def upstream():
    records = pinned("upstream")
    require(set(records) == {"installed", "restored"}, "fixture coverage")
    for mode, entry in records.items():
        outcomes = list(entry["observations"].values())
        failures = [v["exception"][0] for v in outcomes if v["exception"]]
        require(
            len(outcomes) == 9
            and failures == (["FileNotFoundError"] * 2 if mode == "installed" else []),
            "upstream tests",
        )
        require(sorted(entry["dispatch"].values()) == [3, 8], "upstream dispatch")


def replicate():
    doc = pinned("replica")
    require(
        doc["sources"] == pinned("medium")["sources"]
        and doc["driver"] == sha(HERE / "replicate.py")
        and doc["host"]["environment"] == ENV
        and doc["log10"] == "baseline(X86_V2)",
        "replica configuration",
    )
    rows = doc["rows"]
    require(set(rows) == {"stock", "current"} and digest(rows["current"]["native"]), "arms")
    stock = rows["stock"]
    require(stock["versions"] == VERSIONS and stock["cpus"] == doc["host"]["cpus"], "replica host")
    scientific("notebook", stock)
    for arm, row in rows.items():
        check("notebook", arm, row, stock, True, rows["current"]["native"])
    return stock


def main():
    from report import series

    upstream()
    diagnostics()
    local = replicate()
    scored = schedule()[1:]
    require(
        all(Counter(column) == Counter(dict.fromkeys(ARMS, 2)) for column in zip(*scored))
        and Counter(p for row in scored for p in pairwise(row))
        == Counter(dict.fromkeys(permutations(ARMS, 2), 2)),
        "balance",
    )
    jobs = {k: read(k) for k in CASES}
    timed = jobs["notebook"]["rounds"][0]["entries"]["stock"]
    require(
        local["trace"] == timed["trace"] and local["result"] == timed["result"],
        "second notebook replay",
    )
    for task, doc in jobs.items():
        require(doc["sources"] == jobs["notebook"]["sources"], "source drift")
        corrupt(task, doc)
    match = re.search(
        r'<script id="records" type="application/json">(.+?)</script>',
        (HERE / "results.html").read_text(),
    )
    require(match and json.loads(match[1]) == series(jobs), "chart data")
    print("Verified 144 lens visits, 64 rejected edits, grids, predictions and likelihoods")


if __name__ == "__main__":
    main()
