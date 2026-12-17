"""Validate the complete solar experiment and summarize paired timing samples."""

import argparse
import json
import re
from collections import Counter
from itertools import pairwise, permutations
from pathlib import Path

import numpy as np
from run import ARMS, CASES, HERE, SEED, encode, require, schedule, sha, sources, validate

KERNELS = {
    "previous": "e0644da1939daa37925f1c90257c53cd564823be2c09973d2259a9c1a7e66e73",
    "current": "5845f717a749f508d5d2788f5776f973b143cdf1f1ffa2a10639912ea2e46c69",
}
WRAPPERS = {
    "previous": "0fd1281a573e0f1b18ca29bc1ac9d70ad168a3d0709b2310dea05f6c92c3ea1a",
    "current": "8c92c29f8592ce13ede3764ae5e6dfb98d783d3bd72d85281f8113055d301cb1",
}
ENV = {
    "OMP_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "RAYON_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
    "TZ": "UTC",
    "MPLBACKEND": "Agg",
    "SOURCE_DATE_EPOCH": "1483228800",
    "PYTHONHASHSEED": "0",
}
VERSIONS = {
    "astropy": "7.2.4",
    "numpy": "2.5.5",
    "erfa": "2.0.1.5",
    "scipy": "1.18.1",
    "sunpy": "8.0.1",
    "reproject": "0.21.0",
    "matplotlib": "3.11.2",
}
FITS = "49bda3ad85bb83825d76b0cccc6a3aae5662d9106a208d0f9d7ceb9c97e3abe4"
SOURCE = "98dbefe0f388739236f2321d6fc736b57d27209f869005fd27fa904aff5ed208"
MAPS = ("aiamap", "out_warp", "out_warp_with_screen")
COUNTS = {
    "gallery": [0, 696287, 505651],
    "medium": [486416, 486416],
    "large": [1945594, 487167],
    "super": [7782281, 487558],
}
PAIRS = (
    ("stock", "current"),
    ("stock", "serial"),
    ("previous", "current"),
    ("serial", "current"),
    ("stock", "control"),
)
TITLES = {
    "gallery": "Differential rotation · Full example",
    "medium": "Solar μ · 1,048,576 positions",
    "large": "Solar μ · 4,194,304 positions",
    "super": "Solar μ · 16,777,216 positions",
}


def digest(x):
    return isinstance(x, str) and re.fullmatch("[a-f0-9]{64}", x)


def check_plan(plan):
    require(plan["cases"] == list(CASES) and plan["seed"] == SEED, "case selection")
    cpus = plan["cpus"]
    require(
        1 <= len(cpus) <= 4
        and cpus == sorted(set(cpus))
        and all(type(x) is int and x >= 0 for x in cpus)
        and plan["model"]
        and plan["platform"].startswith("Linux")
        and re.fullmatch("[a-f0-9]{40}", plan["revision"]),
        "machine identity",
    )
    require(plan["environment"] == ENV and plan["python"] == "3.12.16", "runtime")
    expected = sources()
    if plan["revision"] == "3095f1d12cfa49ceea44b6f02e8a21094424ca5c":
        expected["Cargo.lock"] = sha(HERE.parent / "builds/5efe330/Cargo.lock.txt")
    require(plan["sources"] == expected, "source mismatch")
    builds = plan["builds"]
    require(builds.keys() == KERNELS.keys(), "missing build")
    for arm, row in builds.items():
        require(
            row["geometry"] == KERNELS[arm] and row["wrapper"] == WRAPPERS[arm],
            "geometry build identity",
        )
    for field in ("wheel", "native"):
        hashes = {row[field] for row in builds.values()}
        require(len(hashes) == 2 and all(map(digest, hashes)), "build digests")


def check_stock(first):
    require(first["versions"] == VERSIONS, "package versions")
    require(first["sample"] == FITS and first["source"] == SOURCE, "reference inputs")
    series = first["series"]
    gallery = series["gallery"]
    expected = dict(zip(MAPS, gallery["arrays"][:3], strict=True))
    require(len(set(gallery["arrays"])) == 5, "three maps and two canvases")
    names = set()
    for _, namespace, emitted, maps in gallery["checkpoints"]:
        require(
            namespace == sorted(set(namespace))
            and set(maps) == set(MAPS).intersection(namespace)
            and names <= set(maps)
            and all(expected[k] == v for k, v in maps.items())
            and type(emitted) is int
            and emitted >= 0,
            "statement observations",
        )
        names = set(maps)
    require(names == set(MAPS), "missing maps")
    for name, row in series.items():
        require(row["counts"] == COUNTS[name], "missing pixels or sample counts")
        require(digest(row["output"]) and all(map(digest, row["arrays"])), "output digest")
        if name != "gallery":
            require(
                len(row["arrays"]) == 3 and row["arrays"][-1] == expected["aiamap"],
                "grid input",
            )
        for category, message in row["warnings"]:
            require(category and message, "empty warning")


def check_trace(series):
    for name, row in series.items():
        native = Counter()
        for op, backend, reason, count in row["calls"]:
            require(backend in ("rust", "astropy") and reason and type(count) is int, "call")
            if backend == "rust":
                native[op.split(".")[-1]] += count
        if name == "gallery":
            require(native["norm"] > 0 and native["_wrap_at"] > 0, "missing native operation")
        else:
            strips = {"medium": 1, "large": 4, "super": 16}[name]
            require(
                native
                == Counter(
                    _wrap_at=4 * strips,
                    transform=strips,
                    to_cartesian=strips,
                    dot=strips,
                    cross=strips,
                ),
                "different grid operations",
            )


def audit(record):
    plan = record["plan"]
    check_plan(plan)
    rounds = record["rounds"]
    require(len(rounds) == 11, "incomplete experiment")
    first = rounds[0]["entries"]["stock"]
    for i, (group, order) in enumerate(zip(rounds, schedule(), strict=True)):
        entries = group["entries"]
        require(
            group["index"] == i and group["order"] == order and set(entries) == set(ARMS),
            "order or membership",
        )
        for arm, entry in entries.items():
            validate(entry, plan, arm, i == 0, entries["stock"], first)
            series = entry["series"]
            rss = [series[c]["peak_kib"] for c in CASES]
            require(rss == sorted(rss), "peak RSS decreased")
            if i == 0 and arm in ("serial", "current"):
                check_trace(series)
    check_stock(first)
    orders = [group["order"] for group in rounds[1:]]
    require(
        all(Counter(col) == Counter(dict.fromkeys(ARMS, 2)) for col in zip(*orders))
        and Counter(pair for row in orders for pair in pairwise(row))
        == Counter(dict.fromkeys(permutations(ARMS, 2), 2)),
        "unbalanced positions or transitions",
    )


def ratio(values, boot):
    low, high = np.percentile(np.median(values[boot], axis=1), [2.5, 97.5])
    return dict(ratio=float(np.median(values)), low=float(low), high=float(high))


def classify(pair, stable):
    if not stable:
        return "Inconclusive"
    if pair["low"] >= 100:
        return "At least 100×"
    if pair["ratio"] > 1.05 and pair["low"] > 1:
        return "Gain"
    if pair["ratio"] < 1 / 1.05 and pair["high"] < 1:
        return "Regression"
    return "Inconclusive"


def summarize(name, rounds, boot):
    samples = {arm: [g["entries"][arm]["series"][name] for g in rounds] for arm in ARMS}

    def values(field):
        return {a: np.array([r[field] for r in rows]) for a, rows in samples.items()}

    times = values("wall_ns")
    cpu = values("cpu_ns")
    pairs = [ratio(times[a] / times[b], boot) for a, b in PAIRS]
    control = pairs[-1]
    stable = control["low"] >= 0.95 and control["high"] <= 1.05
    control["decision"] = "Stable" if stable else "Unstable"
    for p in pairs[:-1]:
        p["decision"] = classify(p, stable)
    return dict(
        title=TITLES[name],
        seconds={arm: float(np.median(times[arm]) / 1e9) for arm in ARMS},
        cpu={arm: float(np.median(cpu[arm]) / 1e9) for arm in ARMS},
        cores={arm: float(np.median(cpu[arm] / times[arm])) for arm in ARMS},
        rss={arm: float(rows.max() / 1024) for arm, rows in values("peak_kib").items()},
        pairs=pairs,
        stable=stable,
    )


def analyze(record):
    audit(record)
    boot = np.random.default_rng(SEED).integers(0, 10, size=(10000, 10))
    return [summarize(name, record["rounds"][1:], boot) for name in CASES]


def render(record, rows):
    plan = record["plan"]
    revision = plan["revision"]
    link = "https://github.com/BowangLan/rastropy/commit/" + revision
    lines = [
        "# Solar reprojection and disk geometry",
        "",
        f"Measured [{revision[:7]}]({link}) on {plan['model']} with "
        f"{len(plan['cpus'])} logical CPUs in the affinity set. Python {plan['python']}, "
        f"SunPy {VERSIONS['sunpy']}, Astropy {VERSIONS['astropy']}.",
        "",
        "All 55 processes matched the selected reference observations on all four cases.",
        "The [schedule and decisions](METHOD.md) reserve the first five processes",
        "for correctness. The remaining ten rounds contribute paired timing ratios.",
        "An unstable stock/control comparison makes that endpoint inconclusive.",
        "Intervals are 95% bootstrap estimates. Ratios above one favor the second arm.",
        "",
        "| Case | Numerator / denominator | Median | Interval | Decision |",
        "|---|---|---:|---:|---|",
    ]
    for name, row in zip(CASES, rows, strict=True):
        for (a, b), p in zip(PAIRS, row["pairs"], strict=True):
            lines.append(
                f"| {name} | {a} / {b} | {p['ratio']:.3f}× | "
                f"{p['low']:.3f}–{p['high']:.3f} | {p['decision']} |"
            )
    lines += [
        "",
        "## Resource cost",
        "",
        "Stock and control are independent Astropy processes. Previous is the preceding",
        "revision. Serial requests one worker. Current requests up to four. Median wall",
        "and process CPU times are in seconds. CPU/wall is the median of the individual",
        "ratios. Peak RSS is the largest high water mark in MiB, including earlier cases",
        "in the process. Process startup and result verification are outside the clock.",
        "",
        "| Case | Arm | Wall | CPU | CPU/wall | Peak RSS |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for name, row in zip(CASES, rows, strict=True):
        for arm in ARMS:
            lines.append(
                f"| {name} | {arm} | {row['seconds'][arm]:.4f} | "
                f"{row['cpu'][arm]:.4f} | {row['cores'][arm]:.3f} | {row['rss'][arm]:.1f} |"
            )
    lines += [
        "",
        "## Checked observations",
        "",
        "Gallery counts give NaNs in the input and the two reprojections in order.",
        "Grid counts give finite subpixel samples and observed pixels with coverage.",
        "Calls are from the current build in the unscored round. Warnings exclude",
        "preparation. Full hashes and ordered warnings are in the [records](measurements.json).",
        "",
        "| Case | Counts | Rust calls | Delegations | Warnings | Output SHA-256 prefix |",
        "|---|---|---:|---:|---:|---|",
    ]
    for name in CASES:
        row = record["rounds"][0]["entries"]["current"]["series"][name]
        counts = ", ".join(map(str, row["counts"]))
        calls = Counter()
        for _, backend, _, count in row["calls"]:
            calls[backend] += count
        lines.append(
            f"| {name} | {counts} | {calls['rust']} | {calls['astropy']} | "
            f"{len(row['warnings'])} | `{row['output'][:16]}` |"
        )
    return "\n".join(lines) + "\n"


def read(path):
    raw = path.read_bytes()
    data = json.loads(raw)
    require(raw == encode(data) + b"\n", "noncanonical archive")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, nargs="?", default=HERE / "measurements.json")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    record = read(args.archive)
    rows = analyze(record)
    print(
        encode(rows).decode() if args.json else render(record, rows), end="\n" if args.json else ""
    )
