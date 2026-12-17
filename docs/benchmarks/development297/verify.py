"""Check the recorded process identities, measurements and scientific observations."""

import base64
import hashlib
import json
import re
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

import numpy as np
import profiles
from study import ARMS, CASES, HERE, ROOT, SOURCES, STATIC, check, manifest, require, schedule, sha

from docs.benchmarks.development275.schedule import ENV
from docs.benchmarks.development280.design import canonical

REVISION = "f0067405a0f7fbc92a796552782e89fca384c42c"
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
    name, words, pos, cached, tail = result["rng"]
    array(words, [624], "<u4")
    require(
        name == "MT19937"
        and 0 <= pos <= 624
        and cached in (0, 1)
        and np.isfinite(float.fromhex(tail)),
        "rng",
    )
    require(set(row["trace"]) == {"grids", "terms", "moves"}, "trace fields")
    for field in ("grids", "terms", "moves"):
        require(digest(row["trace"][field]["sha256"]), field + " hash")
    if task == "notebook":
        require(
            result["failure"] is None
            and result["figures"] == [1]
            and result["labels"] == ["$H_0$", r"$\Omega_{\rm m}$"]
            and result["outputs_present"] == ["log_prob_cosmo", "mcmc_samples"]
            and len(result["mock"]) == 3,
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
    array(result["grid"], [32, 3])
    values = np.asarray(result["values"], dtype="<f8")
    require(
        values.shape == (32, 3)
        and np.all(values[:, 1] == 0.3)
        and hashlib.sha256(values.tobytes()).hexdigest() == result["grid"]["sha256_c"],
        "serialized grid",
    )
    reference = np.asarray(data["grid"])
    require(reference.shape == (32, 5), "independent reference")
    diff = np.abs(values[:, [0, 2]] - reference[:, [0, 3]])
    require(np.all(diff <= [0, 1e-9]), "independent likelihood")
    return diff.max(axis=0).tolist()


def observations(task, doc):
    multiple = doc["group"]
    single = doc["host"]["cpus"]
    require(
        2 <= len(multiple) <= 4
        and sorted(set(multiple)) == multiple
        and all(type(k) is int and k >= 0 for k in multiple)
        and single == multiple[:1],
        "worker set",
    )
    first = doc["rounds"][0]["entries"]["stock"]
    require(first["cpus"] == doc["host"]["cpus"] and first["versions"] == VERSIONS, "dependencies")
    result = scientific(task, first)
    for i, (order, group) in enumerate(zip(schedule(), doc["rounds"], strict=True)):
        require(group["order"] == order and set(group["entries"]) == set(order), "order")
        for arm, row in group["entries"].items():
            check(task, arm, row, first, i == 0, doc["binary"])
            require(row["cpus"] == (multiple if arm == "parallel" else single), "CPU affinity")
            require(canonical(row["result"]) == canonical(first["result"]), "canonical result")
            if arm == "previous" and i == 0:
                models = 17939 if task == "notebook" else 31
                for key in (
                    "cosmology.FLRW.hubble_distance:rust:",
                    "cosmology.FlatLambdaCDM.__init__:rust:flat model",
                ):
                    require(row["calls"].get(key) == models, "models")
                require(
                    row["calls"].get("lenstronomy.CosmoInterp.comoving_distance:rust:")
                    == (17939 if task == "notebook" else 32),
                    "integrals",
                )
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
    a = ("rounds", 0, "entries", "serial")
    c = ("rounds", 0, "entries", "parallel")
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
        ((*a, "trace", "grids", "sha256"), "0" * 64),
        ((*a, "trace", "grids", "count"), 0),
        ((*a, "trace", "terms", "sha256"), "0" * 64),
        ((*b, "cpus"), []),
        ((*c, "cpus"), doc["host"]["cpus"]),
        ((*c, "trace", "moves", "sha256"), "0" * 64),
        ((*c, "result", "rng"), []),
        (("group",), doc["group"][::-1]),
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


def sensitivity():
    doc = pinned("profiles")
    profiles.verify(doc)
    require(
        doc["sources"] == {k: sha(HERE / k) for k in ("profiles.py", "worker.py", "study.py")}
        and digest(doc["binary"]),
        "dispatch replay sources",
    )
    scores = {}
    for label, visits in doc["profiles"].items():
        stock = visits["stock"]["row"]
        require(stock["versions"] == VERSIONS, "dispatch replay versions")
        scientific("medium", stock)
        scores[label] = np.asarray(stock["result"]["values"])[:, 2].copy()
    # Compare matched pairs. Only the indicated dispatch selection changes.
    summary = {}
    for j, key in enumerate(("NumPy BLAS", "SciPy BLAS", "NumPy dispatch")):
        counts, spans, words = [], [], []
        for label, a in scores.items():
            if label[j] == "0":
                b = scores[label[:j] + "1" + label[j + 1 :]]
                require(np.all(a < 0) and np.all(b < 0), "same sign for step count")
                counts.append(int(np.count_nonzero(a != b)))
                spans.append(float(np.max(np.abs(a - b))))
                words.append(int(np.max(np.abs(a.view("i8") - b.view("i8")))))
        summary[key] = (counts, max(spans), max(words))
    return summary


def historical(current, previous):
    # Independent of the exact within-job comparison in study.check().
    old = HERE.parent / "development281"
    for file, expected in {
        "lens.json": "e47b9b4622c28d3b4b0704713c0d2d66823d728f835ca5ddc52c770b526886bf",
        "replays.json": "72acee6a8d9b4921cff3d6087b512f6e83b1d44d6e69a34676cf2a22a3de90cb",
        "blas-b.json": "d28e4531db07f0c6ee1d4253faa886356b0fe25f3c58e2c204a860c87f3ae148",
    }.items():
        require(sha(old / file) == expected, "historical stock archive")
    entry = json.loads((old / "lens.json").read_bytes())["rounds"][0]["entries"]["stock"]
    require(canonical(current) == canonical(entry["rows"]["notebook"]["result"]), "stock replay")
    library = json.loads((old / "blas-b.json").read_bytes())["records"]
    vectors = json.loads((old / "replays.json").read_bytes())["vectors"]
    arrays = []
    records = [deepcopy(current), deepcopy(previous)]
    for result, label in zip(records, ("000", "110"), strict=True):
        key = result["logp"].pop("sha256_c")
        raw = base64.b64decode(vectors[key], validate=True)
        require(hashlib.sha256(raw).hexdigest() == key == library[label]["logp"], "stock vector")
        v = np.frombuffer(raw, dtype="<f8")
        require(v.shape == (10000,) and np.all(np.isfinite(v) & (v < 0)), "log probabilities")
        arrays.append(v)
    require(canonical(records[0]) == canonical(records[1]), "cross-host observations")
    a, b = arrays
    require(
        np.count_nonzero(a != b) == 3393
        and np.max(np.abs(a.view("<i8") - b.view("<i8"))) == 2
        and np.max(np.abs(a - b)) == 2**-46,
        "known stock-only differences",
    )


def main():
    from report import series

    require(set(PINS) == set(CASES) | {"science", "profiles"}, "archive inventory")
    print("Stock CPU differences across 24 unscored visits", sensitivity())
    scored = schedule()[1:]
    require(
        len(scored) == 10
        and all(
            Counter(column) == Counter(dict.fromkeys(ARMS, 2))
            for column in zip(*scored, strict=True)
        )
        and Counter(p for row in scored for p in pairwise(row))
        == Counter(dict.fromkeys(permutations(ARMS, 2), 2)),
        "balance",
    )
    jobs = {k: read(k) for k in CASES}
    for task, doc in jobs.items():
        require(doc["sources"] == jobs["notebook"]["sources"], "source drift")
        corrupt(task, doc)
    prior = HERE.parent / "development295"
    require(
        sha(prior / "notebook.json") == json.loads((prior / "pins.json").read_bytes())["notebook"],
        "prior notebook",
    )
    stock = json.loads((prior / "notebook.json").read_bytes())["rounds"][0]["entries"]["stock"]
    historical(jobs["notebook"]["rounds"][0]["entries"]["stock"]["result"], stock["result"])
    match = re.search(
        r'<script id="records" type="application/json">(.+?)</script>',
        (HERE / "results.html").read_text(),
    )
    require(match and json.loads(match[1]) == series(jobs), "chart data")
    print("Verified 220 visits, 80 rejected edits, all move traces and 96 independent calculations")


if __name__ == "__main__":
    main()
