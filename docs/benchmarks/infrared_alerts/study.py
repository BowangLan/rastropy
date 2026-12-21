"""Pinned source, environment and process checks for the single-visit study."""

import re

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.infrared_alerts import search
from docs.benchmarks.infrared_cadence import study as calendar
from docs.benchmarks.infrared_controls import study as prior

METHOD = "714fdfd36153d29725cbb42fa7af45abaa9f7ecbb495b06c8089594399d2d64d"
FILES = (
    ".github/workflows/infrared-alerts.yml",
    "examples/wise_followup.py",
    "docs/benchmarks/infrared_cadence/study.py",
    "docs/benchmarks/infrared_cadence/search.py",
    "docs/benchmarks/infrared_cadence/windows.py",
    *(
        x
        for x in calendar.FILES
        if not x.startswith((".github/", "docs/benchmarks/infrared_cadence/"))
    ),
    *(
        "docs/benchmarks/infrared_alerts/" + s
        for s in (
            "METHOD.md",
            "PROOF.md",
            "search.py",
            "audit.py",
            "study.py",
            "run.py",
            "worker.py",
            "measure.sh",
        )
    ),
)
PARTS = ("prepare", "fit", "finish")


def sources(practice):
    require(sha(search.HERE / "METHOD.md") == METHOD, "precommitted design")
    paths = list(FILES)
    if not practice:
        paths.extend(
            f"docs/releases/{calendar.TAG}/{f}"
            for f in ("SHA256SUMS", "timeseries.txt", "builds.json")
        )
    require(len(paths) == len(set(paths)), "inventory")
    return {p: sha(ROOT / p) for p in paths}


def validate(head, item, mark, arm, seen, reference):
    pid = item["pid"]
    require(type(pid) is int and pid > 0 and pid not in seen, "fresh worker")
    seen.add(pid)
    inspect = mark == -1
    require(item["arm"] == arm and item["audit"] is inspect, "worker identity")
    require(item["host"] == head["host"] and item["runtime"] == head["runtime"], "host and runtime")
    require(
        item["package"] == (None if arm in prior.REFERENCE else head["package"]), "installation"
    )
    require(item["input"] == head["input"] and item["warnings"] == [], "input state")
    fit = item["result"]
    require(
        (fit["patterns"], fit["fits"]) == ((66, 940) if head["practice"] else (3962, 57154)),
        "sample sizes",
    )
    if not head["practice"]:
        require(fit["samples_count"] == 1164 + 7 * 3962, "all inputs")
    for key in ("samples", "calendar", "selected", "outcomes", "edges", "decisions", "predictions"):
        require(re.fullmatch(r"[a-f0-9]{64}", fit[key]), "complete fingerprints")
    if not reference:
        require(inspect and arm == "stock", "reference first")
        reference.update(result=fit, raw=item["raw"], archive=item["archive"])
    require(canonical(fit) == canonical(reference["result"]), "agreement with Astropy")
    if inspect:
        require("timings" not in item and "kib" not in item, "untimed audit")
        for key in ("raw", "archive"):
            require(
                item[key] == reference[key] and re.fullmatch(r"[a-f0-9]{64}", item[key]),
                "replay identity",
            )
        trace = (
            [] if arm == "stock" else [["stats.bayesian_blocks", "rust", "measures", fit["fits"]]]
        )
        require(item["dispatch"] == trace, "accepted native fits")
        return
    require(all(k not in item for k in ("dispatch", "raw", "archive")), "no instrumentation")
    t = item["timings"]
    require(type(item["kib"]) is int and item["kib"] > 0, "resident memory")
    expected = {p + c for p in ("", "prepare_", "fit_", "finish_") for c in prior.CLOCKS}
    require(
        set(t) == expected and all(type(x) is int and x > 0 for x in t.values()), "clock fields"
    )
    for c in prior.CLOCKS:
        require(t[c] == sum(t[p + "_" + c] for p in PARTS), "clock sum")
