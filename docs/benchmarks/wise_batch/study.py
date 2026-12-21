"""Counterbalance solver and review method and validate the result of every worker."""

import json
import random
import re
from pathlib import Path

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.gaussian_pruning import challenge
from docs.benchmarks.infrared_alerts import search
from docs.benchmarks.infrared_alerts import study as original
from docs.benchmarks.infrared_cadence import study as calendar
from docs.benchmarks.infrared_survey import normalize
from docs.benchmarks.long_curve import worker as public

HERE = Path(__file__).resolve().parent
GROUPS = {"hosts": 3, "injections": 1}
PRIMARY = ("astropy", "rust", "astropy_batch", "rust_batch")
ARMS = (*PRIMARY, *(a + "_repeat" for a in PRIMARY))
STAGES = ("prepare", "fit", "review", "finish")
SEED = 3812026
HEX = re.compile("[0-9a-f]{64}")
PLAN = "f26a3a6091b9415b5043013682abe1db6aeed6197cd705bdec2a80897a5d4cfb"
FITS = "06aa2b28f69044e118cd0eea415d282534bb46f8a6a77091516651c50868e0d3"
JOURNAL = "69e086b72ccf62399ac171eae3dc2d6b878326b6db3e75eb090838bdb3a8acbf"
FILES = (
    "examples/wise_batch.py",
    ".github/workflows/wise-batch.yml",
    *(n for n in original.FILES if not n.startswith(".github/")),
    *(
        f"docs/benchmarks/wise_batch/{n}"
        for n in ("METHOD.md", "PARITY.md", "study.py", "worker.py", "run.py", "measure.sh")
    ),
    *(
        f"docs/benchmarks/infrared_survey/{n}"
        for n in ("archive.py", "convert.py", normalize.LABELS, normalize.SAMPLE, normalize.SUMMARY)
    ),
    "docs/benchmarks/infrared_alerts/evidence/journal.jsonl",
    *(f"docs/releases/{calendar.TAG}/{n}" for n in ("SHA256SUMS", "timeseries.txt", "builds.json")),
)


def sources():
    require(len(set(FILES)) == len(FILES), "study files")
    require(sha(HERE / "METHOD.md") == PLAN, "analysis plan")
    return {p: sha(ROOT / p) for p in FILES}


def prior():
    path = search.HERE / "evidence" / "journal.jsonl"
    require(sha(path) == JOURNAL, "prior Astropy results")
    return json.loads(path.read_bytes().splitlines()[2])["record"]["result"]


def strategy(arm):
    require(arm in ARMS, "arm")
    return arm.startswith("rust"), "_batch" in arm


def schedule(group, practice):
    require(group in GROUPS and type(practice) is bool, "experiment")
    plan = [[-1, arm] for arm in PRIMARY]
    if practice:
        return plan
    plan.extend([0, arm] for arm in ARMS)
    rng = random.Random(SEED)
    arms = list(ARMS)
    for b in range(GROUPS[group]):
        rng.shuffle(arms)
        rows = [[arms[(start + j) % 8] for j in (0, 1, -1, 2, -2, 3, -3, 4)] for start in range(8)]
        rng.shuffle(rows)
        plan.extend([8 * b + i + 1, a] for i, row in enumerate(rows) for a in row)
    return plan


def check_head(head):
    group, practice = head["group"], head["practice"]
    require(head["plan"] == schedule(group, practice), "balanced visits")
    require(HEX.fullmatch(head["input"]), "input fingerprint")
    if group == "hosts" and not practice:
        require(head["input"] == FITS, "observed file")
    host, stack, package = head["host"], head["runtime"], head["package"]
    require(len(host["cpus"]) == 1 and host["cpus"] == stack["cpus"], "one CPU")
    require(host["environment"] == ENV and stack["settings"] == public.VARIABLES, "thread counts")
    require(all(host[k] == stack[k] for k in ("model", "platform")), "worker host")
    require(
        stack["files"] == challenge.FILES and stack["versions"] == ["3.12.16", "7.2.4", "2.5.5"],
        "stock runtime",
    )
    require(
        host["python"] == "3.12.16"
        and host["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"),
        "host",
    )
    b = package["build"]
    require(
        package["installed"] == 176 and b["target"] == "x86_64-unknown-linux-gnu",
        "installed package",
    )
    require(
        b["profile"] == "release"
        and b["opt_level"] == "3"
        and not b["debug_assertions"]
        and not b["fast_math"],
        "release",
    )
    meta = json.loads((calendar.RELEASE / "builds.json").read_bytes())
    require(meta["tag"] == calendar.TAG and meta["revision"] == calendar.SOURCE, "public revision")
    (entry,) = (r for r in meta["wheels"] if r["name"] == public.BINARY)
    require(
        package["wheel"] == entry["sha"] and package["native"] == entry["native"], "published wheel"
    )


def check_result(group, result, practice):
    fields = {"samples", "edges", "decisions", "predictions", "selected"}
    keys = {"samples_count", "fits", "counts", "runs", "alerts"}
    if group == "injections":
        fields.update(("calendar", "outcomes"))
        keys.add("patterns")
        if not practice:
            expected = prior()
            require(all(expected[k] == result[k] for k in expected), "previous Astropy study")
            require((result["runs"], result["alerts"]) == (127, 9514), "injection outcomes")
    else:
        fields.update(("selection", "csv", "exposures"))
        if not practice:
            require((result["samples_count"], result["fits"]) == (823, 1610), "observed sample")
            require((result["runs"], result["alerts"]) == (238, 38), "observed candidates")
    require(
        set(result) == fields | keys and all(HEX.fullmatch(result[k]) for k in fields),
        "fingerprints",
    )
    require(
        0 < result["fits"] <= 2 * result["samples_count"]
        and result["counts"][0] >= 2 * result["fits"],
        "edges",
    )


def validate(head, item, i, seen, reference):
    mark, arm = head["plan"][i]
    rust, _ = strategy(arm)
    require(item["arm"] == arm and item["round"] == mark, "worker role")
    require(item["input"] == head["input"] and item["warnings"] == [], "data or warnings")
    require(
        item["host"] == head["host"] and item["runtime"] == head["runtime"], "machine or libraries"
    )
    require(item["package"] == (head["package"] if rust else None), "solver")
    pid = item["pid"]
    require(type(pid) is int and pid > 0 and pid not in seen, "fresh process")
    seen.add(pid)
    result = item["result"]
    check_result(head["group"], result, head["practice"])
    if not reference:
        require(i == 0 and (mark, arm) == (-1, "astropy"), "reference first")
        reference.update(result)
    require(canonical(result) == canonical(reference), "result mismatch")
    if mark < 0:
        trace = [["stats.bayesian_blocks", "rust", "measures", result["fits"]]] if rust else []
        require(item["dispatch"] == trace, "fit routing")
        require("timings" not in item and "kib" not in item, "audit timings")
    else:
        require("dispatch" not in item, "no timed tracing")
        require(type(item["kib"]) is int and item["kib"] > 0, "resident memory")
        times = item["timings"]
        require(
            set(times)
            == {stage + c for stage in ("", *(s + "_" for s in STAGES)) for c in ("cpu", "wall")},
            "clock keys",
        )
        require(all(type(x) is int and x > 0 for x in times.values()), "duration")
        for clock in ("cpu", "wall"):
            require(times[clock] == sum(times[k + "_" + clock] for k in STAGES), "clock sum")
