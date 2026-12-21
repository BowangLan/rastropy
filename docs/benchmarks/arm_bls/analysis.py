"""Summarize verified J1637 visits. Never pool clocks, hosts or primary and repeat visits."""

import csv
import io
from statistics import median

from docs.benchmarks.arm_bls import study
from docs.benchmarks.development275.schedule import require

PLATFORMS = {"arm": "Linux ARM64", "apple": "Apple Silicon"}
CLOCKS = {"cpu": "CPU time", "wall": "Elapsed time"}
PRIMARY = dict(zip(study.ARMS[::2], study.ARMS[1::2], strict=True))
NAMES = {"stock": "Astropy 8.0.3", "preview": "Public preview", "rust": "NEON build"}
FAMILY = {member: main for main, other in PRIMARY.items() for member in (main, other)}


def stable(interval):
    _, low, high = interval
    return low >= 0.95 and high <= 1.05


def panel(record, label):
    head = record["head"]
    machine = head["host"]
    require(machine["label"] == label, "host label")
    rounds = [record["warmup"], *record["rounds"]]
    visits = []
    for cycle, (row, order) in enumerate(zip(rounds, study.schedule(), strict=True)):
        require(list(row) == order, "round order")
        for position, (arm, data) in enumerate(row.items(), 1):
            visits.append(
                {
                    "round": cycle,
                    "position": position,
                    "arm": arm,
                    "method": FAMILY[arm],
                    "repeat": int(arm not in PRIMARY),
                    **{field: data[field] for field in ("cpu", "wall", "rss")},
                }
            )
    memory = {}
    for arm in study.ARMS:
        sizes = [r[arm]["rss"] for r in record["rounds"]]
        memory[arm] = {"median": median(sizes) / 2**20, "maximum": max(sizes) / 2**20}
    clocks = {}
    for key, summary in record["estimates"].items():
        medians = {}
        checks = {}
        for pair, row in summary.items():
            a, _, b, _ = study.PAIRS[pair]
            for k in (a, b):
                value = row["checks"][k]
                require(checks.setdefault(k, value) == value, "repeat estimates")
            for k, v in row["median"].items():
                require(medians.setdefault(k, v) == v, "median times")
            passed = all(stable(row["checks"][k]) for k in (a, b))
            require(passed == (row["decision"] != "Withheld"), "repeat decision")
        require(set(checks) == set(PRIMARY) and set(medians) == set(study.ARMS), "all methods")
        clocks[key] = {"median": medians, "checks": checks, "pairs": summary}
    require(set(clocks) == set(CLOCKS), "two clocks")
    scores = {version: head["checks"][version]["objectives"] for version in ("7", "8")}
    return dict(
        platform=PLATFORMS[label],
        processor=machine["cpu"],
        kernel=machine["kernel"],
        clock=clocks,
        memory=memory,
        visits=visits,
        tests=scores,
    )


def panels(data):
    require(set(data) == set(PLATFORMS), "two hosts")
    return {k: panel(data[k], k) for k in PLATFORMS}


def visits(results):
    output = io.StringIO()
    out = csv.writer(output, lineterminator="\n")
    out.writerow(
        ("host", "round", "position", "arm", "method", "repeat", "cpu_ns", "wall_ns", "rss_bytes")
    )
    for label, row in results.items():
        for visit in row["visits"]:
            out.writerow(
                (
                    label,
                    *(
                        visit[k]
                        for k in (
                            "round",
                            "position",
                            "arm",
                            "method",
                            "repeat",
                            "cpu",
                            "wall",
                            "rss",
                        )
                    ),
                )
            )
    return output.getvalue()


def estimates(results):
    output = io.StringIO()
    out = csv.writer(output, lineterminator="\n")
    out.writerow(
        (
            "host",
            "clock",
            "baseline",
            "candidate",
            "decision",
            "baseline_seconds",
            "candidate_seconds",
            *(
                f"{field}_{point}"
                for field in ("ratio", "seconds_saved", "baseline_check", "candidate_check")
                for point in ("median", "low", "high")
            ),
        )
    )
    for label, doc in results.items():
        for clock, summary in doc["clock"].items():
            for pair, row in summary["pairs"].items():
                a, _, b, _ = study.PAIRS[pair]
                out.writerow(
                    (
                        label,
                        clock,
                        a,
                        b,
                        row["decision"],
                        row["median"][a],
                        row["median"][b],
                        *row["ratio"],
                        *row["saving"],
                        *row["checks"][a],
                        *row["checks"][b],
                    )
                )
    return output.getvalue()
