"""Reconstruct SDSS row clocks and controls from paired visits."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

import numpy as np

from benchmarks.sky_search import SDSS_SHA
from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development334.measure import ARMS, FILES, KINDS, ORDER, SIZES
from scripts.benchmark_charts import summarize

HERE = Path(__file__).resolve().parent
REVISION = "718fb2656f135fb3c535d7ed1e494efaf46b2723"
RUN = "50304461505"
SEED = 3342026
TASKS = {
    "indexed rows": (
        "Astropy rows",
        "Table(rows=rows)",
        "Rust checks row indices. NumPy gathers each column.",
    ),
    "fits job": (
        "FITS to FITS",
        None,
        "Read, sort Python rows by redshift, build a table and write FITS.",
    ),
    "sequences": (
        "Python tuples",
        "Table(rows=records, names=names)",
        "Rust transposes numeric tuples into separate arrays.",
    ),
    "dictionaries": (
        "Python dictionaries",
        "Table(rows=records)",
        "Rust checks each key and copies numeric fields into columns.",
    ),
}


def digest(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value)


def validate(size, data, *, rev=REVISION, run=RUN, files=FILES, schedule=ORDER):
    info = data["info"]
    require(info["revision"] == rev and info["job"] == run, "measurement identity")
    require(
        info["size"] == size and info["rows"] == SIZES[size] and info["inputs"] == SDSS_SHA,
        "SDSS size",
    )
    require(
        info["python"] == "3.12.16" and info["numpy"] == "2.5.5" and info["astropy"] == "7.2.4",
        "lock",
    )
    require(info["environment"] == ENV and len(info["cpus"]) == 1 and info["model"], "host")
    require(
        info["sources"].keys() == set(files)
        and info["schedule"] == info["sources"]["docs/benchmarks/development275/schedule.py"],
        "sources",
    )
    require(
        all(map(digest, [info["source_fits"], info["native"], *info["sources"].values()])), "digest"
    )
    ref = data["rounds"][0][0]["observed"]
    require(
        ref.keys() == {"fits", "input", *KINDS} and all(map(digest, ref.values())), "observations"
    )
    require(len({ref[k] for k in KINDS}) == 1, "same output")
    expected = {f"table.rows|rust|{k}": 1 for k in KINDS}
    rss = 1
    require(len(data["rounds"]) == len(schedule), "rounds")
    for i, (group, order) in enumerate(zip(data["rounds"], schedule, strict=True)):
        require(tuple(r["arm"] for r in group) == order, "order")
        for row in group:
            require(row["observed"] == ref, "state changed")
            counts = expected if i == 0 and row["arm"] == "rust" else {}
            require(row["routes"] == counts, "routes")
            require(
                type(row["peak_kib"]) is int and row["peak_kib"] >= rss,
                "peak RSS",
            )
            rss = row["peak_kib"]
            ns = row["ns"]
            require(ns.keys() == TASKS.keys(), "tasks")
            require(
                all(
                    len(pair) == 2 and all(type(t) is int and t > 0 for t in pair)
                    for pair in ns.values()
                ),
                "clocks",
            )
            require(
                all(a > b for a, b in zip(ns["fits job"], ns["indexed rows"], strict=True)),
                "nested clock",
            )


def read(size):
    path = HERE / f"{size}.json"
    pins = json.loads((HERE / "digests.json").read_bytes())
    require(pins.keys() == SIZES.keys() and sha(path) == pins[size], "timing integrity")
    data = json.loads(path.read_bytes())
    validate(size, data)
    return data


def measurements(data, clock=0):
    rounds = [{r["arm"]: r["ns"] for r in group} for group in data["rounds"][1:]]
    for key in TASKS:
        stock, repeat, rust = (np.array([r[a][key][clock] for r in rounds]) for a in ARMS)
        m = summarize(stock, rust, repeat, SEED)
        yield annotate(m, key, stock, repeat)


def annotate(m, key, stock, repeat):
    name, call, note = TASKS[key]
    if not m["stable"]:
        verdict = "Unstable"
        m["ratio"] = None
    elif m["ratio"] > 1.05 and m["low"] > 1:
        verdict = "Faster"
    elif m["ratio"] < 0.95 and m["high"] < 1:
        verdict = "Slower"
    else:
        verdict = "Inconclusive"
    m.update(
        repeat=float(np.median(repeat) / 1e6),
        control=float(np.median(stock / repeat)),
        note={
            "Faster": "",
            "Slower": "Slower",
            "Unstable": "Noisy repeat",
            "Inconclusive": "No clear gain",
        }[verdict],
        verdict=verdict,
        operation=key,
        label=name,
        call=call,
        work=note,
        scope="accelerate_table_rows",
    )
    return m


def check_git(sources, revision=REVISION):
    for name, h in sources.items():
        content = subprocess.check_output(["git", "show", f"{revision}:{name}"], cwd=ROOT)
        require(hashlib.sha256(content).hexdigest() == h, name)


def report(history):
    all_data = {s: read(s) for s in SIZES}
    ref = all_data["medium"]["info"]["sources"]
    require(all(d["info"]["sources"] == ref for d in all_data.values()), "source agreement")
    if history:
        check_git(ref)
    print(f"""# SDSS DR7 catalog construction

[Public jobs](https://github.com/BowangLan/rastropy/actions/runs/{RUN}) ·
[Measured code](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Protocol](METHOD.md) · [Correctness and limits](PROOF.md)

Each time is a median of six visits in milliseconds. Ratios are medians
of paired times with 95% bootstrap intervals. Each size used one host.
The FITS job contains the Astropy row constructor. The tuple and dictionary
clocks are separate. **Unstable** means the two stock runs missed the
repeatability threshold. We withhold that speedup in every chart.
""")
    for i, clock in enumerate(("Elapsed", "Process CPU")):
        print(f"""## {clock} time

| Rows | Task | Stock | Repeat | Rastropy | Speedup | Stock / repeat | Decision |
|---:|---|---:|---:|---:|---|---|---|""")
        for size, data in all_data.items():
            for m in measurements(data, i):
                left, right = m["repeat_interval"]
                speed = (
                    "—"
                    if m["ratio"] is None
                    else f"{m['ratio']:.3f}× [{m['low']:.3f}, {m['high']:.3f}]"
                )
                print(
                    f"| {SIZES[size]:,} | {m['label']} | {m['stock']:.3f} | {m['repeat']:.3f} | "
                    f"{m['scoped']:.3f} | {speed} | {m['control']:.3f}× [{left:.3f},{right:.3f}] | "
                    f"{m['verdict']} |"
                )
        print()
    print("""## Runs

Peak RSS is the process high-water mark across all configurations,
including the prebuilt records. The first two sizes use the g band.
The third uses all five bands on the same 105,783 quasars.

| Records | CPU | Peak MiB | Visits | FITS output SHA-256 |
|---|---|---:|---:|---|""")
    for size, data in all_data.items():
        last = data["rounds"][-1][-1]
        print(
            f"| [{size}]({size}.json) | {data['info']['model']} | {last['peak_kib'] / 1024:.1f} "
            f"| 21 | `{last['observed']['fits']}` |"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    report(parser.parse_args().git)
