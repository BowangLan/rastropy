"""One Astropy 8 reference, one installed release, independent repeat measurements."""

import hashlib
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.eclipse_grid import study as eclipse
from docs.benchmarks.infrared_survey import normalize

HERE = Path(__file__).resolve().parent
ARMS = eclipse.ARMS
SCENARIOS = ("infrared", "j1637")
EDITION = "0.13.0+astropy8"
TAG = "timeseries8-20261221-7e4200f"
RELEASE = ROOT / "docs/releases" / TAG
AP = "8.0.3"
NUMPY = "2.5.5"
VERSION = "3.12.16"
SETTINGS = {**ENV, "VECLIB_MAXIMUM_THREADS": "1", "BLIS_NUM_THREADS": "1"}
ARCH = {
    ("Linux", "x86_64"): "x86",
    ("Linux", "aarch64"): "arm",
    ("Darwin", "arm64"): "apple",
}
FILES = (
    ".github/workflows/astropy8-cost.yml",
    "benchmarks/__init__.py",
    "benchmarks/keller_bls.py",
    "scripts/check_timeseries_wheel.py",
    "examples/ztf_blocks.py",
    "examples/keller_population.py",
    "examples/neowise_blocks.py",
    "examples/infrared_search.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    "docs/benchmarks/record_checks.py",
    "docs/benchmarks/keller-bls/j1637.csv",
    "docs/benchmarks/keller-bls/astropy-j1637.json",
    "docs/benchmarks/keller_sample/epochs.csv",
    "docs/benchmarks/arm_timeseries/probe.py",
    *(
        f"docs/benchmarks/astropy8_replay/{name}"
        for name in ("public.py", "catalog.py", "audit.py", "probe.py", "wheels.json")
    ),
    *(
        f"docs/benchmarks/astropy8_replay/{platform}{version}.json"
        for platform in ("apple", "arm", "x86")
        for version in ("311", "312", "313")
    ),
    "docs/benchmarks/eclipse_grid/study.py",
    "docs/benchmarks/eclipse_grid/worker.py",
    *(
        f"docs/benchmarks/infrared_survey/{file}"
        for file in (
            "archive.py",
            "normalize.py",
            "convert.py",
            "check.py",
            "photometry.py",
            "signals.py",
            "replay.py",
            normalize.LABELS,
            normalize.SAMPLE,
            normalize.SUMMARY,
        )
    ),
    *(
        f"docs/benchmarks/astropy8_cost/{file}"
        for file in ("METHOD.md", "study.py", "measure.sh", "worker.py", "run.py")
    ),
    *(f"docs/releases/{TAG}/{file}" for file in ("timeseries.txt", "SHA256SUMS", "builds.json")),
)


def manifest():
    return {name: sha(ROOT / name) for name in FILES}


def canonical(value):
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def stamp():
    return datetime.now(timezone.utc).isoformat()


def system():
    return ARCH[(platform.system(), platform.machine())]


def plan(practice=False):
    rounds = eclipse.plan("j1637")
    if practice:
        return [list(ARMS)]
    return rounds


def versions():
    import astropy
    import numpy as np

    return [platform.python_version(), astropy.__version__, np.__version__]


def installation():
    from importlib.metadata import distribution

    import rastropy
    from rastropy import _native

    pkg = distribution("rastropy")
    require(pkg.version == rastropy.__version__ == EDITION, "edition")
    lib = Path(_native.__file__).resolve()
    require(lib.is_relative_to(Path(sys.prefix).resolve()), "native install")
    require(lib.samefile(pkg.locate_file("rastropy/" + lib.name)), "module path")
    info = _native.build_info()
    require(
        info["profile"] == "release" and not info["fast_math"] and not info["debug_assertions"],
        "native build",
    )
    return dict(native=sha(lib), build=info)


def check_environment(host):
    require(
        host["env"] == SETTINGS and host["versions"] == [VERSION, AP, NUMPY],
        "interpreter and threads",
    )
    require(host["label"] == ARCH[(host["system"], host["machine"])], "platform")
    mask = host["affinity"]
    if host["system"] == "Linux":
        require(len(mask) == 1 and type(mask[0]) is int and mask[0] >= 0, "single logical CPU")
    else:
        require(mask is None, "macOS affinity")
    require(host["cpu"] and host["kernel"] and host["system"] in ("Linux", "Darwin"), "hardware")
    require(all(len(s) == 64 for s in host["modules"].values()), "reference modules")


def check_result(job, r, practice=False):
    if job == "j1637":
        eclipse.verify_outcome("smoke" if practice else job, r)
    else:
        require(job == "infrared", "workload")
        x, y = r["inputs"], r["outputs"]
        require(x["n"] == 823 and x["sizes"][0] == 317755 and x["fits"] == 1610, "exposures")
        require(y["fits"] == x["fits"] and y["samples"] == x["visits"], "fits and input")
        require(y["counts"] == [13349, 1538], "boundaries and fits with changes")
        for k in ("file", "edges", "decisions", "predictions", "samples"):
            require(len(y[k]) == 64, "output fingerprint")


def check_visit(record, job, arm, host, engine):
    require(job in SCENARIOS and arm in ARMS, "experiment")
    require(record["arm"] == arm and record["job"] == job, "position")
    require(record["environment"] == digest(host), "same runtime")
    native = arm not in eclipse.REFERENCE
    require(record["engine"] == (engine if native else None), "native identity")
    expected_calls = 1610 if job == "infrared" else 1
    require(record["accepted"] == (expected_calls if native else 0), "dispatch")
    require(record["warnings"] == [] and record["restored"] is True, "state")
    require(type(record["rss"]) is int and record["rss"] > 0, "RSS")
    require(type(record["pid"]) is int and record["pid"] > 0, "PID")
    require(record["start"] < record["end"], "UTC stamps")
    for key in ("cpu", "wall"):
        value = record[key]
        require(type(value) is int and value > 0, "positive duration")
        if job == "infrared":
            parts = [record[p + "_" + key] for p in ("prepare", "fit", "finish")]
            require(
                all(type(t) is int and t > 0 for t in parts) and sum(parts) == value, "clock stages"
            )
