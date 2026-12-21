"""One complete paired search and two injection checks with a published wheel."""

import re
from pathlib import Path

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.eclipse_grid.study import ARMS, REFERENCE, plan
from docs.benchmarks.gaussian_pruning import challenge
from docs.benchmarks.infrared_survey import normalize
from docs.benchmarks.long_curve import worker as public

HERE = Path(__file__).resolve().parent
WHEEL_TAG = "preview-20261221-b6811fd"
CLOCKS = ("cpu", "wall")
DATA = ("queries.json", "selection.csv", "eligible.csv", "pairs.csv", "field.json", "field.csv.xz")
FILES = (
    ".github/workflows/infrared-controls.yml",
    "examples/infrared_search.py",
    "examples/neowise_blocks.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    "docs/benchmarks/record_checks.py",
    "docs/benchmarks/eclipse_grid/study.py",
    "docs/benchmarks/gaussian_pruning/challenge.py",
    "docs/benchmarks/gaussian_pruning/million.py",
    "docs/benchmarks/long_curve/worker.py",
    *(
        f"docs/benchmarks/infrared_survey/{file}"
        for file in (
            "archive.py",
            "normalize.py",
            "convert.py",
            "check.py",
            "worker.py",
            "signals.py",
            normalize.LABELS,
            normalize.SUMMARY,
            normalize.SAMPLE,
        )
    ),
    *(
        f"docs/benchmarks/infrared_controls/{file}"
        for file in (
            "METHOD.md",
            "catalog.py",
            "sample.py",
            "science.py",
            "study.py",
            "worker.py",
            "run.py",
            "measure.sh",
        )
    ),
    *(f"docs/releases/{WHEEL_TAG}/{file}" for file in ("timeseries.txt", "SHA256SUMS")),
)


def inputs(practice=False):
    names = () if practice else tuple(f"docs/benchmarks/infrared_controls/{k}" for k in DATA)
    return {name: sha(ROOT / name) for name in (*FILES, *names)}


def schedule(practice=False):
    rounds = plan("smoke" if practice else "j1637")
    return [
        (-1, "stock"),
        (-1, "rust"),
        *((i, arm) for i, group in enumerate(rounds) for arm in group),
    ]


def validate(header, checks, round_id, arm, item, seen):
    """Use the same constraints at acquisition and when reading the published record."""
    audit = round_id == -1
    require(arm in ARMS and item["arm"] == arm and item["audit"] is audit, "arm")
    require(item["input"] == header["input"] and item["warnings"] == [], "inputs or warnings")
    require(item["host"] == header["host"] and item["runtime"] == header["runtime"], "machine")
    require(type(item["pid"]) is int and item["pid"] > 0 and item["pid"] not in seen, "process")
    seen.add(item["pid"])
    package = None if arm in REFERENCE else header["package"]
    require(item["package"] == package, "installation")
    if audit:
        require(arm in ("stock", "rust"), "extra replay")
        require(set(item["results"]) == {"original", "add4", "add8"}, "injection levels")
        for label, result in item["results"].items():
            expected = header["fits" if label == "original" else "field_fits"]
            require(result["fits"] == expected, "replay count")
            for key in ("samples", "file", "edges", "predictions", "decisions"):
                require(re.fullmatch(r"[a-f0-9]{64}", result[key]), "result hash")
        require(item["results"]["original"]["samples"] == header["samples"], "visit data")
        replay = {k: item[k] for k in ("replay", "archive", "results")}
        if arm == "stock":
            require(not checks, "duplicate baseline")
            checks.update(replay)
        else:
            require(canonical(replay) == canonical(checks), "replay disagreement")
        return
    require(item["rust"] == (0 if package is None else header["fits"]), "dispatch count")
    require(canonical(item["result"]) == canonical(checks["results"]["original"]), "output")
    require(item["digest"] == digest(canonical(item["result"])), "fingerprint")
    t = item["timings"]
    require(all(type(x) is int and x > 0 for x in (*t.values(), item["kib"])), "positive costs")
    for clock in CLOCKS:
        require(t[clock] == sum(t[k + "_" + clock] for k in ("prepare", "fit", "finish")), "clock")


def check_header(header):
    h, runtime, pkg = (header[k] for k in ("host", "runtime", "package"))
    require(len(h["cpus"]) == 1 and h["cpus"] == runtime["cpus"], "affinity")
    require(h["environment"] == ENV and runtime["settings"] == public.VARIABLES, "settings")
    require(all(runtime[k] == h[k] for k in ("model", "platform")), "system")
    require(
        h["python"] == "3.12.16" and runtime["versions"] == ["3.12.16", "7.2.4", "2.5.5"],
        "reference stack",
    )
    require(runtime["files"] == challenge.FILES, "reference binaries")
    require(pkg["wheel"] == public.WHEEL and pkg["native"] == public.NATIVE, "public package")
    require(
        pkg["installed"] == 175 and pkg["build"]["target"] == "x86_64-unknown-linux-gnu",
        "wheel installation",
    )
    build = pkg["build"]
    require(
        build["profile"] == "release" and not build["debug_assertions"] and not build["fast_math"],
        "build flags",
    )
    require(0 < header["field_fits"] < header["fits"], "matched fits")
