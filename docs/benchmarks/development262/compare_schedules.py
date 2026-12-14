"""Compare both independently collected series without overwriting a source identity."""

import json
from pathlib import Path

from benchmarks.observing import check_schedule, jobs, summary
from benchmarks.time_objects import require

HERE = Path(__file__).resolve().parent
BUILD = "746f2f0af602b6d0c3723742a72b27fee624b4755fb9c862b3bcbb07fe42b77e"
INITIAL = "dccc3986aa45a0483b11b29c08b9a0905c2b987032b4b2aa0603945f58bdddd0"


def read(folder, case):
    path = HERE / folder / f"{case}.jsonl"
    return list(map(json.loads, path.read_text().splitlines()))


def compare(case):
    early = read("initial", case)
    latest = read("raw", case)
    result = summary(latest, case)
    require([r["job"] for r in early] == jobs(case), "initial order")
    for old, new in zip(early, latest, strict=True):
        require(old["runner"] == INITIAL, "unexpected initial code")
        for k in ["input", "routes", "job", "native", "identity"]:
            require(old[k] == new[k], f"changed {k}")
    require(latest[-1]["native"] == BUILD, "candidate identity")

    # One shared mapping demands byte identity for each plot number and
    # observed label order across all six fresh processes, including A/B.
    pixels = {}
    records = early + latest
    outputs = [check_schedule(r["output"], case == "adapted", pixels) for r in records]
    require(all(x == outputs[0] for x in outputs), "scientific output changed")
    stock = [r["output"]["figures"] for r in records if r["job"][-1] in ("A", "B")]
    matches = []
    for row in records:
        if row["job"][-1] == "C":
            figures = row["output"]["figures"]
            matches.append(sum(any(s[i] == f for s in stock) for i, f in enumerate(figures)))
    result.update(plot_order_pairs=len(pixels), candidate_matches_across_runs=matches)
    return result


if __name__ == "__main__":
    print(json.dumps([compare(c) for c in ("original", "adapted")], indent=2, sort_keys=True))
