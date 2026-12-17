"""Verify the two-build measurements and replay the paired comparisons offline."""

import argparse
import base64
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

import numpy as np
from protocol import (
    ARMS,
    BEFORE,
    CASES,
    HERE,
    ROOT,
    SOURCES,
    STATIC,
    check,
    manifest,
    require,
    schedule,
    sha,
)

# Share exactly the original estimators, observation checks and reference integrals.
sys.path.insert(0, str(HERE.parent / "development297"))
import verify as prior  # noqa: E402
from report import PAIRS, TITLES, series  # noqa: E402,F401

REVISION = "96c07897e5f2b8b5b7d4a09a2e0ab3b204eb8c93"


def pinned(task):
    pins = json.loads((HERE / "pins.json").read_bytes())
    path = HERE / f"{task}.json"
    require(sha(path) == pins[task], f"{task} digest")
    return path


def observations(task, doc):
    host = doc["host"]
    group = doc["group"]
    require(
        host["python"] == "3.12.16"
        and host["environment"] == prior.ENV
        and host["platform"].startswith("Linux")
        and host["model"]
        and re.fullmatch("[0-9a-f]{40}", host["revision"])
        and host["schedule"] == sha(HERE.parent / "development275/schedule.py"),
        "host",
    )
    require(
        2 <= len(group) <= 4
        and all(type(i) is int and i >= 0 for i in group)
        and group == sorted(set(group))
        and host["cpus"] == group[:1],
        "CPU sets",
    )
    require(
        doc["task"] == task
        and doc["before_revision"] == BEFORE
        and all(prior.digest(doc[k]) for k in ("before_binary", "before_wheel", "binary", "wheel"))
        and doc["before_binary"] != doc["binary"]
        and doc["before_wheel"] != doc["wheel"],
        "builds",
    )
    first = doc["rounds"][0]["entries"]["stock"]
    require(first["versions"] == prior.VERSIONS, "dependencies")
    prior.scientific(task, first)
    for i, (order, group) in enumerate(zip(schedule(), doc["rounds"], strict=True)):
        require(group["order"] == order and set(group["entries"]) == set(order), "order")
        for arm, row in group["entries"].items():
            check(task, arm, row, first, i == 0, doc)
            require(all(type(i) is int for i in row["cpus"]), "CPU id")
            require(row["density_lanes"] is None or type(row["density_lanes"]) is int, "width")
            if i == 0:
                require(prior.canonical(row["trace"]) == prior.canonical(first["trace"]), "trace")
            require(prior.canonical(row["result"]) == prior.canonical(first["result"]), "result")


def read(task, folder=None):
    raw = (pinned(task) if folder is None else folder / "measurements.json").read_bytes()
    doc = json.loads(raw)
    require(raw == prior.canonical(doc), "canonical archive")
    if folder is None:
        require(doc["host"]["revision"] == REVISION, "measured revision")
        selected = {k: sha(ROOT / k) for k in STATIC}
    elif doc["host"]["revision"] == REVISION:
        selected = json.loads(pinned(task).read_bytes())["sources"]
    else:
        selected = manifest()
    require(
        set(doc["sources"]) == set(SOURCES)
        and all(map(prior.digest, doc["sources"].values()))
        and selected.items() <= doc["sources"].items(),
        "sources",
    )
    observations(task, doc)
    return doc


def load(folder=None):
    jobs = {}
    for task in CASES:
        if folder is None:
            jobs[task] = read(task)
        elif (folder / task).exists():
            jobs[task] = read(task, folder / task)
    require(
        jobs and len({d["host"]["revision"] for d in jobs.values()}) == 1, "missing or mixed jobs"
    )
    first = next(iter(jobs.values()))
    require(all(d["sources"] == first["sources"] for d in jobs.values()), "source drift")
    return jobs


def corrupt(task, doc):
    a = ("rounds", 0, "entries", "serial")
    b = ("rounds", 2, "entries", "previous")
    c = ("rounds", 0, "entries", "parallel")
    value = "chain" if task == "notebook" else "grid"
    mutations = [
        ((*a, "calls"), {}),
        ((*a, "restored"), False),
        ((*a, "native"), doc["before_binary"]),
        ((*a, "density_lanes"), 0),
        ((*b, "native"), doc["binary"]),
        ((*b, "density_lanes"), 8),
        ((*b, "configuration"), "serial"),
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
        (("before_wheel",), doc["wheel"]),
        (("before_revision",), REVISION),
        (("lanes",), 2),
    ]
    for keys, bad in mutations:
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
    return len(mutations)


def cross_run(task, doc):
    """Quantify differences between two stock runs independently of within-run checks."""
    a, b = [
        deepcopy(d["rounds"][0]["entries"]["stock"]["result"]) for d in (doc, prior.pinned(task))
    ]
    if task == "notebook":
        if a == b:
            return 0, 0, 0.0
        path = HERE.parent / "development281/replays.json"
        require(
            sha(path) == "72acee6a8d9b4921cff3d6087b512f6e83b1d44d6e69a34676cf2a22a3de90cb",
            "replay archive",
        )
        vectors = json.loads(path.read_bytes())["vectors"]

        def scores(entry):
            key = entry["logp"].pop("sha256_c")
            raw = base64.b64decode(vectors[key], validate=True)
            require(len(raw) == 80000 and hashlib.sha256(raw).hexdigest() == key, "stock logp")
            return np.frombuffer(raw, dtype="<f8")
    else:

        def scores(entry):
            entry["grid"].pop("sha256_c")
            values = np.asarray(entry.pop("values"), dtype="<f8")
            entry["params"] = values[:, :2].tolist()
            return values[:, 2]

    x, y = scores(a), scores(b)
    require(prior.canonical(a) == prior.canonical(b), "other stock observations")
    require(all(np.all(np.isfinite(v) & (v < 0)) for v in (x, y)), "finite negative scores")
    return (
        int(np.count_nonzero(x != y)),
        int(np.max(np.abs(x.view("<i8") - y.view("<i8")))),
        float(np.max(np.abs(x - y))),
    )


def history(sources):
    """Require both measured commits in the local repository, without fetching."""

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT)

    require(git("rev-parse", REVISION + "^").decode().strip() == BEFORE, "previous commit")
    changes = git(
        "diff",
        "--name-only",
        BEFORE,
        REVISION,
        "--",
        "Cargo.toml",
        "Cargo.lock",
        "build.rs",
        "pyproject.toml",
        "uv.lock",
        "rust",
        "src",
    )
    require(
        set(changes.decode().splitlines())
        == {
            "build.rs",
            "rust/src/flat_distance.rs",
            "rust/src/lens_ensemble.rs",
            "rust/src/lens_ensemble/exp_table.rs",
            "rust/src/lens_ensemble/lanes.rs",
            "src/rastropy/THIRD_PARTY_NOTICES.txt",
        },
        "release source changes",
    )
    for path, expected in sources.items():
        require(hashlib.sha256(git("show", REVISION + ":" + path)).hexdigest() == expected, path)
    print(f"Verified parent, package changes and {len(sources)} measured sources against Git")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git", action="store_true", help="Also verify the local commit history")
    args = parser.parse_args()
    require(set(json.loads((HERE / "pins.json").read_bytes())) == set(CASES), "inventory")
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
    jobs = load()
    if args.git:
        history(jobs["notebook"]["sources"])
    count = 0
    for task, doc in jobs.items():
        count += corrupt(task, doc)
        print(
            task,
            "stock variation across experiments (changed, steps, absolute)",
            cross_run(task, doc),
        )
    match = re.search(
        r'<script id="records" type="application/json">(.+?)</script>',
        (HERE / "results.html").read_text(),
    )
    require(match and json.loads(match[1]) == series(jobs), "chart data")
    print(f"Verified 220 visits, {count} rejected edits, move traces and 96 reference scores")


if __name__ == "__main__":
    main()
