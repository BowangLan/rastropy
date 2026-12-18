"""Verify full visit records before using the published timing figures."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from copy import deepcopy

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development355.analysis import ARMS, COUNTS, HERE, SIZES, SOURCE, load, samples
from docs.benchmarks.development355.seal import FILES

# Use the original schedule, workload, target selection and observation checks.
sys.path[:0] = [str(HERE.parent / f"development{n}") for n in (283, 278)]
from analysis import check_holdout  # noqa: E402
from report import VERSIONS, check_survey, hex_digest, positive  # noqa: E402
from run import inputs  # noqa: E402

PRIOR = "64809885072d1ae11c61fb9583d5b7ff34af35ec"
CHECKS = (
    "stock.json",
    "current.json",
    "oracle.json",
    "prove.py",
    "oracle.py",
    "kepler.json",
    "kepler.py",
    "work.json",
    "work.py",
)
RUN = "50406119266"


def read(name):
    return json.loads((HERE / name).read_bytes())


def verify(task, data, pins):
    host = data["host"]
    require(
        data["complete"] is True
        and data["task"] == task
        and data["avx2"] is True
        and data["prior"] == PRIOR
        and data["job"] == RUN
        and host["revision"] == SOURCE
        and len(host["cpus"]) == 1
        and host["python"] == VERSIONS[0]
        and host["environment"] == ENV
        and host["schedule"] == sha(HERE.parent / "development275/schedule.py"),
        "host and revision",
    )
    require(data["build_inputs"] == pins["build_inputs"], "build inputs")
    require(data["sources"] == pins["sources"], "measurement source")
    require(data["kernels"] == pins["kernels"], "kernels")
    for key in ["native", "wheels"]:
        values = data[key]
        require(
            set(values) == {"previous", "current"}
            and len(set(values.values())) == 2
            and all(hex_digest(v) for v in values.values()),
            key,
        )
    old = load(task, HERE.parent / "development283")
    if task == "ztf":
        check_survey(data, {"survey": old})
    else:
        check_holdout(data)
    for tier, size in zip(SIZES, COUNTS[task], strict=True):
        group = data["series"][tier]
        first = group[0]
        historical = old["series"][tier][0]
        require(first["input"] == historical["input"], "historical photometry")
        require(first["warnings"] == historical["warnings"], "warning change")
        require(len(first["output"]["peaks"]) == size, "target count")
        for r in group:
            require(
                r["arm"] in ARMS
                and all(positive(r[k]) for k in ("elapsed_ns", "cpu_ns", "rss_kib")),
                "resources",
            )
    require(len(list(samples(task, data))) == 3, "all tiers")


def negative(task, data, pins):
    changes = [
        (("job",), "wrong"),
        (("host", "revision"), PRIOR),
        (("kernels", "current"), data["kernels"]["previous"]),
        (("build_inputs", "rust/src/bls/short.rs"), "0" * 64),
        (("wheels", "current"), data["wheels"]["previous"]),
        (("avx2",), False),
        (("complete",), False),
    ]
    for tier in SIZES:
        for field, value in [
            ("index", 3),
            ("arm", "unknown"),
            ("native", None),
            ("calls", 0),
            ("input", "0" * 64),
            ("output", {"sha256": "0" * 64, "peaks": []}),
            ("warnings", ["unknown"]),
            ("versions", []),
            ("elapsed_ns", 0),
            ("cpu_ns", -10),
            ("rss_kib", 0),
        ]:
            changes.append((("series", tier, 3, field), value))
    for path, value in changes:
        bad = deepcopy(data)
        parent = bad
        for key in path[:-1]:
            parent = parent[key]
        require(parent[path[-1]] != value, "unchanged negative control")
        parent[path[-1]] = value
        try:
            verify(task, bad, pins)
        except (ValueError, KeyError, TypeError):
            continue
        raise ValueError(f"accepted corruption at {path}")
    return len(changes)


def evidence():
    stock, candidate = read("stock.json"), read("current.json")
    work = read("work.json")
    require(work["script"] == sha(HERE / "work.py"), "work analysis")
    for task, sizes in COUNTS.items():
        rows = [work[task][str(n)] for n in sizes]
        periods = 2048 if task == "ztf" else 512
        require([r["periods"] for r in rows] == [n * periods for n in sizes], "visit counts")
        require(
            [r["over_budget"] for r in rows] == ([0, 5, 10] if task == "ztf" else [0, 0, 0]),
            "modeled fallback",
        )
    oracle = read("oracle.json")
    dense = read("kepler.json")
    k = HERE.parent / "development215/notebook"
    check = dense["checks"]
    require(
        dense["native"] == oracle["native"]
        and dense["script"] == sha(HERE / "kepler.py")
        and dense["observer"] == sha(HERE.parent / "development353/replay.py")
        and dense["comparator"] == sha(k / "check_saved.py")
        and dense["driver"] == sha(k / "measure.py")
        and dense["notebook"] == sha(k / "exoplanets-identifying-transiting-planet-signals.ipynb")
        and dense["dispatch"] == dict(accepted=2, declined=0, restored=True)
        and dense["cells"] == 17
        and dense["plots"] == check["inline_pngs_reference"] == 9
        and check["unique_numeric_blobs"] == [539, 539]
        and check["selected_observations_match"] is True
        and check["different_observations"] == []
        and check["speed_qualified"] is False
        and check["full_state_proven"] is False,
        "Kepler regression",
    )
    require(
        stock.items() <= candidate.items()
        and len(stock["outcomes"]) == 56
        and set(stock["outcomes"].values()) == {"passed"}
        and candidate["scope"] == dict(accepted=17, declined=28, restored=True)
        and oracle["versions"] == VERSIONS
        and oracle["script"] == sha(HERE / "oracle.py")
        and oracle["native"] == candidate["native_sha256"],
        "local release checks",
    )
    for name, values in [
        ("ztf", (32, 131072, 836, 32125290)),
        ("holdout", (64, 65536, 1672, 322521145)),
    ]:
        check = oracle[name]
        require(
            tuple(check[k] for k in ("targets", "trials", "checked", "windows")) == values
            and hex_digest(check["output"])
            and check["input"] == load(name)["series"]["super"][0]["input"],
            "independent checks",
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    pins = read("pins.json")
    require(pins["checks"] == {f: sha(HERE / f) for f in CHECKS}, "local results")
    require(set(pins["build_inputs"]) == set(FILES), "kernel inventory")
    require(set(pins["records"]) == set(COUNTS), "record inventory")
    require(set(pins["sources"]) == set(inputs()), "measurement inventory")
    require(pins["kernels"]["current"] == pins["build_inputs"]["rust/src/bls.rs"], "kernel")
    for path, value in {**pins["sources"], **pins["build_inputs"]}.items():
        require(re.fullmatch("[a-f0-9]{64}", value), "hash")
        if path.startswith(("docs/", "benchmarks/")):
            require(sha(ROOT / path) == value, "measurement code " + path)
        if args.git:
            blob = subprocess.check_output(["git", "show", SOURCE + ":" + path], cwd=ROOT)
            require(hashlib.sha256(blob).hexdigest() == value, path)
    if args.git:
        old = subprocess.check_output(["git", "show", PRIOR + ":rust/src/bls.rs"], cwd=ROOT)
        require(hashlib.sha256(old).hexdigest() == pins["kernels"]["previous"], "prior kernel")
    evidence()
    for task in COUNTS:
        path = HERE / f"{task}.json"
        require(sha(path) == pins["records"][task] and set(read(path.name)) == {task}, "archive")
        record = load(task)
        verify(task, record, pins)
        bad = negative(task, record, pins)
        print(task, "108 visits verified,", bad, "corrupted records rejected")


if __name__ == "__main__":
    main()
