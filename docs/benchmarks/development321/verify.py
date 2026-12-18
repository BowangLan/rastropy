"""Recheck schedules, exposure data, product bytes, dispatch and negative controls."""

import argparse
import hashlib
import re
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

from analysis import COMMIT, JOB, read
from binning import ARMS as BIN_ARMS
from binning import schedule

# The shared scheduler also has a sibling measure.py. Resolve this study first.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from measure import ARMS, HERE, INPUT, ROOT, TIERS, orders, require, sha, sources, validate  # noqa: E402
from schedule import ENV  # noqa: E402

LOCAL = "2be789891210dc9db453a5315d5c5fb042ae4541"
HOSTED = "a0aa228a26e9e3b6eafa3fe4071e6cca25711fe0"


def digest(value):
    require(re.fullmatch(r"[a-f0-9]{64}", value), "SHA-256")


def check_host(doc, revision):
    info = doc["host"]
    require(info["revision"] == revision and info["environment"] == ENV, "runtime environment")
    require(info["python"] == "3.12.16" and len(info["cpus"]) == 1, "interpreter and CPU pin")
    require(info["schedule"] == sha(HERE.parent / "development275/schedule.py"), "scheduler")
    digest(doc.get("native", doc.get("binary")))


def check_size(doc, tier):
    check_host(doc, COMMIT)
    require(doc["run"] == JOB and doc["tier"] == tier and doc["input"] == INPUT, "job")
    expect = read("audit")["results"][tier]
    rows = doc["records"]
    require(len(rows) == 13, "rounds")
    stock = rows[0]["arms"]["stock"]
    require(stock["data"] == expect["data"], "NumPy input")
    require(stock["data"]["longest"] <= 4096 and stock["data"]["sources"] <= TIERS[tier], "domain")
    obs = stock["observed"]
    digest(obs["file"])
    for k in ("scores", "selected"):
        require([c["data"] for c in obs[k]["columns"]] == expect[k], "NumPy scores")
    require(obs["grouped"]["edges"] == expect["edges"], "visit partition")
    require(obs["grouped"]["keys"] == expect["scores"][0], "source order")
    for i, (row, order) in enumerate(zip(rows, [list(ARMS), *orders(ARMS, 3)], strict=True)):
        require(row["order"] == order == list(row["arms"]), "order")
        for arm in order:
            validate(row["arms"][arm], stock, arm, doc["native"], i == 0)


def reject(doc, tier):
    probes = [
        (("host", "revision"), "other"),
        (("records", 0, "order"), []),
        (("records", 0, "arms", "current", "calls"), {}),
        (("records", 3, "arms", "control", "binary"), doc["native"]),
        (("records", 4, "arms", "current", "ns", "callback", 0), 0),
        (("records", 5, "arms", "current", "observed", "file"), "0" * 64),
        (("records", 6, "arms", "current", "observed", "grouped", "edges"), []),
        (("records", 7, "arms", "packed", "observed", "selected", "columns", 1, "unit"), "s"),
        (("records", 8, "arms", "current", "data", "missing"), 0),
        (("records", 9, "arms", "stock", "peak_kib"), -1),
        (("records", 10, "arms", "stock", "observed", "scores", "columns", 1, "data", 2), "0" * 64),
        (("records", 11, "arms", "current", "observed", "selected", "columns", 1, "flags"), 0),
        (("records", 12, "arms", "current", "ns", "total", 1), 1),
    ]
    for path, value in probes:
        bad = deepcopy(doc)
        dest = bad
        for k in path[:-1]:
            dest = dest[k]
        dest[path[-1]] = value
        try:
            check_size(bad, tier)
        except ValueError:
            continue
        raise AssertionError(path)
    return len(probes)


def check_bins(doc, revision):
    check_host(doc, revision)
    require(
        doc["sources"] == {k: sha(HERE / k) for k in ("binning.py", "kepler.py", "BINNING.md")},
        "files",
    )
    local = read("bins")
    require(set(doc["records"]) == {"finite_times", "quality_zero"}, "Kepler cases")
    for key, records in doc["records"].items():
        baseline = local["records"][key][0]["arms"]["stock"]["observed"]
        check = read("kepler")[key]
        for case in check.values():
            require(case["accepted"] == 2 and case["fallbacks"] == {}, "reference replay")
            require(case["warnings"] == case["replayed"] == case["invalid"] * 2, "warning counts")
            require(
                case["samples"] == baseline["samples"] and case["bins"] == baseline["bins"], "shape"
            )
            require(baseline["warnings"] == case["invalid"], "all-NaN groups")
        for name in ("before", "after", "messages"):
            digest(baseline[name])
        for row, order in zip(records, schedule(), strict=True):
            require(row["order"] == order == list(row["arms"]), "Kepler order")
            for arm in BIN_ARMS:
                v = row["arms"][arm]
                require(
                    v["observed"] == baseline and min(v["wall"], v["cpu"]) > 0, "Kepler observation"
                )
                counts = v["counts"]
                if arm == "current":
                    require(counts["nanstd"] == counts["accepted"] == 1, "scatter dispatch")
                    require(counts["rows"] == baseline["samples"], "rows")
                    require(
                        counts["groups"] == baseline["bins"] - check["nanstd"]["omitted"], "groups"
                    )
                    require(
                        counts.get("all_nan_original_groups", 0) == baseline["warnings"], "replay"
                    )
                else:
                    require(counts == {}, "stock counts")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--git", action="store_true", help="check the exact timed ZTF source revision"
    )
    args = parser.parse_args()
    files = read("digests")
    require(set(files) == {*TIERS, "numeric", "audit", "bins", "hosted", "kepler"}, "manifest")
    for key, pin in files.items():
        require(sha(HERE / (key + ".json")) == pin, "changed " + key)
    records = read("medium")["sources"]
    require(records.keys() == sources().keys(), "source list")
    for path, pin in records.items():
        if path.startswith(("docs/", ".github/")):
            require(sha(ROOT / path) == pin, path)
        if args.git:
            blob = subprocess.check_output(["git", "show", f"{COMMIT}:{path}"], cwd=ROOT)
            require(hashlib.sha256(blob).hexdigest() == pin, path)
    rejected = 0
    for tier in TIERS:
        doc = read(tier)
        require(doc["sources"] == records, "common implementation")
        check_size(doc, tier)
        rejected += reject(doc, tier)
    for key, rev in (("bins", LOCAL), ("hosted", HOSTED)):
        check_bins(read(key), rev)
    print("Verified 156 ZTF and 156 Kepler visits. Rejected", rejected, "changed records.")


if __name__ == "__main__":
    main()
