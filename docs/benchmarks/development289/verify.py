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

REVISION = "ac5563dd2fc2c00a857715f9e856058a0d292395"
PINS = {
    "medium": "8d073a5925a17d6e01246cd5ab55506d5251cd2f56f8c9b2949f052217964712",
    "large": "b48ec1a28146d098fc59e5c8123780cf2c8c5734813eb70c1cff951a879f8ff8",
    "super": "749aefae7a12f5220f51e8ade72b89fb2edb8fd41fb745c969bb76d592b6464c",
    "notebook": "e7d19b8d2e2e6121772fffc0808b4be5c5fc1d1e486ff3cc9de1d94bded82547",
    "dispatch-local": "d3383ef39176ce9995e6fee7c69a9b0c2002de71d1bf8117be856be7920ba70a",
    "dispatch-a": "e72cddec4607242098a67d10a3458e31bc80248dc6f50d8bf2d5251cecab1b1f",
    "dispatch-b": "c9c6c85904f47a371674ba808e087ac19ba448f7a14fe2dd66a5d58906ca91dd",
    "profiles": "c1e425984a4d982a3824ac10f7c081ebff1bd5c64f0fc797a41acb3911510351",
    "science": "20a9c604f16b8bea8a7bf0792809a54be69d3884d7fcffacaf3da6fbac689be8",
    "limits": "6303431b3ecc8ef0d7c7c0b2c5c5689531081028d39985bdd56b68b47cc5ccfd",
    "upstream": "21437926dcc03841e08cb2d04907bef30fc0d90d09431d574134416ad777ab5a",
}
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
    return json.loads(path.read_bytes())


def digest(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value)


def array(a, shape, dtype="<f8"):
    require(a["shape"] == shape and a["dtype"] == dtype and digest(a["sha256_c"]), "array")


def scientific(task, row):
    result = row["result"]
    require(result["warnings"] == [], "unexpected warnings")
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
    array(result["grid"], [32, 4])
    values = np.asarray(result["values"], dtype="<f8")
    require(
        values.shape == (32, 4)
        and hashlib.sha256(values.tobytes()).hexdigest() == result["grid"]["sha256_c"],
        "serialized grid",
    )
    diff = np.abs(values - np.asarray(data["grid"]))
    require(np.all(diff <= [0, 1e-9, 1e-9, 1e-9]), "independent diagnostic")
    return diff.max(axis=0).tolist()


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
        ((*a, "trace"), {"value": 0}),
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


def main():
    from report import series

    require(
        [r["rows"] for r in pinned("limits")] == [127, 128, 2**22, 2**22 + 1], "boundary evidence"
    )
    results = pinned("upstream")
    require(
        results["lenstronomy"]["error"] is None
        and results["hierarc"]["error"][0] == "NotImplementedError",
        "upstream",
    )
    scored = schedule()[1:]
    require(
        all(Counter(column) == Counter(dict.fromkeys(ARMS, 2)) for column in zip(*scored))
        and Counter(p for row in scored for p in pairwise(row))
        == Counter(dict.fromkeys(permutations(ARMS, 2), 2)),
        "balance",
    )
    jobs = {k: read(k) for k in CASES}
    for task, doc in jobs.items():
        require(doc["sources"] == jobs["notebook"]["sources"], "source drift")
        corrupt(task, doc)
    match = re.search(
        r'<script id="records" type="application/json">(.+?)</script>',
        (HERE / "results.html").read_text(),
    )
    require(match and json.loads(match[1]) == series(jobs), "chart data")
    print("Verified 144 lens visits, 56 rejected edits, all recorded grids and likelihood traces")


if __name__ == "__main__":
    main()
