"""Summarize the three nested clocks, retaining every round and both stock arms."""

import argparse
import json
from pathlib import Path

import numpy as np

from benchmarks import masked_visits as study

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "jobs"
PLAN_HASH = "29d59bdf730e3c39fa59372d95515b4d41542ba5b9d25c97dea28500dc167c47"
CHECKSUM_HASH = "fcfaf6cf0350a956f1c1973fdadf6917d60502e0aa239b83e55c0dea9f0d5897"
CLOCKS = {
    "elapsed_ns": "Local file to selection",
    "catalog_ns": "Loaded table to selection",
    "callbacks_ns": "Three group callbacks",
}
ROUTES = [
    ["table.group_by", "rust", "", 1],
    *[["table.groups.aggregate", "rust", f, 1] for f in sorted(study.CALLS)],
]


def require(test, message):
    if not test:
        raise ValueError(message)


def archive_checksums(folder, tiers):
    names = ["plan.json", *(f"{t}.jsonl" for t in tiers)]
    return "".join(f"{study.digest(folder / k)}  {k}\n" for k in names)


def load_plan(folder, archived):
    path = folder / "plan.json"
    plan = json.loads(path.read_text())
    tiers = plan["tiers"]
    require(tiers and len(tiers) == len(set(tiers)) and set(tiers) <= study.TIERS.keys(), "tiers")
    require(plan["data"] == study.PINNED_REFERENCE["sha256"], "survey tile")
    require(plan["seed"] == study.SEED, "seed")
    require(plan["driver"] == study.digest(study.__file__), "driver digest")
    require(plan["reader"] == study.digest(study.ROOT / "benchmarks/ztf.py"), "reader digest")
    if archived:
        # This binds the measured revision, native image, CPU and Python sources.
        # Later library revisions may change without rewriting the old experiment.
        require(study.digest(path) == PLAN_HASH and tiers == list(study.TIERS), "archived plan")
        require(study.digest(folder / "SHA256SUMS") == CHECKSUM_HASH, "archive membership")
        require(
            (folder / "SHA256SUMS").read_text() == archive_checksums(folder, tiers),
            "raw archive checksum",
        )
    else:
        for name, sha in plan["python_sources"].items():
            require(study.digest(study.ROOT / "src/rastropy" / name) == sha, "Python sources")
    return plan


def check_rows(rows, tier, native):
    require(len(rows) == len(study.ARMS) * (study.REPETITIONS + 1), "missing or extra runs")
    ref = rows[0]
    science = ref["scientific"]
    require(
        0 < science["selected"] <= science["sources"] <= study.TIERS[tier]
        and 0 < science["masked"] < science["visits"] <= science["raw"]
        and 20 * science["sources"] <= science["visits"] - science["masked"],
        "catalog counts",
    )
    require(set(science["summaries"]) == set(study.CALLS), "callback digests")
    for row, (i, arm) in zip(rows, study.schedule(tier), strict=True):
        study.validate(row, ref, tier, i, arm, native)
        require(row["dispatch"] == (ROUTES if arm == "rust" else []), "dispatch")
        for name in (*CLOCKS, "cpu_ns", "rss_kib"):
            require(type(row[name]) is int, "expected integer observations")


def compare(samples):
    """A single matrix of indices preserves the pairing across all three arms."""
    data = np.array(samples, dtype=np.float64)
    require(data.shape == (3, study.REPETITIONS), "expected three complete arms")
    require(np.all(np.isfinite(data) & (data > 0)), "invalid samples")
    n = study.REPETITIONS
    indices = np.random.default_rng(study.SEED).integers(0, n, (10_000, n))
    medians = np.median(data, axis=1)
    a, b, c = np.median(data[:, indices], axis=-1)
    control = np.percentile(a / b, [2.5, 97.5])
    interval = np.percentile(a / c, [2.5, 97.5])
    ratio = medians[0] / medians[2]
    if control[0] < 0.95 or control[1] > 1.05:
        result = "inconclusive"
    elif interval[0] >= 100 and ratio > 1.05:
        result = "100×"
    elif ratio > 1.05 and interval[0] > 1:
        result = "gain"
    else:
        result = "no gain established"
    return {
        "seconds": (medians / 1e9).tolist(),
        "control": [control[0], medians[0] / medians[1], control[1]],
        "speed": [interval[0], ratio, interval[1]],
        "decision": result,
    }


def summarize(folder=ARCHIVE):
    plan = load_plan(folder, folder == ARCHIVE)
    results = {}
    for tier in plan["tiers"]:
        rows = [json.loads(r) for r in (folder / f"{tier}.jsonl").read_text().splitlines()]
        check_rows(rows, tier, plan["native"])
        if results:
            require(rows[0]["versions"] == next(iter(results.values()))["versions"], "versions")
        batches = [[r for r in rows if r["arm"] == arm and r["index"]] for arm in study.ARMS]

        def samples(field):
            return [[row[field] for row in batch] for batch in batches]

        s = rows[0]["scientific"]
        results[tier] = {
            "versions": rows[0]["versions"],
            "counts": {k: s[k] for k in ("raw", "visits", "masked", "sources", "selected")},
            "clocks": {k: compare(samples(k)) for k in CLOCKS},
            "setup": float(
                np.median([(r["elapsed_ns"] - r["catalog_ns"]) / 1e9 for r in batches[2]])
            ),
            "cpu": (np.median(samples("cpu_ns"), axis=1) / 1e9).tolist(),
            "mib": (np.max(samples("rss_kib"), axis=1) / 1024).tolist(),
        }
    return plan, results


def interval(v, digits):
    low, middle, high = v
    return f"{middle:.{digits}f} [{low:.{digits}f}, {high:.{digits}f}]"


def report(plan, results):
    python, astropy, numpy, arrow = next(iter(results.values()))["versions"]
    yield "# ZTF variability from a local survey tile\n"
    yield f"Measured revision `{plan['source']}` on logical CPU {plan['cpu']}."
    yield f"Python {python}, Astropy {astropy}, NumPy {numpy}, PyArrow {arrow}.\n"
    yield "Each prefix includes the smaller prefixes. Each arm ran in a fresh process."
    yield "All recorded scientific digests agreed within each size, including round zero."
    yield "No worker reported a warning. Each accelerated worker reported one Rust grouping"
    yield "and one Rust call for each of the three aggregates.\n"
    yield "| Size | Objects read | Visits read | Visits kept | Masked in kept | Groups | Selected |"
    yield "|---|---:|---:|---:|---:|---:|---:|"
    for t, data in results.items():
        counts = [study.TIERS[t], *data["counts"].values()]
        yield f"| {t} | " + " | ".join(f"{x:,}" for x in counts) + " |"
    yield "\nA and B are independent stock runs. C uses Rastropy. Times are medians in"
    yield "seconds for rounds 1–9. Ratios show paired 95% bootstrap intervals. A/B"
    yield "must stay inside [0.95, 1.05]. Decisions use unrounded values. Only the"
    yield "first clock measures the complete task. See the [method](METHOD.md)."
    for clock, label in CLOCKS.items():
        yield f"\n## {label}\n"
        yield "| Size | A (s) | B (s) | C (s) | A/B | A/C speedup | Decision |"
        yield "|---|---:|---:|---:|---:|---:|---|"
        for t, data in results.items():
            record = data["clocks"][clock]
            fields = [
                t,
                *(f"{v:.5f}" for v in record["seconds"]),
                interval(record["control"], 4),
                interval(record["speed"], 2),
                record["decision"],
            ]
            yield "| " + " | ".join(fields) + " |"
    yield "\n## Time before grouping\n"
    yield "The first column of times is the median of the within-run differences"
    yield "between elapsed and catalog time in C. It includes scope entry, local"
    yield "reading, filtering and building the table. The budget divides the observed"
    yield "A median by 100, without any adjustment for measurement uncertainty.\n"
    yield "| Size | C before grouping (s) | Entire budget at 100× (s) |"
    yield "|---|---:|---:|"
    for t, data in results.items():
        budget = data["clocks"]["elapsed_ns"]["seconds"][0] / 100
        yield f"| {t} | {data['setup']:.5f} | {budget:.5f} |"
    yield "\n## Resource use\n"
    yield "Median process CPU seconds for the primary interval and maximum worker"
    yield "RSS in MiB through scope exit, excluding round zero. RSS includes imports"
    yield "and other interpreter state. It measures the process high water mark.\n"
    yield "| Size | A CPU | B CPU | C CPU | A MiB | B MiB | C MiB |"
    yield "|---|---:|---:|---:|---:|---:|---:|"
    for t, data in results.items():
        items = [*data["cpu"], *data["mib"]]
        yield f"| {t} | " + " | ".join(f"{v:.3f}" for v in items) + " |"


def chart_records(results):
    # Keep enough precision for the page and stable encoding across supported NumPy versions.
    rows = {}
    for name, row in results.items():
        clocks = {}
        for k, record in row["clocks"].items():
            clocks[k] = {
                f: [round(float(x), 9) for x in record[f]] for f in ("seconds", "control", "speed")
            }
            clocks[k]["decision"] = record["decision"]
        rows[name] = {"counts": row["counts"], "clocks": clocks}
    return json.dumps(rows, separators=(",", ":"))


def chart(results, refresh=False):
    path = HERE / "results.html"
    prefix = '<script id="records" type="application/json">'
    page = path.read_text()
    require(page.count(prefix) == 1, "chart records")
    start, rest = page.split(prefix)
    block, tail = rest.split("</script>", maxsplit=1)
    payload = chart_records(results)
    if refresh:
        path.write_text(start + prefix + payload + "</script>" + tail)
    else:
        require(payload == block, "chart drift")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=Path, default=ARCHIVE)
    parser.add_argument("--refresh-chart", action="store_true")
    args = parser.parse_args()
    folder = args.jobs.resolve()
    plan, results = summarize(folder)
    if folder == ARCHIVE:
        chart(results, args.refresh_chart)
    elif args.refresh_chart:
        parser.error("Only the archived measurements can populate the public chart")
    print("\n".join(report(plan, results)))
