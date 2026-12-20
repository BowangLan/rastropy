"""Audit the independent transit jobs and report matched-round ratios."""

import argparse
import json
import re
from pathlib import Path

import holdout
import numpy as np
import report as prior
from run import ARMS, ENGINES, inputs

from benchmarks import transit_survey as survey
from docs.benchmarks.development272.report import hex_digest, read
from docs.benchmarks.development275.schedule import ENV, SEED, orders, require, sha

HERE = Path(__file__).resolve().parent
KINDS = ("kepler", "ztf", "holdout")
KERNELS = dict(
    previous=prior.KERNELS["current"],
    current="1246180599c5a241542c09f73bb2fcafdacc6fdbd4753814b6a505b058fc7001",
)


def load(folder=HERE):
    records = {}
    for name in KINDS:
        path = folder / f"{name}.json"
        if path.exists():
            record = read(path)
            records[name] = record[name] if set(record) == {name} else record
    require(records, "no benchmark data")
    return records


def common(record):
    host = record["host"]
    require(
        record.get("complete") is True
        and host["environment"] == ENV
        and len(host["cpus"]) == 1
        and host["python"] == prior.VERSIONS[0]
        and re.fullmatch("[0-9a-f]{40}", host["revision"])
        and host["schedule"] == sha(HERE.parent / "development275/schedule.py"),
        "run identity",
    )
    expected = inputs()
    if host["revision"] in (
        "f98796e50211d567e3ab8478598fbbc24af523b4",
        "0d744027ad259754af6e5754aba3495a7a150755",
    ):
        expected["Cargo.lock"] = sha(HERE.parent / "builds/5efe330/Cargo.lock.txt")
        expected["uv.lock"] = sha(HERE.parent / "builds/5efe330/uv.lock.txt")
    require(record["sources"] == expected and record["kernels"] == KERNELS, "sources")
    for field in ("native", "wheels"):
        values = record[field]
        require(
            set(values) == set(ENGINES)
            and len(set(values.values())) == 2
            and all(map(hex_digest, values.values())),
            "builds",
        )


def check_holdout(data):
    require(data["extra"] == holdout.sources() and data["seed"] == SEED, "selection procedure")
    targets = read(HERE / "targets.json")["targets"]
    require(len(targets) == len({row[0] for row in targets}) == 64, "Gaia identifiers")
    require(len({row[1] for row in targets}) == 64, "ZTF identifiers")
    require([r[2] for r in targets] == [385, 386, 557, 605] * 16, "part order")
    require(all(r[3] >= 64 and hex_digest(r[4]) for r in targets), "photometry")
    require(data["series"].keys() == data["counts"].keys() == holdout.TIERS.keys(), "tiers")
    schedule = [(i, arm) for i, group in enumerate([list(ARMS), *orders(ARMS, 2)]) for arm in group]
    peaks = data["series"]["super"][0]["output"]["peaks"]
    require(len(peaks) == 64, "peak count")
    for (key, index, inside), target in zip(peaks, targets, strict=True):
        require(key == target[0] and 0 <= index < 512 and 0 <= inside <= target[3], "peak values")
    for tier, n in holdout.TIERS.items():
        rows = data["series"][tier]
        require(data["counts"][tier] == holdout.counts([t[3] for t in targets[:n]]), "workload")
        require([(r["index"], r["arm"]) for r in rows] == schedule, "launch order")
        first = rows[0]
        require(
            hex_digest(first["input"])
            and hex_digest(first["output"]["sha256"])
            and first["versions"] == prior.VERSIONS
            and first["output"]["peaks"] == peaks[:n],
            "prefix observation",
        )
        for row in rows:
            holdout.validate(row, first, row["arm"], n, data["native"])


def audit(records):
    older = read(prior.PRIOR)
    for kind, data in records.items():
        common(data)
        if kind == "kepler":
            prior.check_notebook(data, older)
        elif kind == "ztf":
            prior.check_survey(data, older)
        else:
            require(kind == "holdout", "unknown workload")
            check_holdout(data)


def analyze(records):
    audit(records)
    rows = []
    if "kepler" in records:
        groups = records["kepler"]["rounds"][1:]
        for clock in ("elapsed_ns", "search_cell_ns"):
            times = {arm: [g["samples"][arm][clock] for g in groups] for arm in ARMS}
            rows.append(prior.summarize(clock, times))
    for kind, tiers in [("ztf", survey.TIERS), ("holdout", holdout.TIERS)]:
        if kind not in records:
            continue
        for tier, n in tiers.items():
            timed = records[kind]["series"][tier][4:]
            runs = {arm: [r for r in timed if r["arm"] == arm] for arm in ARMS}
            times = {arm: [r["elapsed_ns"] for r in group] for arm, group in runs.items()}
            rss = {arm: max(r["rss_kib"] for r in group) / 1024 for arm, group in runs.items()}
            row = prior.summarize(tier, times, rss)
            if kind == "holdout":
                row["title"] = f"Short windows · {n} candidates"
            rows.append(row)
    return rows


def counts(records):
    if "ztf" in records:
        stars = records["ztf"]["plan"]["stars"]
        periods, durations = survey.grid()
        wrap = np.ceil(periods.value / (durations.to_value("day").min() / 10))
        for tier, n in survey.TIERS.items():
            lengths = [nobs for _, nobs in stars[:n]]
            work = survey.counts(lengths)
            # The old counter uses 32 bins per visit, the previous cutoff.
            work["mapped"] = sum(int(((wrap <= 32768) & (wrap >= 8 * k)).sum()) for k in lengths)
            work["sorted"] = sum(int(((wrap > 32768) & (wrap >= 32 * k)).sum()) for k in lengths)
            yield prior.TITLES[tier], work
    if "holdout" in records:
        for tier, n in holdout.TIERS.items():
            yield f"Short windows · {n} candidates", records["holdout"]["counts"][tier]


def report(records, rows):
    print("# Transit search results\n")
    print("Every job ran one validation round and eight matched rounds on a single logical CPU.")
    print("The jobs used separate runners. Each ratio compares processes on the same runner.\n")
    for name, data in records.items():
        h = data["host"]
        label = "ZTF" if name == "ztf" else name.capitalize()
        print(f"* [{label}]({name}.json) ran `{h['revision']}` on {h['model']}.")
    print("\nTimes are process medians in seconds. RSS is the maximum process high-water")
    print("mark in MiB among measured current runs. The notebook observer omits RSS.\n")
    print("| Endpoint | Astropy | Control | Previous | Current | Current RSS |")
    print("|---|---:|---:|---:|---:|---:|")
    for row in rows:
        times = " | ".join(f"{row['seconds'][k]:.5f}" for k in ARMS)
        rss = "—" if row["rss"] is None else f"{row['rss']['current']:.1f}"
        print(f"| {row['title']} | {times} | {rss} |")
    print("\nThe following intervals use the median of paired ratios and 10,000 bootstrap")
    print("samples of whole rounds. Dividing the time medians can yield different values.")
    for j, title in enumerate(["Astropy over current", "Previous over current", "Stock controls"]):
        print(f"\n## {title}\n")
        print("| Endpoint | Median | 95% interval | Decision |")
        print("|---|---:|---:|---|")
        for row in rows:
            p = row["pairs"][j]
            print(
                f"| {row['title']} | {p['ratio']:.3f}× | {p['low']:.3f}–{p['high']:.3f}× "
                f"| {p['decision']} |"
            )
    if "ztf" in records or "holdout" in records:
        print("\n## Survey sizes\n")
        print("Counts of period trials by representation follow from the grid and visit counts.")
        print("Reference windows count the C loop iterations before checking window validity.\n")
        print("| Endpoint | Visits | Trials | Bitmap | Sorted | Reference windows |")
        print("|---|---:|---:|---:|---:|---:|")
        for title, work in counts(records):
            print(
                f"| {title} | {work['observations']:,} | {work['trials']:,} | "
                f"{work['mapped']:,} | {work['sorted']:,} | {work['reference_windows']:,} |"
            )
    if "kepler" in records:
        stock = [r["samples"]["stock"] for r in records["kepler"]["rounds"][1:]]
        limit = np.median(
            [r["elapsed_ns"] / (r["elapsed_ns"] - r["search_cell_ns"]) for r in stock]
        )
        print("\n## Whole notebook limit\n")
        print("If all other costs stayed fixed, eliminating both search cells entirely")
        print(f"would yield a median {limit:.2f}× on this stock notebook. The full clock")
        print("includes interpreter startup and observation overhead.")
    print("\nAll four arms agreed on the same-host observations in every recorded round.")
    print("See [the protocol](METHOD.md), [candidate selection](HOLDOUT.md) and")
    print("[the cross-run reference comparison](PARITY.md).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--records", type=Path, default=HERE)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    records = load(args.records)
    rows = analyze(records)
    if args.json:
        print(json.dumps(rows, separators=(",", ":"), allow_nan=False))
    else:
        report(records, rows)
