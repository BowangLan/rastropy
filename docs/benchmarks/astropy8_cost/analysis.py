"""Within-host comparisons only. Resampling never separates the four visits in a round."""

import csv
import io
import itertools
from statistics import median

from docs.benchmarks.astropy8_cost import study, verify
from docs.benchmarks.astropy8_replay import catalog
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.record_checks import paired

SEED = 3802026
CLOCKS = ("cpu", "wall")
TARGET = {"j1637": "j1637", "infrared": "infrared", "fit": "infrared"}
PLATFORM = {"x86": "Linux x86-64", "arm": "Linux ARM64", "apple": "Apple Silicon"}
NAMES = {"j1637": "Eclipse search", "infrared": "FITS to CSV", "fit": "Blocks fits only"}
PRIMARY = ("stock", "rust")


def estimate(doc, stage, clock):
    """Return seconds. Keep control visits and the unscored warm-up distinguishable."""
    require(stage in TARGET and clock in CLOCKS, "comparison")
    field = ("fit_" if stage == "fit" else "") + clock
    rounds = doc["rounds"]
    require(len(rounds) == 8, "eight measured rounds")
    for d, order in zip([doc["warmup"], *rounds], study.plan(), strict=True):
        require(list(d) == order, "round order")
    summary = paired(rounds, SEED, study.ARMS, field)
    summary["rounds"] = [{a: r[field] / 1e9 for a, r in d.items()} for d in rounds]
    summary["warmup"] = {a: r[field] / 1e9 for a, r in doc["warmup"].items()}
    return summary


def resident(doc):
    return {
        arm: {
            "median": median(r[arm]["rss"] for r in doc["rounds"]) / 2**20,
            "maximum": max(r[arm]["rss"] for r in doc["rounds"]) / 2**20,
        }
        for arm in study.ARMS
    }


def panels(data):
    result = {}
    for host, label in PLATFORM.items():
        jobs = data[host]["jobs"]
        machine = jobs["infrared"]["header"]["host"]
        result[host] = dict(
            platform=label,
            processor=machine["cpu"],
            kernel=machine["kernel"],
            affinity=machine["affinity"],
            times={
                stage: {c: estimate(jobs[job], stage, c) for c in CLOCKS}
                for stage, job in TARGET.items()
            },
            rss={k: resident(doc) for k, doc in jobs.items()},
        )
    return result


def columns(left, right):
    """Find every changed CSV field, keeping missing values distinct from numbers."""
    optional = set(verify.COLUMNS[3:])
    counts = dict.fromkeys(verify.COLUMNS, 0)
    changed = 0
    missing = 0
    largest = 0.0
    for a, b in zip(left, right, strict=True):
        require(a["parent"] == b["parent"], "prediction order")
        changed += int(a != b)
        for k in verify.COLUMNS:
            x, y = a[k], b[k]
            if x == y:
                continue
            counts[k] += 1
            if k in optional and (not x or not y):
                missing += 1
            if k == "score" and x and y:
                largest = max(largest, abs(float(x) - float(y)))
    return dict(cells=counts, different=changed, missing=missing, max_score_difference=largest)


def agreement(data):
    outputs = {
        (host, version): (d["infrared"]["result"], rows)
        for host, site in data.items()
        for version, (d, rows) in site["installs"].items()
    }
    require(set(outputs) == set(itertools.product(PLATFORM, catalog.PYTHONS)), "nine public runs")
    pairs = [columns(x[1], y[1]) for x, y in itertools.combinations(outputs.values(), 2)]
    fields = {k: max(p["cells"][k] for p in pairs) for k in verify.COLUMNS}
    candidates = [sum(bool(r["first"]) for r in rows) for _, rows in outputs.values()]
    selected = [sum(r["passes"] == "1" for r in rows) for _, rows in outputs.values()]
    return {
        "digests": {
            k: len({d[k] for d, _ in outputs.values()})
            for k in ("file", "samples", "edges", "decisions", "predictions")
        },
        "candidates": sorted(set(candidates)),
        "selected": sorted(set(selected)),
        "rows": max(p["different"] for p in pairs),
        "score": max(p["max_score_difference"] for p in pairs),
        "missing": max(p["missing"] for p in pairs),
        "fields": fields,
        "pairs": len(pairs),
    }


def visits(data):
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    extra = [p + "_" + c for p in ("prepare", "fit", "finish") for c in CLOCKS]
    keys = ["serial", "arm", "pid", "start", "end", "rss", "accepted", *CLOCKS, *extra, "science"]
    headers = [
        k + "_ns" if k in (*CLOCKS, *extra) else "rss_bytes" if k == "rss" else k for k in keys
    ]
    writer.writerow(["platform", "workload", "round", "warmup", "position", *headers])
    for host in PLATFORM:
        for job in study.SCENARIOS:
            source = data[host]["jobs"][job]
            for i, block in enumerate([source["warmup"], *source["rounds"]]):
                for j, r in enumerate(block.values()):
                    writer.writerow(
                        [host, job, i, int(i == 0), j + 1, *[r.get(k, "") for k in keys]]
                    )
    return stream.getvalue()


def estimates(results):
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        [
            "platform",
            "stage",
            "clock",
            "astropy_s",
            "rastropy_s",
            "decision",
            "hundred",
            *[
                f"{name}_{part}"
                for name in ("saving_s", "ratio", "astropy_repeat", "rastropy_repeat")
                for part in ("median", "low", "high")
            ],
        ]
    )
    for label, site in results.items():
        for stage, clocks in site["times"].items():
            for clock, r in clocks.items():
                writer.writerow(
                    [
                        label,
                        stage,
                        clock,
                        *(r["median"][k] for k in PRIMARY),
                        r["decision"],
                        int(r["hundred"]),
                        *r["saving"],
                        *r["ratio"],
                        *(v for k in PRIMARY for v in r["checks"][k]),
                    ]
                )
    return stream.getvalue()
