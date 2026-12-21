"""Conditions for matching the installation, source, input and sequence of timed processes."""

import importlib.metadata
import json
import re
import sys
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.gaussian_pruning import challenge
from docs.benchmarks.infrared_cadence import search
from docs.benchmarks.infrared_controls import study as prior
from docs.benchmarks.infrared_survey import check
from docs.benchmarks.long_curve import worker as public

TAG = "preview-20261221-c4cadf2"
SOURCE = "c4cadf29df8933ca400925d7597bca636fa50e4f"
RELEASE = ROOT / "docs/releases" / TAG
URL = f"https://github.com/BowangLan/rastropy/releases/download/{TAG}/{public.BINARY}"
FILES = (
    ".github/workflows/infrared-cadence.yml",
    "examples/infrared_search.py",
    "examples/neowise_blocks.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    "docs/benchmarks/eclipse_grid/study.py",
    "docs/benchmarks/record_checks.py",
    "docs/benchmarks/long_curve/worker.py",
    "docs/benchmarks/gaussian_pruning/challenge.py",
    "docs/benchmarks/gaussian_pruning/million.py",
    "docs/benchmarks/infrared_survey/check.py",
    "docs/benchmarks/infrared_survey/audit.py",
    "docs/benchmarks/infrared_survey/normalize.py",
    "docs/benchmarks/infrared_controls/catalog.py",
    "docs/benchmarks/infrared_controls/science.py",
    "docs/benchmarks/infrared_controls/study.py",
    str(search.ARCHIVE.relative_to(ROOT)),
    *(
        f"docs/benchmarks/infrared_cadence/{leaf}"
        for leaf in (
            "METHOD.md",
            "PROOF.md",
            "windows.py",
            "search.py",
            "audit.py",
            "study.py",
            "worker.py",
            "run.py",
            "measure.sh",
        )
    ),
)


def sources(practice):
    files = list(FILES)
    if not practice:
        files.extend(
            f"docs/releases/{TAG}/{leaf}"
            for leaf in ("SHA256SUMS", "timeseries.txt", "builds.json")
        )
    return {f: sha(ROOT / f) for f in files}


def load(practice):
    v = search.visits()
    if practice:
        n = int(np.flatnonzero(np.diff(v.offsets) >= 8)[2]) + 1
        end = v.offsets[n]
        v = search.app.Visits(
            v.parents[:n].copy(),
            v.offsets[: n + 1].copy(),
            v.times[:end].copy(),
            v.flux[:, :end].copy(),
            v.errors[:, :end].copy(),
            v.counts[:end].copy(),
        )
    return v


def package(file, practice):
    from rastropy import _native

    dist = importlib.metadata.distribution("rastropy")
    root = Path(sys.prefix).resolve()
    native = Path(_native.__file__).resolve()
    require(file.name == public.BINARY and native.is_relative_to(root), "installed extension")
    require(native.samefile(dist.locate_file("rastropy/" + native.name)), "extension identity")
    if not practice:
        require(json.loads(dist.read_text("direct_url.json"))["url"] == URL, "wheel origin")
    installed = 0
    with ZipFile(file) as z:
        names = z.namelist()
        require(len(names) == len(set(names)), "unique wheel files")
        for name in names:
            if name.endswith(".dist-info/RECORD"):
                continue
            path = Path(dist.locate_file(name)).resolve()
            require(path.is_relative_to(root) and z.read(name) == path.read_bytes(), name)
            installed += 1
    return dict(
        wheel=sha(file), native=sha(native), installed=installed, build=_native.build_info()
    )


def check_header(head):
    host, runtime, pkg = (head[k] for k in ("host", "runtime", "package"))
    require(len(host["cpus"]) == 1 and host["cpus"] == runtime["cpus"], "affinity")
    require(host["environment"] == ENV and runtime["settings"] == public.VARIABLES, "environment")
    require(all(runtime[k] == host[k] for k in ("model", "platform")), "machine")
    require(
        runtime["versions"] == ["3.12.16", "7.2.4", "2.5.5"] and host["python"] == "3.12.16",
        "reference stack",
    )
    require(runtime["files"] == challenge.FILES, "reference binaries")
    require(head["schedule"] == [list(s) for s in prior.schedule(head["practice"])], "worker order")
    build = pkg["build"]
    require(pkg["installed"] == 176 and build["target"] == "x86_64-unknown-linux-gnu", "wheel")
    require(
        build["profile"] == "release" and not build["debug_assertions"] and not build["fast_math"],
        "release flags",
    )
    if not head["practice"]:
        meta = json.loads((RELEASE / "builds.json").read_bytes())
        require(meta["revision"] == SOURCE and meta["tag"] == TAG, "preview revision")
        (entry,) = (r for r in meta["wheels"] if r["name"] == public.BINARY)
        require(pkg["wheel"] == entry["sha"] and pkg["native"] == entry["native"], "public build")


def validate(head, item, mark, arm, seen, reference):
    pid = item["pid"]
    require(type(pid) is int and pid > 0 and pid not in seen, "fresh interpreter")
    seen.add(pid)
    require(item["arm"] == arm and item["audit"] is (mark == -1), "worker identity")
    require(item["host"] == head["host"] and item["runtime"] == head["runtime"], "same host")
    require(
        item["package"] == (None if arm in prior.REFERENCE else head["package"]), "installation"
    )
    require(item["input"] == head["input"] and not item["warnings"], "inputs or warnings")
    values = item["result"]
    require(values["fits"] == 10 * values["patterns"] > 0, "fit count")
    if not head["practice"]:
        require(values["patterns"] == 9549, "eligible calendar")
    for key in ("samples", "calendar", "selected", "outcomes", "edges", "decisions", "predictions"):
        require(re.fullmatch(r"[0-9a-f]{64}", values[key]), "missing fingerprint")
    if not reference:
        require(mark == -1 and arm == "stock", "first reference")
        reference.update(result=values, raw=item["raw"], archive=item["archive"])
    require(canonical(values) == canonical(reference["result"]), "different output")
    if mark == -1:
        require(
            reference["raw"] == item["raw"] and reference["archive"] == item["archive"],
            "different replay",
        )
        expected = (
            []
            if arm == "stock"
            else [["stats.bayesian_blocks", "rust", "measures", values["fits"]]]
        )
        require(item["dispatch"] == expected, "unexpected route")
        return
    t = item["timings"]
    require(type(item["kib"]) is int and item["kib"] > 0, "peak RSS")
    require(all(type(x) is int and x > 0 for x in t.values()), "positive costs")
    for clock in prior.CLOCKS:
        require(t[clock] == sum(t[k + "_" + clock] for k in ("prepare", "fit", "finish")), "clock")


def identity(v):
    return check.arrays(*v)
