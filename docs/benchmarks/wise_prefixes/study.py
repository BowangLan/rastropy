"""Pair solver and review choices on one fixed population of WISE histories."""

import json
import random
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.wise_history import study as history

HERE = Path(__file__).resolve().parent
METHOD = "3dfcccd880bf144fc41b7b5972a5e5cd333dceea8cfb37de82ed62a683b80310"
RECORDED = "53c6dee0fd9c4144cce54e2499babd4c5890ef8ffb008ea98eccbc8eaeebe7be"
JOURNAL = "docs/benchmarks/wise_history/evidence/journal.jsonl"
FILES = (
    "examples/wise_prefixes.py",
    "examples/wise_batch.py",
    ".github/workflows/wise-prefixes.yml",
    *(p for p in history.FILES if not p.startswith(".github/")),
    JOURNAL,
    "docs/benchmarks/wise_batch/PARITY.md",
    *(
        f"docs/benchmarks/wise_prefixes/{p}"
        for p in (
            "METHOD.md",
            "PARITY.md",
            "study.py",
            "measure.sh",
            "run.py",
            "worker.py",
        )
    ),
)
PRIMARY = ("astropy", "direct", "astropy_batch", "direct_batch")
ARMS = (*PRIMARY, *(arm + "_repeat" for arm in PRIMARY))
SEED = 8152026


def sources():
    require(len(FILES) == len(set(FILES)), "unique source inventory")
    require(sha(HERE / "METHOD.md") == METHOD, "study plan")
    return {p: sha(ROOT / p) for p in FILES}


def previous():
    """The earlier run fixes the installation, inputs and answers. Never reuse its times."""
    raw = (ROOT / JOURNAL).read_bytes()
    require(digest(raw) == RECORDED, "prior Astropy journal")
    lines = raw.splitlines()
    first = json.loads(lines[2])["record"]
    require(first["arm"] == "astropy" and first["round"] == -1, "previous stock answer")
    return json.loads(lines[0]), first


def schedule(practice):
    plan = [[-1, arm] for arm in PRIMARY]
    if practice:
        return plan
    plan.extend([0, arm] for arm in ARMS)
    rng = random.Random(SEED)
    labels = list(ARMS)
    for block in range(2):
        rng.shuffle(labels)
        rows = [[labels[(i + j) % 8] for j in (0, 1, -1, 2, -2, 3, -3, 4)] for i in range(8)]
        rng.shuffle(rows)
        plan.extend([8 * block + i + 1, arm] for i, row in enumerate(rows) for arm in row)
    return plan


def strategy(arm):
    require(arm in ARMS, "solver and review arm")
    return arm.replace("_batch", ""), "batch" if "_batch" in arm else "individual"


def check_head(h):
    require(type(h["practice"]) is bool, "run type")
    require(canonical(h["plan"]) == canonical(schedule(h["practice"])), "study order")
    require(set(h["sources"]) == set(FILES), "source inventory")
    require(all(history.HEX.fullmatch(x) for x in h["sources"].values()), "source hashes")
    require(
        h["sources"][JOURNAL] == RECORDED
        and h["sources"]["docs/benchmarks/wise_prefixes/METHOD.md"] == METHOD,
        "design",
    )
    prior, answer = previous()
    for group, keys in (
        ("host", ("environment", "python", "schedule")),
        ("runtime", ("settings", "versions", "files")),
    ):
        for k in keys:
            require(canonical(h[group][k]) == canonical(prior[group][k]), "prior " + k)
    # The installed extension asks the current CPU for the vector width
    # used by jackknife_stats. Only that value can vary between hosts.
    # Per-worker comparisons below still include the observed width.
    actual = h["package"]
    expected = prior["package"]
    lanes = actual["build"].get("jackknife_variance_lanes")
    require(type(lanes) is int and lanes in (1, 4, 8), "runtime variance width")
    build = dict(expected["build"], jackknife_variance_lanes=lanes)
    require(canonical(actual) == canonical(dict(expected, build=build)), "same public wheel")
    require(len(h["host"]["cpus"]) == 1, "one CPU")
    require(all(h["host"][k] == h["runtime"][k] for k in ("cpus", "model", "platform")), "machine")
    require(history.HEX.fullmatch(h["input"]), "input hash")
    if not h["practice"]:
        require(h["input"] == prior["input"] == answer["input"], "same WISE visits")
    return answer


def validate(head, item, index, seen, reference, previous_answer):
    """Check the review assignment and apply the original per-solver evidence contract."""
    mark, arm = head["plan"][index]
    solver, review = strategy(arm)
    require(
        item["arm"] == arm and item["review"] == review and item["solver"] == solver,
        "review and solver",
    )
    require(type(item["round"]) is int and item["round"] == mark, "round")
    # The original validator knows the solver arms, including repeats. The
    # separate review assignment is already checked against the frozen order.
    evidence = {k: v for k, v in item.items() if k not in ("solver", "review")}
    evidence["arm"] = solver
    plan = [[n, strategy(a)[0]] for n, a in head["plan"]]
    history.validate({**head, "plan": plan}, evidence, index, seen, reference)
    if index == 0 and not head["practice"]:
        for k in ("result", "prefixes", "archive"):
            require(canonical(item[k]) == canonical(previous_answer[k]), "prior Astropy " + k)
