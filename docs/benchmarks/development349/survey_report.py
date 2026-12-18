"""Reconstruct the independent survey reads, field checks and repeat intervals."""

import argparse
import hashlib
import json

import numpy as np

from docs.benchmarks.development275.schedule import ENV, require, sha
from docs.benchmarks.development334.report import check_git, digest
from docs.benchmarks.development345.report import interval, verdict
from docs.benchmarks.development347.report import valid
from docs.benchmarks.development349 import survey as study

REVISION = "1e3522d1f19d6751f18a0b47957a545029e7e29b"
HERE = study.HERE
PIN = "2b81402c7b6ee460296c49d052076c334ae34b747d7999c1dbb1962d3d45c428"
LABELS = {"medium": "SDSS DR12Q subset", "large": "SDSS DR12Q superset", "super": "ZTF DR24 visits"}


def validate(data):
    info = data["info"]
    require(info["revision"] == REVISION and info["protocol"] == sha(HERE / "survey.py"), "source")
    require(info["environment"] == ENV and len(info["cpus"]) == 1 and info["model"], "environment")
    require(
        info["sources"].keys() == set(study.SOURCES)
        and all(map(digest, [info["native"], *info["sources"].values()])),
        "source hashes",
    )
    require(
        (info["python"], info["astropy"], info["numpy"]) == ("3.12.16", "7.2.4", "2.5.5"),
        "versions",
    )
    require(data["cases"].keys() == study.WIDTHS.keys(), "all sizes")
    peak = 0
    for size, widths in study.WIDTHS.items():
        case = data["cases"][size]
        obs = case["observations"]
        spec = study.INPUTS[size]
        require(case["input"] == spec, "input")
        require(len(obs["warnings"]) == (21 if size == "large" else 0), "warnings")
        require(len(obs["columns"]) == len(widths) == len(case["fields"]), "fields")
        for c, width, h in zip(obs["columns"], widths, case["fields"], strict=True):
            require(c[-1] == h and digest(h), "field digest")
            require(
                c[2][0] == spec["n"]
                and c[3][0] == spec["row"]
                and int(np.prod(c[2][1:])) * np.dtype(c[1]).itemsize == width,
                "field layout",
            )
        expected = hashlib.sha256(json.dumps(obs).encode()).hexdigest()
        require(len(case["rounds"]) == 19, "rounds")
        for i, (arm_order, group) in enumerate(
            zip(study.orders(size), case["rounds"], strict=True)
        ):
            require(tuple(v["arm"] for v in group) == arm_order, "order")
            for v in group:
                require(v["digest"] == expected, "observations")
                require(
                    valid(v["ns"]) and type(v["peak_kib"]) is int and v["peak_kib"] >= peak,
                    "clocks and memory",
                )
                peak = v["peak_kib"]
                dispatch = (
                    {"fits.table_read|rust|complete": 1} if not i and v["arm"] == "rust" else {}
                )
                require(v["routes"] == dispatch, "dispatch")


def load(history=False, inputs=None):
    path = HERE / "survey.json"
    require(sha(path) == PIN, "survey archive")
    data = json.loads(path.read_bytes())
    validate(data)
    if history:
        check_git(
            {
                **data["info"]["sources"],
                "docs/benchmarks/development349/survey.py": data["info"]["protocol"],
            },
            REVISION,
        )
    if inputs:
        for size, case in data["cases"].items():
            require(
                study.fields(inputs / (size + ".fits"), size) == case["fields"], "record hashes"
            )
    return data


def rows(data, clock=0):
    for i, (size, label) in enumerate(LABELS.items()):
        case = data["cases"][size]
        times = []
        for group in case["rounds"][1:]:
            by_arm = {v["arm"]: v["ns"][clock] for v in group}
            times.append([by_arm[k] for k in study.ARMS])
        a, b, c = np.asarray(times).T
        draw = np.random.default_rng(study.SEED + i).integers(18, size=(10000, 18))

        def bounds(values, draw=draw):
            ci = np.percentile(np.median(values[draw], axis=1), [2.5, 97.5])
            return [float(np.median(values)), *ci.tolist()]

        control = bounds(a / b)
        stable = 0.95 <= control[1] <= control[2] <= 1.05
        ratio, low, high = bounds(a / c) if stable else [None] * 3
        yield dict(
            label=label,
            size=size,
            rows=case["input"]["n"],
            stock=float(np.median(a) / 1e6),
            repeat=float(np.median(b) / 1e6),
            scoped=float(np.median(c) / 1e6),
            control=control,
            ratio=ratio,
            low=low,
            high=high,
            stable=stable,
            note="" if stable else "Noisy repeat",
        )


def results(data):
    print(f"""# Table.read on SDSS DR12Q and ZTF DR24

[Protocol](SURVEY.md) · [Raw visits and field hashes](survey.json) ·
[Revision](https://github.com/BowangLan/rastropy/tree/{REVISION})

One CPU on {data["info"]["model"]}. Each table has 18 measured rounds.
Times are median milliseconds including scope overhead. Brackets give
95% bootstrap intervals for paired ratios. Suppress a speedup whenever
the stock repeat interval extends outside 0.95–1.05. The two SDSS
files overlap. These runs contribute no project votes.""")
    for clock, title in enumerate(("Elapsed", "Process CPU")):
        print(f"""
## {title}

| Source | Rows | Astropy | Repeat | Rastropy | Stock / Repeat | Stock / Rastropy | Verdict |
|---|---:|---:|---:|---:|---|---|---|""")
        for m in rows(data, clock):
            ratio = [m[k] for k in ("ratio", "low", "high")]
            print(
                f"| {m['label']} | {m['rows']:,} | {m['stock']:.3f} | {m['repeat']:.3f} | "
                f"{m['scoped']:.3f} | {interval(m['control'])} | {interval(ratio)} | "
                f"{verdict(ratio)} |"
            )
    peak = data["cases"]["super"]["rounds"][-1][-1]["peak_kib"]
    print(f"""
The peak process RSS was {peak / 1024:.1f} MiB including data verification.
The stock, repeat and scoped calls produced the same recorded metadata
and field bytes in every visit. The full SDSS file emitted 21 warnings
per visit with matching messages, categories, source basenames and line
numbers. All remaining visits were warning-free.""")


if __name__ == "__main__":
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    parser.add_argument("--inputs", type=Path)
    args = parser.parse_args()
    results(load(args.git, args.inputs))
