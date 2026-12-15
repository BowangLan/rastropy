"""Check paired upstream reports and rerun the offline scheduling journal audit."""

import json
from collections import Counter
from pathlib import Path

from benchmarks.observing import require, summary

HERE = Path(__file__).resolve().parent
RECORDS = HERE / "consumer-checks"


def check_upstream(suite, files, passed, skipped):
    a, b = [
        json.loads((RECORDS / f"{suite}-{mode}.json").read_bytes()) for mode in ("stock", "scope")
    ]
    require(a.pop("mode") == "stock" and b.pop("mode") == "scope", "upstream mode")
    require(a.pop("routes") == [], "stock dispatch")
    calls = b.pop("routes")
    require(a == b and a["suite"] == suite, "upstream event or profile mismatch")
    require(a["astropy"] == "7.2.4" and len(set(a["files"])) == files, "upstream files")
    totals = Counter(entry[2] for entry in a["events"])
    require(totals == Counter(passed=passed, skipped=skipped), "upstream totals")
    require(all(e[0].split("::")[0] in a["files"] for e in a["events"]), "upstream IDs")
    require(any(r[1:3] == ["rust", "reuse"] and r[3] > 0 for r in calls), "no reuse")
    if suite == "astroplan":
        require(a["astroplan"] == "0.10.1", "Astroplan version")
        for reason, n in [("reuse", 28), ("subset", 81)]:
            require(["observing.moon98", "rust", reason, n] in calls, "lunar dispatch")


def main():
    native = json.loads((HERE / "measurements.json").read_bytes())["native"]
    results = []
    for case in ("original", "adapted"):
        lines = (RECORDS / f"{case}.jsonl").read_bytes().splitlines()
        records = list(map(json.loads, lines))
        results.append(summary(records, case))
        require(records[-1]["native"] == native, "scheduler binary")
    require(results == json.loads((RECORDS / "summary.json").read_bytes()), "scheduler results")
    check_upstream("astroplan", 7, 86, 0)
    # This pytest hook records the expected failure as a skipped call.
    check_upstream("astropy", 6, 137, 4)
    print("Both schedule journals and 227 paired upstream events match")


if __name__ == "__main__":
    main()
