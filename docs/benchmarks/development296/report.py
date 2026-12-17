"""Recreate the wall and CPU tables from complete balanced timing records."""

import argparse
from pathlib import Path

import numpy as np
from study import ARMS, CASES, require
from verify import KEYS, read, revision

PAIRS = (("stock", "current"), ("previous", "current"), ("stock", "control"))
TITLES = {
    "guide": "Photutils guide · hosted",
    "replica": "Photutils guide · local",
    "medium": "VV124 · one exposure",
    "large": "Flats and science · 8 frames",
    "super": "All 24 detector frames",
    "overscan": "Row correction · 8 frames",
    "bitmap": "Full-resolution FITS to PNG",
}


def estimate(ns):
    n = len(ns["stock"])
    i = np.random.default_rng(2962026).integers(0, n, size=(10000, n))
    pairs = []
    for a, b in PAIRS:
        ratios = np.divide(ns[a], ns[b])
        median = float(np.median(ratios))
        low, high = map(float, np.percentile(np.median(ratios[i], axis=1), [2.5, 97.5]))
        decision = "Inconclusive"
        if b == "control":
            decision = "Stable" if low >= 0.95 and high <= 1.05 else "Unstable"
        elif low >= 100:
            decision = "At least 100×"
        elif median > 1.05 and low > 1:
            decision = "Faster"
        elif median < 1 / 1.05 and high < 1:
            decision = "Regression"
        pairs.append(dict(ratio=median, low=low, high=high, decision=decision))
    if pairs[-1]["decision"] != "Stable":
        for p in pairs[:2]:
            p["decision"] = "Unstable control"
    return pairs


def series(jobs):
    result = []
    for phase, field in [("complete", "wall"), ("inner", "inner")]:
        for key, doc in jobs.items():
            if phase == "inner" and doc["task"] in ("guide", "bitmap"):
                continue
            groups = doc["rounds"][1:]
            ns = {arm: [r["entries"][arm][field] for r in groups] for arm in ARMS}
            pairs = estimate(ns)
            result.append(
                dict(
                    title=TITLES[key],
                    task=key,
                    phase=phase,
                    pairs=pairs,
                    rounds=len(groups),
                    stable=pairs[-1]["decision"] == "Stable",
                    seconds={k: float(np.median(v)) / 1e9 for k, v in ns.items()},
                )
            )
    return result


def table(jobs, *, fresh=False, confirmation=False):
    titles = TITLES | ({"guide": "Photutils guide · fresh"} if fresh else {})
    if confirmation:
        scope = "The [confirmation](CONFIRMATION.md) does not update the project ledger."
    elif fresh:
        scope = "These fresh results do not update the project ledger."
    else:
        scope = "Only the hosted guide is used for the project ledger."
    print(f"""# Image display intervals{" on the second hosted runner" if confirmation else ""}

Times are elapsed seconds,
with medians by configuration and paired medians with 95% bootstrap
intervals by comparison. The [protocol](METHOD.md) defines stability,
timing boundaries and sample sizes. For the guide, previous includes
Gaussian rendering. For detector files, previous includes FITS reading.
Current adds display percentiles. {scope}
Compare within rows. The execution table gives the revision for each task.
""")
    rows = series(jobs)
    for phase in ("complete", "inner"):
        part = [r for r in rows if r["phase"] == phase]
        if not part:
            continue
        if phase == "complete":
            print("## Complete operations\n")
        else:
            print("""## Time inside simple_norm

Includes construction of the interval and normalization object for
all frames, measured in the same visits. Excludes reading, applying
the stretch, generating thumbnails and writing the sheet.
""")
        print(
            "| Workload | Stock | Control | Previous | Current | Stock/current | "
            "Previous/current | Stock/control | vs stock | vs previous |"
        )
        print("|---|---:|---:|---:|---:|---|---|---|---|---|")
        for row in part:
            fields = [titles[row["task"]]] + [f"{row['seconds'][k]:.5f}" for k in ARMS]
            fields.extend("{ratio:.3f}× [{low:.3f}, {high:.3f}]".format(**p) for p in row["pairs"])
            fields.extend(p["decision"] for p in row["pairs"][:2])
            print("| " + " | ".join(fields) + " |")
        print()
    for field in ("cpu", "rss"):
        if field == "cpu":
            print("## Process CPU seconds\n\nMedian over complete timed visits.\n")
        else:
            print("""## Process peak RSS in MiB

One fresh worker per configuration. These figures include interpreter
startup, input checks, imports and the audited operation. Sampling stops
before decoding the generated PNG for validation.
""")
        print("| Workload | Stock | Control | Previous | Current |")
        print("|---|---:|---:|---:|---:|")
        for key, doc in jobs.items():
            if field == "cpu":
                vals = [
                    np.median([x["entries"][k]["cpu"] for x in doc["rounds"][1:]]) / 1e9
                    for k in ARMS
                ]
            else:
                vals = [doc["audit"][k]["rss"] / 1024 for k in ARMS]
            print(
                "| "
                + titles[key]
                + " | "
                + " | ".join(f"{x:.5f}" if field == "cpu" else f"{x:.2f}" for x in vals)
                + " |"
            )
        print()
    print("""## Execution and parity

The gate compares every recorded output and requires the expected
native call counts before pairwise timing.

| Workload | CPU model | Rounds | Rust intervals per visit in audit | Revision |
|---|---|---:|---:|---|""")
    for k, v in jobs.items():
        rev = v["host"]["revision"]
        print(
            f"| {titles[k]} | {v['host']['model']} | {len(v['rounds']) - 1} | {len(v['inputs'])} "
            f"| [{rev[:8]}](https://github.com/BowangLan/rastropy/commit/{rev}) |"
        )
    if "guide" in jobs and "replica" in jobs:
        a, b = (jobs[k]["audit"]["stock"]["output"] for k in ("guide", "replica"))
        diffs = sorted(k for k in a if a[k] != b[k])
        print(
            f"\nBetween the two guide hosts, {len(a) - len(diffs)} of {len(a)} "
            "stock observations were identical."
        )
        if diffs:
            print("The differing fields were " + ", ".join(diffs) + ".")


def load(folder=None, *, confirmation=False):
    if confirmation:
        return {key: read(key, confirmation=True) for key in CASES}
    if folder is None:
        return {key: read(key) for key in KEYS}
    jobs = {key: read(key, folder) for key in CASES if (folder / key).is_dir()}
    require(jobs, "missing runs")
    first = next(iter(jobs.values()))
    for job in jobs.values():
        require(
            job["identity"] == first["identity"]
            and job["host"] | {"revision": ""} == first["host"] | {"revision": ""},
            "mixed machines or wheels",
        )
    if len({r["host"]["revision"] for r in jobs.values()}) != 1:
        require(
            all(
                r["host"]["revision"] == revision(k) and r == read("replica" if k == "guide" else k)
                for k, r in jobs.items()
            ),
            "mixed runs",
        )
    return jobs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    runs = parser.add_mutually_exclusive_group()
    runs.add_argument("--fresh", type=Path, help="measure.sh output directory")
    runs.add_argument("--confirmation", action="store_true", help="second hosted runner")
    args = parser.parse_args()
    table(
        load(args.fresh, confirmation=args.confirmation),
        fresh=args.fresh is not None,
        confirmation=args.confirmation,
    )
